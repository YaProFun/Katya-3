"""Тестовый мозг на внешнем сервере — проверка клиента (core/brain_server.py, протокол docs/BRAIN_SERVER.md).

Сеть не нужна: HTTP подменяется. Что проверяем:
— «был ли мозг» (had_brain): профиль с адресом, активная модель, флаг llm.brain_ever, токен;
— ensure_access: 201 → профиль test-brain и brain_ever, адрес сервера пуст → skipped;
— свой мозг не перебивается, пустой активный — становится тестовым;
— 409/403 → denied и повторно автоматически не просим;
— сеть лежит → offline, повторная попытка не раньше 30 минут;
— 429 с Retry-After — ждём и повторяем;
— refresh продлевает токен, revoke убирает профиль, но brain_ever остаётся;
— status не отдаёт токен; пустой адрес → skipped."""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


d = Path(tempfile.mkdtemp())
os.environ["KATYA3_CONFIG_DIR"] = str(d)
import settings as S  # noqa: E402
import brain_server as B  # noqa: E402

BASE = "https://brain.example/api/v1"


def new_settings(extra=None):
    try:
        (d / "brain_server.json").unlink()      # у каждого сценария своё состояние (токен, счётчики)
    except OSError:
        pass
    f = d / ("settings_%d.json" % (len(list(d.glob("settings_*.json"))) + 1))
    f.write_text(json.dumps(extra or {}), encoding="utf-8")
    return S.Settings(f)


REPLY = {"ok": True, "account": {"id": "acc-1"}, "token": {"access": "tok-1", "type": "Bearer", "expires_at": "2027-01-26T00:00:00Z"},
         "brain": {"base_url": "https://brain.example/gw/v1", "model": "test-brain"}, "limits": {"rpm": 10}}

calls = []


def fake_post(url, body, headers=None, timeout=15):
    calls.append((url, body, headers or {}))
    st, data = fake_post.next
    return st, data, {"Retry-After": "1"}


fake_post.next = (201, REPLY)

# --- had_brain: четыре признака ---
ok(not B.had_brain(new_settings(), {}), "чистые настройки — мозга не было")
ok(B.had_brain(new_settings({"llm": {"profiles": {"p": {"base_url": "https://x"}}}}), {}), "профиль с адресом — мозг был")
ok(B.had_brain(new_settings({"llm": {"active": "x", "profiles": {"x": {"model": "m"}}}}), {}), "активная модель — мозг был")
ok(B.had_brain(new_settings({"llm": {"brain_ever": True}}), {}), "флаг brain_ever — мозг был")
ok(B.had_brain(new_settings({"llm": {"profiles": {"p": {"model": "m"}}}}), {"token": "t"}), "токен — мозг был")
profiles_only = new_settings({"llm": {"profiles": {"p": {"model": "m", "base_url": ""}}}})
ok(not B.had_brain(profiles_only, {}), "профиль без адреса — не считается")

# --- пустой адрес ---
s = new_settings({"brain_server": {"url": ""}})
ok(B.ensure_access(s) == "skipped", "адрес сервера пуст — skipped")
s = new_settings({"brain_server": {"url": BASE, "enabled": False}})
ok(B.ensure_access(s) == "disabled", "выключатель — disabled")

# --- первый запрос доступа: 201 ---
B._post = fake_post
s = new_settings({"brain_server": {"url": BASE}})
st = B.ensure_access(s)
ok(st == "ok", "первый запуск: доступ получен (ok)")
ok(s.get("llm", "profiles", B.PROFILE_ID, "base_url") == "https://brain.example/gw/v1", "профиль test-brain с адресом шлюза")
ok(s.get("llm", "active") == B.PROFILE_ID, "пустой активный — стал тестовый мозг")
ok(s.get("llm", "brain_ever") is True, "флаг brain_ever выставлен")
ok(bool(s.get("brain_server", "device_id")), "device_id сохранён в настройках")
url, body, hdr = calls[0]
ok(url == BASE + "/access/request", "запрос на /access/request")
ok(body.get("device_id") == s.get("brain_server", "device_id"), "в теле — тот же device_id (анонимно)")
ok(bool(body.get("request_id")), "в теле — request_id")
ok(hdr.get("Idempotency-Key") == body.get("request_id"), "Idempotency-Key = request_id")
ok(hdr.get("X-Katya-Request-Id") == body.get("request_id"), "X-Katya-Request-Id = request_id")
ok("tok-1" in B.load().get("token", ""), "токен сохранён в brain_server.json")
txt = (d / "brain_server.json").read_text(encoding="utf-8")
ok("tok-1" in txt, "токен лежит в файле состояния")
ok("Bearer" not in json.dumps(B.status(s)), "status не отдаёт токен")
ok(B.had_brain(s) is True, "после подключения — мозг был")

