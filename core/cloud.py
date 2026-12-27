"""Облако Кати (Legasy Brain 🧠) вырезано из программы: общий «мозг Кати» с талерами заменён
тестовым мозгом на внешнем сервере (core/brain_server.py, протокол docs/BRAIN_SERVER.md).

Здесь остались только имена, которые импортируют другие модули: функции-пустышки «нет сети».
Пользовательские модели (Ollama, LM Studio, свой сервер, свой ключ — OpenAI, Claude, OpenRouter…)
работают как раньше в разделе «Мозг».

""" 

DEFAULT_URL = ""                    # облака больше нет: адрес по умолчанию пуст
PROFILE_ID = "katya3-cloud"         # имя прежнего профиля (нужно для чистки старых настроек)
AFTER_TURN = 20
REFRESH = 600

OFF_TEXT = "Облако «мозг Кати» больше не используется — подключите свою модель в разделе «Мозг»."


class CloudError(Exception):
    """Ошибка с понятным человеку текстом."""


def base_of(url):
    """Адрес облака в любом виде -> https://…/cloud.php без параметров. Осталось для старых настроек."""
    u = (url or "").strip()
    if not u:
        return ""
    u = u.split("?", 1)[0].rstrip("/")
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    if not u.endswith(".php"):
        u += "/cloud.php"
    return u


def api_base(url):
    """base_url для OpenAI-клиента: путь API (/chat/completions, /models…) окажется в параметре p."""
    return base_of(url) + "?p="


def is_cloud(profile):
    """Профиль модели вёл в облако Кати? (флаг cloud или адрес вида cloud.php?p=)"""
    return bool(profile and (profile.get("cloud") or "cloud.php?p=" in str(profile.get("base_url") or "")))


def norm_key(key):
    """Ключ из буфера обмена: без пробелов, переносов строк и кавычек."""
    k = "".join((key or "").split()).strip().strip("«»\"'")
    return k.lower() if k.lower().startswith("dw-") else k


def key_gone(e):
    """Ключ dw- удалён или перевыпущен на сайте? Для старых сообщений об ошибке."""
    import re
    return bool(re.search(r"ключ katya3 не найден|invalid_api_key|ключ отозван", str(e), re.I))


# ---------- сеть вырезана: ответы нейтральные ----------
def fetch(url, key, path, timeout=10, body=None):
    """Запрос к облаку больше не выполняется."""
    raise CloudError(OFF_TEXT)


def public(url, path, body=None, timeout=20):
    raise CloudError(OFF_TEXT)


def join_send(url, name, contact, note="", device="компьютер", auto=False, ids=()):
    raise CloudError(OFF_TEXT)


def join_status(url, jid, secret):
    raise CloudError(OFF_TEXT)


def pair_claim(url, code):
    raise CloudError(OFF_TEXT)


def device_ids(settings):
    """Постоянные номера этого компьютера (для облака) — пусто."""
    return []


def _machine_id():
    return ""


def low_text(c):
    """Напоминание о заряде в талерах — вырезано."""
    return ""


def paid_text(pl, info, lang="ru"):
    return ""


def gift_month_text(g, lang="ru"):
    return ""


def gift_text(d):
    return ""


def plural_answers(n):
    n = abs(int(n or 0))
    return "ответ" if n % 10 == 1 and n % 100 != 11 else ("ответа" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "ответов")


class Cloud:
    """Заглушка прежнего облака: без сети и без заряда. Нужна, чтобы движок запускался без правок.

    key — пусто (облако отключено); status() -> {"connected": False}; все операции ничего не делают.
    """

    def __init__(self, settings, emit):
        self.s, self.emit = settings, emit
        self.info, self.at, self.error = None, 0.0, ""
        self.on_low = None
        self.on_gift = None
        self.on_paid = None
        self.on_key_gone = None
        self.on_img = None
        self._stop = __import__("threading").Event()

    @property
    def key(self):
        return ""

    @property
    def url(self):
        return ""

    def connect(self, key, url="", account=False, activate=True):
        raise CloudError(OFF_TEXT)

    def stt_is_cloud(self):
        return False

    def forget(self, stt_local=""):
        return dict(self.status(), stt_cloud=False, stt_reset=False)

    def _set(self, info):
        return None

    def usage(self):
        return 0

    def limits_set(self, day=None, month=None):
        return None

    def autopay_set(self, args):
        return None

    def company(self, args):
        return None

    def topup_info(self):
        return {}

    def topup_request(self, amount=0, note="", image=""):
        raise CloudError(OFF_TEXT)

    def models(self):
        return []

    def set_model(self, mid):
        return None

    def set_stt(self, on):
        return None

    def set_tts(self, on, local="vosk"):
        return None

    def refresh(self):
        return self.status()

    def status(self, refresh=False):
        return {"connected": False, "url": ""}

    def after_turn(self, profile):
        return None

    def loop(self):
        """Фоновый поток заряда больше не нужен: ждём остановки."""
        try:
            self._stop.wait()
        except Exception:  # noqa: BLE001
            pass
