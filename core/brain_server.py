"""Тестовый мозг на внешнем сервере — клиент протокола docs/BRAIN_SERVER.md.

Что делает:
  had_brain(settings)      — локальная проверка «был ли у пользователя мозг» (сеть не нужна);
  ensure_access(settings)  — если мозга не было — POST /access/request по анонимному device_id,
                             ответ сервера сохраняется профилем llm.profiles["test-brain"];
  refresh(settings)        — продлить токен заранее (POST /access/refresh);
  revoke(settings)         — отозвать токен и убрать профиль («Отключить тестовый мозг»).

Токен хранится в CONFIG_DIR/brain_server.json с правами только владельца, в логи не пишется,
в интерфейс не отдаётся. Сервер сам создаёт учётную запись по device_id — пользователь
ничего не вводит (создание учётных записей на сервере — параллельная задача).
"""

import json
import logging
import platform
import secrets
import threading
import time
from pathlib import Path

from settings import CONFIG_DIR

log = logging.getLogger("katya3.brain_server")

PROFILE_ID = "test-brain"
PROFILE_NAME = "Тестовый мозг"
_STATE = "ok"                 # ok | offline | pending | denied | expired
_RETRY_EVERY = 1800           # офлайн-повтор: не чаще раза в 30 минут
_MAX_AUTO = 3                 # подряд автоматических попыток, потом только вручную
_BACKOFF = (1, 5, 30)         # паузы между попытками одного запроса (5xx)
_PATH = "brain_server.json"
_LOCK = threading.Lock()


class BrainError(Exception):
    """Ошибка обмена с сервером тестового мозга: code — из error.code, status — HTTP-код или 0."""

    def __init__(self, message, code="server_error", status=0, retry_after=0):
        super().__init__(message)
        self.code = code
        self.status = status
        self.retry_after = retry_after


# ---------- хранилище ----------

def state_path():
    return Path(CONFIG_DIR) / _PATH