# --- свой мозг уже есть: доступ к тестовому не просим вовсе ---
calls.clear()
s2 = new_settings({"llm": {"active": "own", "profiles": {"own": {"base_url": "https://api.x", "model": "m"}}},
                   "brain_server": {"url": BASE}})
B._post = fake_post
fake_post.next = (201, REPLY)
st2 = B.ensure_access(s2)
ok(st2 == "ok", "свой профиль есть — возвращаем ok без запроса")
ok(len(calls) == 0, "свой мозг есть — тестовый доступ не запрашивается")
ok(s2.get("llm", "active") == "own", "свой активный профиль не перебит")
ok(B.PROFILE_ID not in (s2.get("llm", "profiles") or {}), "тестовый профиль рядом не заводится")

# --- 409 → denied, повторно не просим ---
calls.clear()
fake_post.next = (409, {"ok": False, "error": {"code": "conflict", "message": "уже есть"}})
s3 = new_settings({"brain_server": {"url": BASE}})
ok(B.ensure_access(s3) == "denied", "409 — denied")
n = len(calls)
ok(B.ensure_access(s3) == "denied" and len(calls) == n, "после отказа автоматически не просим")

# --- сеть лежит: offline и пауза 30 минут ---
calls.clear()


def offline_post(url, body, headers=None, timeout=15):
    calls.append(url)
    return 0, None, {}


def boom(url, body, headers=None, timeout=15):
    raise B.BrainError("сервер недоступен", code="offline")


b_collect = []
for i in range(0):
    b_collect.append(i)
B._post = boom
s4 = new_settings({"brain_server": {"url": BASE}})
ok(B.ensure_access(s4, sleep=lambda t: None) == "offline", "сеть лежит — offline")
ok(s4.get("llm", "brain_ever") is not True, "после offline мозг не засчитан")
n = len(b_collect)
ok(B.ensure_access(s4, sleep=lambda t: None) == "offline", "повторная попытка не сейчас")
ok(B.load().get("auto_tries") == 1, "счётчик авто-попыток 1")
ok(B.ensure_access(s4, sleep=lambda t: None) == "offline" and B.load().get("auto_tries") == 1,
   "в пределах 30 минут не стучимся снова")

# --- 429 с Retry-After: ждём и повторяем ---
slept = []


def rate_then_ok(url, body, headers=None, timeout=15):
    if not rate_then_ok.first:
        rate_then_ok.first = True
        return 429, {"ok": False, "error": {"code": "rate_limited", "message": "мало"}}, {"Retry-After": "1"}
    return 201, REPLY, {}


rate_then_ok.first = False
B._post = rate_then_ok
s5 = new_settings({"brain_server": {"url": BASE}})
ok(B.ensure_access(s5, sleep=slept.append) == "ok", "429 → повтор и успех")
ok(bool(slept), "429 — ждали по Retry-After")

# --- refresh и revoke (после успешного подключения) ---
s6 = new_settings({"brain_server": {"url": BASE}})
B._post = fake_post
fake_post.next = (201, REPLY)
B.ensure_access(s6)
B._post = lambda *a, **k: (200, {"ok": True, "token": {"access": "tok-2", "expires_at": "2027-02-26T00:00:00Z"}}, {})
ok(B.refresh(s6) is True, "refresh вернул True")
ok(B.load().get("token") == "tok-2", "токен продлён")
ok(s6.get("llm", "profiles", B.PROFILE_ID, "api_key") == "tok-2", "профиль получил новый ключ")
B._post = lambda *a, **k: (200, {"ok": True}, {})
ok(B.revoke(s6) is True, "revoke вернул True")
ok(B.PROFILE_ID not in (s6.get("llm", "profiles") or {}), "профиль test-brain убран")
ok(s6.get("llm", "active") != B.PROFILE_ID, "активный не указывает на убранный профиль")
ok(s6.get("llm", "brain_ever") is True, "флаг brain_ever остался — повторно доступ не просим")

if fails:
    print("\n❌ ПРОВАЛЕНО:", len(fails))
    for m in fails:
        print("   -", m)
    sys.exit(1)
print("\n✅ Все проверки пройдены")
