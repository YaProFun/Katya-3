"""Аккаунт сайта Кати (katya3.local / katya3.pro) вырезан из программы вместе с облаком.

Здесь остались только имена, которые импортируют другие модули: класс Account-заглушка
(всегда «не вошли», сеть не трогаем) и AccountError.

Вход в аккаунт отключён: Облако «мозг Кати», Знания на сайте, речь с сервера, бот аккаунта
на сервере и синхронизация через аккаунт больше не работают. Синхронизация между своими
устройствами по ключу-шифрованию (если включена в настройках) остаётся — она идёт по своему
каналу и аккаунт сайта не требует.
"""

OFF_TEXT = "Вход в аккаунт сайта Кати больше не используется — облако и Знания с сайта отключены."

DEFAULT_SERVER = ""                # адрес сайта по умолчанию пуст: подключаться некуда
APP_ID = "katya3-app"              # имя прежнего приложения (для чистки старых данных)


class AccountError(Exception):
    """Ошибка с понятным человеку текстом."""


class Account:
    """Заглушка прежнего аккаунта сайта: без сети, без токена, всегда «не вошли».

    Нужна, чтобы движок и другие модули запускались без правок: logged_in() -> False,
    status() -> пустой, service_url()/token() -> "", операции входа кидают AccountError.
    """

    def __init__(self, path=None):
        self.path = path
        self.data = {}
        self._lock = None

    # ---------- состояние ----------
    def logged_in(self):
        return False

    def status(self):
        return {"logged_in": False, "server": "", "login": "", "user": {}, "since": None,
                "problem": "", "services": {}}

    def service_url(self, name):
        return ""

    def token(self):
        return ""

    # ---------- сеть вырезана: ответы нейтральные ----------
    def login(self, server, login, password):
        raise AccountError(OFF_TEXT)

    def adopt(self, server, token):
        raise AccountError(OFF_TEXT)

    def logout(self):
        return self.status()

    def check(self):
        return self.status()

    def scope(self, force=False, timeout=20):
        raise AccountError(OFF_TEXT)

    def retrieve(self, question, base, history=None, timeout=60):
        raise AccountError(OFF_TEXT)

    def ask(self, question, bd_id=None, timeout=150, base=None):
        raise AccountError(OFF_TEXT)