def load():
    """Сохранённое состояние (dict) или пустой словарь. Файл не читается — не ошибка."""
    try:
        return json.loads(state_path().read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def save(cfg):
    """Атомарно, с правами только владельца (в файле токен)."""
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    try:
        import atomicio
        atomicio.write_text(path, text, mode=0o600)
    except Exception:  # noqa: BLE001 — atomicio недоступен (тесты) — обычная запись
        path.write_text(text, encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass


# ---------- локальная проверка «был ли мозг» ----------

def had_brain(settings, cfg=None):
    """Мозг уже был раньше? Сеть не нужна.
    Да, если: есть профиль с адресом модели; активная модель указывает на существующий профиль;
    стоит флаг llm.brain_ever (мозг был когда-либо, даже если профиль потом удалили); есть токен."""
    if settings.get("llm", "brain_ever") is True:
        return True
    profs = settings.get("llm", "profiles") or {}
    for p in profs.values():
        if isinstance(p, dict) and (p.get("base_url") or "").strip():
            return True
    active = settings.get("llm", "active") or ""
    if active and active in profs:
        return True
    cfg = load() if cfg is None else cfg
    return bool((cfg.get("token") or "").strip())


# ---------- device_id ----------

def _new_dev():
    return "k3-" + secrets.token_hex(8)


def device_id(settings):
    """Анонимный номер установки. Живёт в настройках (brain_server.device_id), при первом обращении
    создаётся. Это не секрет — только идентификатор для серверной выдачи доступа."""
    dev = settings.get("brain_server", "device_id") or ""
    if not dev:
        dev = _new_dev()
        try:
            settings.update({"brain_server": {"device_id": dev}})
        except Exception:  # noqa: BLE001 — настройки только для чтения (тесты) — не страшно
            log.debug("device_id не сохранился в настройках", exc_info=True)
    return dev


# ---------- HTTP ----------

def _post(url, body, headers=None, timeout=15):
    """Один POST без редиректов. -> (status, dict|None, headers). Сетевая беда — BrainError(offline)."""
    try:
        import httpx
    except Exception as e:  # noqa: BLE001
        raise BrainError("нет модуля httpx", code="offline") from e
    try:
        r = httpx.post(url, json=body, headers=headers or {}, timeout=timeout, follow_redirects=False)
    except Exception as e:  # noqa: BLE001 — httpx.HTTPError или таймаут
        raise BrainError(f"сервер недоступен: {e}", code="offline") from e
    try:
        data = r.json()
    except ValueError:
        data = None
    return r.status_code, data, r.headers


def _get(url, headers=None, timeout=15):
    try:
        import httpx
    except Exception as e:  # noqa: BLE001
        raise BrainError("нет модуля httpx", code="offline") from e
    try:
        r = httpx.get(url, headers=headers or {}, timeout=timeout, follow_redirects=False)
    except Exception as e:  # noqa: BLE001
        raise BrainError(f"сервер недоступен: {e}", code="offline") from e
    try:
        data = r.json()
    except ValueError:
        data = None
    return r.status_code, data, r.headers


def _err_from(status, data):
    """Превратить ответ-ошибку в BrainError с кодом протокола."""
    e = (data or {}).get("error") if isinstance(data, dict) else None
    code = (e or {}).get("code") or ("unauthorized" if status == 401 else
                                     "forbidden" if status == 403 else
                                     "conflict" if status == 409 else
                                     "rate_limited" if status == 429 else
                                     "bad_request" if status == 400 else "server_error")
    msg = (e or {}).get("message") or f"сервер ответил {status}"
    ra = 0
    if isinstance(e, dict) and e.get("retry_after"):
        try:
            ra = int(e["retry_after"])
        except (TypeError, ValueError):
            ra = 0
    return BrainError(msg, code=code, status=status, retry_after=ra)


def _headers(cfg, req_id=None):
    h = {"Content-Type": "application/json", "Accept": "application/json",
         "User-Agent": f"Katya3/{_version()} ({_platform()})"}
    if req_id:
        h["X-Katya-Request-Id"] = req_id
        h["Idempotency-Key"] = req_id
    if cfg.get("token"):
        h["Authorization"] = "Bearer " + cfg["token"]
    return h


def _version():
    try:
        from version import VERSION
        return str(VERSION)
    except Exception:  # noqa: BLE001
        return "0"


def _platform():
    return (platform.system() or "unknown").lower()


# ---------- протокол ----------

def request_access(base, device_id, app_version=None, lang="ru", cfg=None, attempts=3, sleep=None):
    """POST {base}/access/request — получить (или перевыпустить) доступ к тестовому мозгу.
    -> ответ сервера (dict). Повторы: 5xx — до attempts с паузами _BACKOFF; 429 — по Retry-After один раз.
    Ошибки 400/401/403/409 не повторяются. Бросает BrainError."""
    import uuid
    base = (base or "").rstrip("/")
    if not base:
        raise BrainError("адрес сервера тестового мозга не задан", code="bad_request")
    sleep = sleep or time.sleep
    body = {"request_id": str(uuid.uuid4()), "device_id": device_id, "app": "katya3",
            "app_version": app_version or _version(), "platform": _platform(), "lang": lang}
    last = None
    for i in range(max(1, attempts)):
        try:
            status, data, _h = _post(base + "/access/request", body, _headers(cfg or {}, body["request_id"]))
        except BrainError as e:
            if e.code != "offline":
                raise
            last = e
            if i < attempts - 1:
                sleep(_BACKOFF[min(i, len(_BACKOFF) - 1)])
            continue
        if status in (200, 201) and isinstance(data, dict) and data.get("ok", True) and data.get("token"):
            return data
        if status == 429:
            ra = 0
            try:
                ra = int(_h.get("Retry-After") or 0)
            except (TypeError, ValueError):
                ra = 0
            e = _err_from(status, data)
            e.retry_after = max(e.retry_after, min(ra, 60))
            last = e
            if i < attempts - 1:
                sleep(e.retry_after or 1)
            continue
        if status >= 500:
            last = _err_from(status, data)
            if i < attempts - 1:
                sleep(_BACKOFF[min(i, len(_BACKOFF) - 1)])
            continue
        raise _err_from(status, data)
    raise last or BrainError("сервер не ответил", code="offline")


def _token_of(reply):
    t = reply.get("token") or {}
    if isinstance(t, str):
        return {"access": t, "type": "Bearer", "expires_at": ""}
    return {"access": t.get("access") or "", "type": t.get("type") or "Bearer",
            "expires_at": t.get("expires_at") or ""}


def apply_access(settings, reply, base, cfg=None):
    """Ответ /access/request -> профиль llm.profiles["test-brain"], флаг brain_ever, файл токена."""
    tok = _token_of(reply)
    if not tok["access"]:
        raise BrainError("в ответе нет токена", code="server_error")
    brain = reply.get("brain") or {}
    brain_url = (brain.get("base_url") or "").rstrip("/")
    model = brain.get("model") or "test-brain"
    if not brain_url:
        raise BrainError("в ответе нет адреса тестового мозга", code="server_error")
    prof = {"name": PROFILE_NAME, "kind": "openai", "base_url": brain_url, "api_key": tok["access"],
            "model": model, "max_tokens": 2048, "server_brain": True}
    profs = dict(settings.get("llm", "profiles") or {})   # profiles заменяется целиком — дописываем, не подменяем
    profs[PROFILE_ID] = prof
    llm = dict(settings.get("llm") or {})
    llm["profiles"] = profs
    llm["brain_ever"] = True
    active = llm.get("active") or ""
    if not active or active == PROFILE_ID:            # свой мозг не перебиваем: он главнее
        llm["active"] = PROFILE_ID
    settings.update({"llm": llm})
    c = dict(cfg or load())
    c.update({"base": base.rstrip("/"), "device_id": device_id(settings), "account_id": (reply.get("account") or {}).get("id") or c.get("account_id") or "",
              "brain": {"base_url": brain_url, "model": model}, "token": tok["access"], "expires_at": tok["expires_at"],
              "limits": reply.get("limits") or {}, "state": "ok", "last_try": int(time.time()), "last_error": "",
              "auto_tries": 0})
    save(c)
    return c


def ensure_access(settings, why="start", force=False, base=None, sleep=None, attempts=3):
    """Главная точка входа при запуске. -> state (ok | offline | denied | expired | skipped | disabled).
    Ничего не делает, если мозга уже касались (флаг) и профиль/токен на месте; если адрес сервера пуст — skipped."""
    if settings.get("brain_server", "enabled") is False:
        return "disabled"
    base = (base if base is not None else (settings.get("brain_server", "url") or "")).rstrip("/")
    if not base:
        return "skipped"
    cfg = load()
    if had_brain(settings, cfg) and not force:
        # мозг уже был: если это наш тестовый и токен жив — ничего не делаем
        return cfg.get("state") or "ok"
    if not force:
        auto = int(cfg.get("auto_tries") or 0)
        if auto >= _MAX_AUTO:
            return cfg.get("state") or "offline"
        if cfg.get("last_try") and time.time() - cfg["last_try"] < _RETRY_EVERY:
            return cfg.get("state") or "offline"
    with _LOCK:
        cfg["state"] = "pending"
        cfg["auto_tries"] = int(cfg.get("auto_tries") or 0) + (0 if force else 1)
        cfg["last_try"] = int(time.time())
        save(cfg)
        try:
            reply = request_access(base, device_id(settings), cfg=cfg, sleep=sleep, attempts=attempts)
        except BrainError as e:
            cfg["state"] = "denied" if e.code in ("forbidden", "conflict", "bad_request") else "offline"
            cfg["last_error"] = str(e)[:300]
            save(cfg)
            log.info("🧠 Тестовый мозг: доступ не получен (%s): %s", why, e)
            return cfg["state"]
        except Exception as e:  # noqa: BLE001 — не роняем запуск
            cfg["state"] = "offline"
            cfg["last_error"] = str(e)[:300]
            save(cfg)
            log.info("🧠 Тестовый мозг: сбой запроса (%s): %s", why, e)
            return cfg["state"]
        try:
            apply_access(settings, reply, base, cfg)
        except BrainError as e:
            cfg["state"] = "denied"
            cfg["last_error"] = str(e)[:300]
            save(cfg)
            return cfg["state"]
        return "ok"


def status(settings):
    """Коротко для интерфейса: подключён ли тестовый мозг и что с ним (токен не отдаётся)."""
    cfg = load()
    return {"configured": bool((settings.get("brain_server", "url") or "").strip()),
            "connected": bool((cfg.get("token") or "").strip()),
            "state": cfg.get("state") or ("ok" if cfg.get("token") else "idle"),
            "account_id": cfg.get("account_id") or "",
            "expires_at": cfg.get("expires_at") or "",
            "last_error": cfg.get("last_error") or "",
            "limits": cfg.get("limits") or {},
            "brain": {"base_url": (cfg.get("brain") or {}).get("base_url") or "", "model": (cfg.get("brain") or {}).get("model") or ""}}


def refresh(settings, sleep=None):
    """Продлить токен заранее (POST /access/refresh). -> True/False."""
    cfg = load()
    base = (cfg.get("base") or settings.get("brain_server", "url") or "").rstrip("/")
    if not base or not cfg.get("token"):
        return False
    try:
        status_code, data, _h = _post(base + "/access/refresh", {}, _headers(cfg))
    except BrainError as e:
        log.info("🧠 Тестовый мозг: продление не удалось: %s", e)
        return False
    if status_code != 200 or not isinstance(data, dict) or not data.get("token"):
        return False
    tok = _token_of(data)
    cfg.update({"token": tok["access"], "expires_at": tok["expires_at"] or cfg.get("expires_at") or "", "state": "ok"})
    save(cfg)
    profs = dict(settings.get("llm", "profiles") or {})
    if PROFILE_ID in profs:
        p = dict(profs[PROFILE_ID]); p["api_key"] = tok["access"]
        profs[PROFILE_ID] = p
        llm = dict(settings.get("llm") or {})
        llm["profiles"] = profs
        settings.update({"llm": llm})
    return True


def revoke(settings):
    """«Отключить тестовый мозг»: отозвать токен на сервере (если получится) и убрать всё локально.
    Флаг llm.brain_ever остаётся — мозг уже был, повторно доступ не запрашивается."""
    cfg = load()
    base = (cfg.get("base") or settings.get("brain_server", "url") or "").rstrip("/")
    if base and cfg.get("token"):
        try:
            _post(base + "/access/revoke", {}, _headers(cfg), timeout=8)
        except BrainError:
            pass
    profs = dict(settings.get("llm", "profiles") or {})
    profs.pop(PROFILE_ID, None)
    llm = dict(settings.get("llm") or {})
    llm["profiles"] = profs
    if llm.get("active") == PROFILE_ID:
        llm["active"] = ""
    settings.update({"llm": llm})
    cfg.update({"token": "", "state": "idle", "last_error": ""})
    save(cfg)
    return True


# ---------- точка входа из движка ----------

def boot(engine, why="start"):
    """Вызывается один раз при старте (в фоне). Проверяет, был ли мозг; если не было —
    запрашивает доступ к тестовому мозгу и заводит профиль. Никогда не роняет запуск."""
    try:
        st = ensure_access(engine.s, why=why)
        if st == "ok":
            log.info("🧠 Тестовый мозг подключён")
            try:
                engine.emit("brain_server", state=status(engine.s))
            except Exception:  # noqa: BLE001
                pass
        return st
    except Exception:  # noqa: BLE001
        log.debug("🧠 Тестовый мозг: boot не удался", exc_info=True)
        return "offline"
