"""Движок Кати: лёгкий режим для слабого компьютера, автоматический выбор
«мозга», базы знаний персонажа, распознавание аудиофайлов и голосовых из Telegram, голосовой ответ в Telegram.
Примесь класса Engine (core/engine.py): методы смешиваются в него, self — это Engine.
Связи: net.py (прокси), device.py (мощность, план лёгкого режима). 28.12: облако Кати и вход в аккаунт katya3.local
вырезаны — cloud.py и account.py заглушки; _ensure_brain сам меняет настройки «Мозга»;
ручной выбор модели (_brain_manual, ставит engine_commands.py) _ensure_brain час не перебивает."""
from engine_base import *  # noqa: F401,F403 — общие импорты и помощники движка

# «готово» — о результате фоновой задачи, которой ещё нет; «сообщу, когда будет готово» — честно (Engine._early_done)
EARLY_DONE_RX = re.compile(r"(?<![а-яё])(готово|готова|готов|сделал[аи]?|сделано|закончил[аи]?|вот\s+(?:она|он|ваш[аи]?|тво[яй]|"
                           r"презентаци|отч[её]т|документ))(?![а-яё])")
LATER_RX = re.compile(r"сообщ|когда\s+(?:будет|закончу|всё)|как\s+только|в\s+фоне|займ[её]т|начал|взял|приступ|уже\s+работа|работаю")


class BrainMixin:
    # ---------- слабый компьютер: лёгкий режим ----------

    def _stt_local(self):
        """Своё распознавание: на слабом компьютере — лёгкий Vosk, иначе GigaAM."""
        return "vosk" if self.s.get("device", "light") else "gigaam"

    def _tts_local(self):
        """Свой синтез речи: на слабом компьютере — Piper, иначе Vosk."""
        return "piper" if self.s.get("device", "light") else "vosk"

    def _cloud_stt_ok(self):
        """Облако Кати вырезано — серверной речи по ключу больше нет."""
        return False

    def _net_conf(self):
        """Для net.py: -> (прокси, [адреса серверов Кати]). Прокси — свой из настроек, иначе выданный Катя
        (если включён). Адреса — сайт аккаунта, облако, обновления, преднастройка и сайт, на который входим сейчас:
        через прокси ходят только к ним."""
        acc = getattr(self, "account", None)
        extra = [(acc.data.get("server") if acc else "") or "", self.s.get("cloud", "url") or "", self.s.get("updates", "url") or "",
                 (self.s.get("provision") or {}).get("url", "") or "", self._net_try]
        own = self.s.get("net", "proxy") or ""
        # 13.11 (владелец: после сна «прокси не пустил: просит логин и пароль (407)» на каждый вопрос, помог только
        # перезапуск): логин прокси Кати устарел — пока не взят свежий, к серверам Кати напрямую, без него
        stale = getattr(self, "_px_stale", False)
        dw = self.s.get("net", "katya3_secret") or "" if self.s.get("net", "katya3") and not stale else ""
        # запасной путь: прокси Кати, полученный заранее, — только если напрямую katya3.local не открылся (net._DirectFirst)
        rv = self.s.get("net", "katya3_secret") or "" if self.s.get("net", "reserve") is not False and not stale else ""
        return own or dw, extra, rv, bool(dw and not own)       # 4-е — прокси выдан YaPro_Katya_3: в подсказках его адрес не показываем

    def _host_px_conf(self):
        """Для net.bind_hosts: {сервер модели: прокси} из профилей моделей (поле «Прокси» в студии → «Мозг»). Legasy Brain 🧠 —
        мимо (у него свой путь: «Сеть»), свой компьютер и домашняя сеть — тоже."""
        import net
        out = {}
        for p in (self.s.get("llm", "profiles") or {}).values():
            px = str((p or {}).get("proxy") or "").strip()
            if not px or p.get("cloud"):
                continue
            h = net.host_of(p.get("base_url") or "")
            if not h or h in ("localhost", "127.0.0.1", "::1") or net._private_host(h) or h.endswith("katya3.local"):
                continue
            try:
                out[h] = net.normalize_proxy(px)
            except net.NetError:
                log.debug("прокси профиля «%s» не разобран", p.get("name"))
        return out

    def _lan_fetch(self):
        """Дома — напрямую: спросить у сайта его адрес в домашней сети (cloud.php ?p=/lan, со входом или ключом) и
        передать net.set_lan; сохраняется в net.lan — после перезапуска действует сразу. Раз в 10 минут (_brain_watch).

        Облако Кати вырезано: спрашивать адрес больше не у кого, net.lan остаётся сохранённым."""
        return None

    def _katya3_proxy_fetch(self, force=False):
        """Облако Кати вырезано: прокси Кати и запасной путь больше не выдаются. -> текст ошибки или "". """
        auto = not self.s.get("net", "katya3") and self.s.get("net", "reserve") is not False
        return "" if auto else "прокси Кати больше не выдаётся: облако вырезано"

    def _proxy_auth_stale(self):
        """Прокси ответил 407: если это прокси Кати (свой или запасной путь) — свежий логин с сайта, в фоне и не чаще
        раза в 10 минут (net.on_proxy_auth). Свой прокси человека — тут не поможем: ошибку увидит в «Сети»."""
        if not self.s.get("net", "katya3_secret") or self.s.get("net", "proxy"):
            return False                                 # свой прокси человека (или прокси Кати нет) — не наш логин
        self._px_stale = True                            # до свежего логина — напрямую (_net_conf), не повторять 407
        if time.time() - float(getattr(self, "_px_auth_at", 0) or 0) < 600:
            return False
        self._px_auth_at = time.time()
        log.info("🌐 Прокси ответил 407 — беру свежий логин прокси Кати")
        threading.Thread(target=self._katya3_proxy_fetch, kwargs={"force": True}, daemon=True).start()
        return True

    def net_cmd(self, cmd, a):
        """Команды студии «Сеть»: net (состояние), net_proxy (свой прокси — сохраняем, только если через него открывается
        сервер обновлений), net_katya3 (галочка прокси Кати). -> состояние для окна, с проверкой связи."""
        import net
        from updater import DEFAULT_URL
        url = self.s.get("updates", "url") or DEFAULT_URL           # latest.json — лёгкий публичный файл последнего выпуска на GitHub
        cur = self.s.get("net", "proxy") or ""
        if cmd == "net_proxy":
            try:
                px = net.normalize_proxy(a.get("proxy", ""))
            except net.NetError as e:
                raise ValueError(str(e)) from e
            if px == "" or a.get("proxy", "").strip() == net.hide(cur):   # выключить / не трогать скрытый пароль
                px = "" if px == "" else cur
            if px:
                r = net.check(url, px)
                if not r["proxy"][0]:
                    raise ValueError(f"через этот прокси {net.host_of(url)} не открывается ({r['proxy'][1]}) — не сохраняю")
            self.s.update({"net": {"proxy": px}})
            log.info("🌐 Прокси для серверов Кати: %s", net.hide(px) or "выключен")
            self.emit("settings", settings=self.s.snapshot())
            cur = px
        err = ""
        if cmd == "net_katya3":                                  # галочка «Использовать прокси Кати»
            on = bool(a.get("on"))
            self.s.update({"net": {"katya3": on}})
            err = self._katya3_proxy_fetch(force=True) if on else ""
            log.info("🌐 Прокси YaPro_Katya_3: %s", ("включён" if not err else f"включён, но не получен: {err}") if on else "выключен")
            self.emit("settings", settings=self.s.snapshot())
        if cmd == "net_reserve":                                 # «Запасной путь, если katya3.local не открывается»
            on = bool(a.get("on"))
            self.s.update({"net": {"reserve": on}})
            err = self._katya3_proxy_fetch(force=True) if on and not self.s.get("net", "katya3") else ""
            self.emit("settings", settings=self.s.snapshot())
        eff = self._net_conf()[0]
        r = {"proxy": net.hide(cur), "on": bool(eff), "hosts": list(net.current()[1]), "check_url": url,
             "reserve": self.s.get("net", "reserve") is not False, "reserve_ready": bool(net.reserve()),
             "reserve_used": bool(net._reserve_bad),
             "katya3": bool(self.s.get("net", "katya3")), "katya3_ready": bool(self.s.get("net", "katya3_secret")),
             "katya3_error": "" if err == "off" else err, "katya3_off": bool(self.s.get("net", "katya3_off")),
             "via": "own" if cur else ("katya3" if eff else ""),
             "sys_socks4": net.SOCKS4_HINT.format(px=net.hide(net.SOCKS4["seen"])) if net.SOCKS4["seen"] and not cur else ""}
        if cmd not in ("net", "net_katya3", "net_reserve") or (cmd == "net_katya3" and a.get("on")):
            r["check"] = net.check(url, eff)
        return r

    def _cloud_caps(self):
        """Облако Кати вырезано: спрашивать у сервера нечего."""
        return

    def device_status(self):
        """Мощность компьютера, лёгкий режим, кто распознаёт речь и совет для окна."""
        from device import measure
        d = dict(getattr(self, "device", None) or measure())
        stt, tts = self.s.get("stt") or {}, self.s.get("tts") or {}
        remote = stt.get("engine") == "remote" and (stt.get("remote") or {}).get("base_url")
        d.update(light=bool(self.s.get("device", "light")), stt=stt.get("engine"), tts=tts.get("engine"),
                 stt_server=bool(remote), logged_in=self.account.logged_in(), cloud=bool(self.s.get("cloud", "key")),
                 cloud_stt=self._cloud_stt_ok(), account_stt=bool(self.account.service_url("stt")),
                 cloud_tts=bool(self.s.get("cloud", "key") and self.s.get("cloud", "tts_ok")), account_tts=bool(self.account.service_url("tts")))
        d["advice"] = self._device_advice(d)
        m = getattr(self, "mem", None) or {}
        d["mem"] = {"tight": bool(m.get("tight")), "free": m.get("free"), "total": m.get("total"), "swap": m.get("swap"),
                    "text": m.get("text", "") if m.get("tight") else ""}
        return d

    def _device_advice(self, d):
        """Совет слабому компьютеру: включить лёгкий режим. Мощности хватает — ""."""
        if d["level"] == "ok":
            return ""
        if d["stt_server"]:
            return "Речь распознаёт лёгкая модель, голос — лёгкий Piper: компьютеру легко."
        if d["logged_in"] or d["cloud"]:
            return "Включите лёгкий режим (студия → «Катя» → «Устройство») — компьютеру станет совсем легко."
        return ("Компьютеру тяжело. Включите лёгкий режим (студия → «Катя» → «Устройство») — распознавание станет легче. "
                "А если можно — понадёжнее своя модель полегче или модель на другом компьютере (студия → «Мозг»).")

    def _device_check(self):
        """При запуске: слабый компьютер, а лёгкий режим ещё не решали для этого «железа» (device.sig — отпечаток
        железа) — включаем и объясняем уведомлением."""
        from device import measure
        try:
            d = self.device = measure()
        except Exception as e:  # noqa: BLE001
            log.info("Мощность компьютера не узнал: %s", e)
            self.device = {"ram": 0, "free": 0, "cores": 0, "level": "ok", "why": "", "sig": ""}
            return
        log.info("Компьютер: %.1f ГБ памяти (свободно %.1f), ядер %s — %s", d["ram"], d["free"], d["cores"],
                 {"ok": "мощности хватает", "weak": "слабый", "very_weak": "очень слабый"}[d["level"]])
        if d["level"] == "ok" or self.s.get("device", "sig") == d["sig"]:
            return
        done = self.set_light(True)
        st = self.device_status()
        text = (f"На этом компьютере мало мощности ({d['why']}) — включил лёгкий режим"
                + (": " + ", ".join(done) if done else "") + ". " + st["advice"])
        self.s.update({"device": {"notice": text}})
        threading.Timer(12.0, lambda: self._push_quiet("Компьютеру тяжело — включил лёгкий режим", text)).start()

    def _push_quiet(self, title, text):
        """Уведомление, но не поверх знакомства: идёт знакомство — дождаться его конца (до 5 минут)."""
        for _ in range(300):
            if not getattr(self, "_intro_running", False):
                break
            time.sleep(1.0)
        # №1199 (30.11): «написал Кате в MAX — на компьютере выскочило окно с лицом, хотя было скрыто»: совпало с весточкой
        # «Компьютеру не хватает памяти», а громкая весточка поднимает виджет из трея. Служебные — тихо: строкой, без окна
        self.push(title, text, telegram=False, quiet=True)

    # ---------- памяти не хватает прямо сейчас (открыто много других программ) ----------

    def _memory_watch(self):
        """Фоновый поток: раз в минуту — хватает ли памяти (device.pressure). Тесно две проверки подряд — один раз
        объяснить, кто занимает память и что сделать (не чаще раза в 6 часов; выключается настройкой device.mem_warn).
        Состояние — в self.mem (для студии). Опасно (critical: ещё чуть-чуть, и рабочий стол замрёт) — разгружаемся
        сразу, без второй проверки, а пока тесно, проверяем каждые 10 с. Сколько занимает сам Катя (ядро и окна,
        memcap.katya3_memory) — в self.mem["katya3"] и в журнале при заметном росте: отчёты несут цифры."""
        from device import pressure, pressure_text, top_memory
        from memcap import katya3_memory
        if self.stopping.wait(float(os.environ.get("KATYA3_MEM_WAIT") or 120)):
            return
        streak, told, calm, said = 0, 0.0, 0, (0.0, 0.0, 0.0)
        while not self.stopping.is_set():
            p = {}
            try:
                p = pressure()
                streak = streak + 1 if p["tight"] else 0
                if p.get("critical"):
                    streak = max(streak, 2)
                own = katya3_memory()
                if (abs(own["core"] - said[0]) >= 0.5 or abs(own["ui"] - said[1]) >= 0.5
                        or time.monotonic() - said[2] > 3600):
                    said = (own["core"], own["ui"], time.monotonic())
                    log.info("🧠 Катя занимает: ядро %.1f ГБ, окна %.1f ГБ (больше всех — %s, %.1f ГБ); свободно %.1f ГБ из %.1f",
                             own["core"], own["ui"], own["biggest"][0] or "—", own["biggest"][1], p["free"], p["total"])
                prev = getattr(self, "mem", None) or {}
                self.mem = dict(p, streak=streak, katya3=own,
                                text=prev.get("text", "") if p["tight"] else "")   # совет живёт, пока тесно
                tight = streak >= 2
                if bool(self.status.get("tight")) != tight:   # окна берегут ресурсы: облик почти неподвижен, лишнее не рисуется
                    self.status["tight"] = tight
                    log.info("🧠 Память %s — анимации окон %s", "на пределе" if tight else "снова есть", "на минимуме" if tight else "как обычно")
                    self.emit("status", status=self.status)
                calm = 0 if p["tight"] else calm + 1
                if self.s.get("device", "light_auto") and calm >= 30:
                    # лёгкий режим включался сам из-за памяти, а полчаса уже свободно — возвращаем точное распознавание
                    self.s.update({"device": {"light_auto": False}})
                    log.info("🧠 Памяти снова хватает полчаса — выключаю лёгкий режим, который включала сама")
                    self.set_light(False)
                if streak >= 2 and self.s.get("device", "mem_warn") is not False and (not told or time.monotonic() - told > 6 * 3600):
                    told = time.monotonic()
                    top = top_memory(3, skip=())
                    st = self.device_status()
                    auto = ""
                    if not st["light"] and self.s.get("device", "auto_light") is not False:
                        # компьютер уже ждёт память — не только советуем, а сами разгружаемся (это обратимо)
                        self.s.update({"device": {"light_auto": True}})
                        done = self.set_light(True)
                        st = self.device_status()
                        auto = ("Перехожу в лёгкий режим" + (": " + ", ".join(done) if done else "") + " — освободится "
                                "память. Когда станет свободнее, верну как было; вернуть сразу — студия → «YaPro_Katya_3.pro» → «Лёгкий режим». ")
                    text = auto + pressure_text(p, top, light=st["light"], advice=st.get("advice", ""))
                    self.mem["text"] = text
                    log.warning("🧠 Памяти мало: свободно %.2f ГБ из %.1f, подкачка %s%%, PSI %s; больше всех: %s", p["free"], p["total"],
                                p["swap"], p["psi"], ", ".join(f"{k} {v} ГБ" for k, v in top) or "—")
                    self._push_quiet("Компьютеру не хватает памяти", text)
            except Exception as e:  # noqa: BLE001
                log.debug("проверка памяти: %s", e)
            every = float(os.environ.get("KATYA3_MEM_EVERY") or 60)
            if p.get("tight") or (p.get("psi10") or 0) >= 10:
                every = min(every, 10.0)                  # тесно — следим чаще, чтобы успеть до «замирания»
            if self.stopping.wait(every):
                return

    def set_light(self, on):
        """Лёгкий режим вкл/выкл -> [что сделано, словами]. Запоминает отпечаток железа: выключили сами — для этого
        компьютера _device_check больше не включает. Перестраивает движки речи; при выключении догружает GigaAM."""
        from device import light_plan
        sig = (getattr(self, "device", None) or {}).get("sig", "")
        done = []
        if on:
            plan, done = light_plan(self.s.get("stt"), self.s.get("tts"), cloud_stt=self._cloud_stt_ok(),
                                    account_stt="")   # 28.12: серверной речи аккаунта больше нет
            self.s.update({"device": {"light": True, "sig": sig, "light_stt": plan.get("stt") or ""}})
            self._apply_light_stt(plan.get("stt"))
            if plan.get("tts") == "piper":
                self.s.update({"tts": {"engine": "piper"}})
        else:
            self.s.update({"device": {"light": False, "sig": sig, "notice": ""}})
            st = self.s.get("stt") or {}
            rem = st.get("remote") or {}
            if st.get("engine") == "vosk":
                self.s.update({"stt": {"engine": "gigaam"}})
                done.append("распознавание — снова точный GigaAM")
            elif (st.get("engine") == "remote" and self.s.get("device", "light_stt") in ("cloud", "account")
                  and (rem.get("cloud") or rem.get("from_account"))):
                # №689 (13.11): лёгкий режим отдал речь серверу Кати, а выключаясь, возвращал только голос — распознавание
                # так и оставалось на сервере («у меня стоит локальное, а там — сервер Кати»). Отдал лёгкий режим — он и вернёт.
                self.s.update({"stt": {"engine": "gigaam", "remote": {"cloud": False, "from_account": False}}})
                done.append("распознавание — снова своё (GigaAM)")
            self.s.update({"device": {"light_stt": ""}})
            # голос Piper, потому что Vosk на этом компьютере не успевал за речью (engine_remote._vosk_slow, auto_piper), —
            # остаётся Piper: иначе после лёгкого режима снова минуты на загрузку и секунды на фразу (пакет 22.10, №185)
            if self.s.get("tts", "engine") == "piper" and not self.s.get("tts", "auto_piper"):
                self.s.update({"tts": {"engine": "vosk"}})
                done.append("голос — снова Vosk")
        log.info("Лёгкий режим %s: %s", "включён" if on else "выключен", ", ".join(done) or "без изменений")
        self.apply_engines()
        if not on and isinstance(self.stt, GigaAMSTT) and not self.stt.ready:
            threading.Thread(target=self._background_loads, daemon=True).start()
        elif not on:
            self.ensure_voice(self.s.get("persona"))
        self.emit("settings", settings=self.s.snapshot())
        self.emit("device", **self.device_status())
        return done

    def _apply_light_stt(self, how):
        """Куда отдать распознавание: vosk — свой лёгкий Vosk (облако и аккаунт вырезаны — ветки безопасны)."""
        if how == "cloud":
            self.cloud.set_stt(True)
        elif how == "vosk":
            self.s.update({"stt": {"engine": "vosk"}})

    def _light_upgrade(self):
        """Облако Кати вырезано: серверной речи по ключу нет, лёгкий режим остаётся своим Vosk."""
        return

    def _stt_timing(self, stt, ms):
        """№331 (пакет 27.10): слабый компьютер сам отдал речь серверу («быстрее и точнее»), а сервер распознавал по
        21–25 с на фразу (вечер, нагрузка, VPN). Три медленные фразы подряд (> 8 с) — возвращаем свой Vosk и сутки
        не переключаем. Только если на сервер переключили мы сами, а не человек."""
        if not self.s.get("device", "stt_auto"):
            return
        slow = getattr(self, "_stt_slow_n", 0)
        self._stt_slow_n = slow + 1 if ms > 8000 else 0
        if self._stt_slow_n < 3:
            return
        self._stt_slow_n = 0
        log.info("Речь на сервере распознаётся медленно (%d мс) — возвращаю распознавание на этот компьютер (Vosk)", ms)
        if self.s.get("cloud", "stt"):
            try:
                self.cloud.set_stt(False)
            except Exception:  # noqa: BLE001
                pass
        self._apply_light_stt("vosk")
        self.s.update({"device": {"stt_auto": False, "stt_slow_at": time.time()}})
        self.apply_engines()
        self.emit("settings", settings=self.s.snapshot())
        self.push("Речь снова распознаёт этот компьютер", "Сервер Кати сейчас распознаёт медленно — вернул распознавание сюда, так быстрее.", telegram=False)

    def _cloud_key_gone(self):
        """Облако Кати вырезано: ключей dw- больше нет."""
        return False

    def _brain_flap(self, kind, title, text):
        """№591 (06.11, нестабильный интернет): «Катя постоянно сообщает поверх всех окон: соединение с таким-то мозгом
        восстановлено, потеряно; вылезает посреди экрана, а спрятать нельзя» — в журнале три «не отвечает → снова на
        связи» за полдня, каждый раз окно Windows и виджет из трея. Теперь спокойно: тихо (без окна системы, виджет не
        поднимается), строкой в виджете; «не отвечает» — один раз за BRAIN_FLAP_QUIET, «снова на связи» — только после
        сказанного «не отвечает». Повторные разрывы — только в журнал. kind — "down" | "back"."""
        now = time.monotonic()
        if kind == "down":
            if now - getattr(self, "_brain_down_at", -1e9) < self.BRAIN_FLAP_QUIET:
                log.info("🧠 Снова переключился на модели Кати — о разрыве уже говорил, не тревожу")
                return
            self._brain_down_at, self._brain_down_open = now, True
            self._brain_note = f"{title}: {text}"
            self.note(self._brain_note)
            self.push(title, text, telegram=False, quiet=True)
            return
        if not getattr(self, "_brain_down_open", False):
            log.info("🧠 Модель снова на связи — о разрыве не говорили, молчу")
            return
        self._brain_down_open = False
        if (self.status or {}).get("note") == self._g(getattr(self, "_brain_note", "")):
            self.note("")
        self.push(title, text, telegram=False, quiet=True)

    def _ensure_brain(self, why="start"):
        """Облако Кати вырезано: автопереключения на него больше нет. Свой мозг человек выбирает сам."""
        return False

    def _own_stt_failed(self):
        """Своя модель распознавания не загрузилась (не «ещё грузится», а ошибка) -> bool."""
        stt = getattr(self, "stt", None)
        if isinstance(stt, GigaAMSTT):
            return not stt.ready and not stt.loading and bool(stt.error)
        from listen import NoSTT
        return isinstance(stt, NoSTT)

    def _stt_temp_server(self, quiet=False):
        """Облако Кати вырезано: временно отдавать речь серверу больше некому."""
        return False

    def _stt_choice_back(self):
        """Облако Кати вырезано: временных переключений речи на сервер больше нет."""
        return False

    def _stt_retry_own(self, every=3600):
        """Облако Кати вырезано: возвращать речь с сервера не нужно."""
        return False

    def _stt_retry_load(self, g, back):
        """Облако Кати вырезано: фоновая догрузка не запускается."""
        return None

    def _stt_back_own(self, back):
        """Облако Кати вырезано: возвращать речь со своего сервера не нужно."""
        return False

    def _brain_watch(self):
        """Фоновый поток: через 20 с после запуска (сеть и вход уже есть) и затем раз в 10 минут — проверить «мозг»
        и освежить прокси YaPro_Katya_3. Сроки меняются переменными KATYA3_BRAIN_WAIT/KATYA3_BRAIN_EVERY (для проверок)."""
        if self.stopping.wait(20 if not self.wav_input else float(os.environ.get("KATYA3_BRAIN_WAIT") or 86400)):
            return
        why = "запуск"                                         # причина в журнале: первый раз — запуск, дальше — проверка раз в 10 минут
        while not self.stopping.is_set():
            try:
                self._lan_fetch()                              # дома — к сайту напрямую, без прокси (до остального: оно ходит туда же)
            except Exception as e:  # noqa: BLE001
                import httpx
                if isinstance(e, (httpx.HTTPError, OSError)):  # №917: сеть оборвалась — не сбой программы и не отчёт «сам при сбое»
                    log.info("Адрес сайта в домашней сети не узнал: %s", e)
                else:
                    log.exception("адрес сайта в домашней сети")
            try:
                self._ensure_brain(why)
            except Exception:  # noqa: BLE001
                log.exception("мозг: проверка")
            try:
                self._stt_retry_own()                          # №513: речь временно у сервера — раз в час пробуем свою модель
            except Exception:  # noqa: BLE001
                log.exception("распознавание: возврат своей модели")
            why = "проверка"
            try:
                self._katya3_proxy_fetch()                     # прокси Кати (если включён) — свежий, пока сайт открывается
            except Exception:  # noqa: BLE001
                log.exception("прокси Кати")
            self._disk_check()

            if self.stopping.wait(float(os.environ.get("KATYA3_BRAIN_EVERY") or 600)):
                return

    def _disk_check(self):
        """Отчёт №395 (29.10): диск заполнился — звук, настройки и временные файлы перестали работать, а человек видел
        только «Микрофон недоступен». Места меньше 300 МБ — говорим прямо (в виджете и уведомлением, не чаще раза в 6 ч)."""
        free = disk_free_mb()
        if free is None or free >= float(os.environ.get("KATYA3_DISK_MIN_MB") or 300):
            return False
        if time.monotonic() - getattr(self, "_disk_warned", -1e9) > 6 * 3600:
            self._disk_warned = time.monotonic()
            log.warning("💾 Мало места на диске: %.0f МБ", free)
            self.note(disk_full_note())
            try:
                self.push("YaPro_Katya_3: диск заполнен", disk_full_note(), telegram=False)
            except Exception:  # noqa: BLE001
                pass
        return True

    # ---------- заявка на Катя из программы и перенос кодом ----------

    def _cloud_connected(self, r, why):
        """Облако Кати вырезано: подключать нечего."""
        return r

    def join_send(self, name, contact, note=""):
        """Заявка на модели Кати больше не отправляется — облако вырезано."""
        from cloud import CloudError, OFF_TEXT
        raise CloudError(OFF_TEXT)

    def join_check(self):
        """Заявок на облако Кати больше нет."""
        return {"status": ""}

    def _join_done(self, key, d):
        """Облако Кати вырезано: ключ dw- больше не подключается."""
        return None

    def auto_join(self, why="первый запуск"):
        """Автоподключение к облаку Кати вырезано."""
        return False

    def standby_join(self):
        """Запасной «мозг Кати» вырезан."""
        return False

    def contact_set(self, name, contact):
        """Облако Кати вырезано: отправлять контакт больше некуда."""
        from cloud import CloudError, OFF_TEXT
        raise CloudError(OFF_TEXT)

    def contact_get(self):
        """Облако Кати вырезано."""
        return {"auto": False}

    def _join_loop(self):
        """Поток ожидания заявки на облако Кати больше не нужен."""
        return None

    def pair_new(self):
        """Облако Кати вырезано: код для другого устройства больше не выдаётся."""
        from cloud import CloudError, OFF_TEXT
        raise CloudError(OFF_TEXT)

    def _has_own_brain(self):
        """Работает своя модель (не Legasy Brain 🧠)? Тогда код с другого устройства её не трогает."""
        act = self.s.get("llm", "active") or ""
        prof = (self.s.get("llm", "profiles") or {}).get(act) or {}
        return bool(act and prof.get("base_url") and not prof.get("cloud"))

    def pair_claim(self, code, url=""):
        """Облако Кати вырезано: подключение кодом с другого устройства не работает."""
        from cloud import CloudError, OFF_TEXT
        raise CloudError(OFF_TEXT)

    def _cloud_use(self, account=False):
        """Облако Кати вырезано: модели Кати по подписке больше не включаются."""
        from cloud import CloudError, OFF_TEXT
        raise CloudError(OFF_TEXT)

    def _account_cloud(self, force_active=False, quiet=False, strict=False):
        """Облако Кати вырезано: вход в аккаунт katya3.local больше не подключает модели Кати."""
        if strict:
            from cloud import CloudError, OFF_TEXT
            raise CloudError(OFF_TEXT)
        return None

    def _persona_folders(self):
        """Папки на этом компьютере, подключённые к персонажам как знания (YouTube 27.10) — для индекса knowledge.py.
        «Облако Кати» (папка «Знания») не в счёт: она и так в индексе."""
        try:
            kn = getattr(self, "knowledge", None)
            rt = str(kn.root.resolve()) if kn is not None else ""
            return list(dict.fromkeys(b["path"] for p in self.personas.all() for b in (p.get("knowledge") or [])
                                      if b.get("kind") == "folder" and b.get("path") and str(Path(b["path"]).resolve()) != rt))
        except Exception:  # noqa: BLE001
            return []

    def _kb_rerank_ok(self):
        """Облако Кати вырезано: переставлять найденное реранкером Кати больше нечем."""
        return False

    def _kb_rerank(self, q, res, keep=6):
        """Облако Кати вырезано: реранкера Кати нет — первые keep как есть."""
        return res[:keep]

    def _kb_persona_quiet(self, text):
        """Персонаж со своей базой знаний (книги автора, документы клуба) — заметки человека к вопросу не подмешиваем
        (отзыв 19.11: «цифровой двойник» автора «почему-то заметки мои ещё всосал, хотя не должен был»). Сам просит
        заметки, записи, дневник — подмешиваем как всегда. -> True — не подмешивать."""
        try:
            p = self.personas.get(self.s.get("persona")) or {}
        except Exception:  # noqa: BLE001
            return False
        return bool(p.get("knowledge")) and not KB_NOTES_RX.search((text or "").split("\n\nВложения:")[0])

    def _persona_knowledge(self, text, turn, p=None, quiet=False, hist=None, info=None):
        """У персонажа подключены базы сайта Кати (например, «Библия» из публичной библиотеки): перед ответом
        ищем во всех параллельно по вопросу и даём модели найденное — персонаж отвечает по источнику, своим голосом.
        28.12: базы сайта Кати вырезаны вместе с аккаунтом — остаются только папки на компьютере. -> добавка к системной подсказке ("" — баз нет или ход отменён); картинки к найденному
        показываются в фоне. p, quiet, hist — для «Бота персонажа» (pbot.py): чужой персонаж, без событий в окна и
        без картинок, своя переписка вместо истории разговора. info (dict) — что нашлось, для «Проверить ответ»:
        {"found": [...], "empty": [...], "errs": [...]} — подписи баз."""
        if p is None:
            try:
                p = self.personas.get(self.s.get("persona")) or {}
            except Exception:  # noqa: BLE001
                return ""
        emit = (lambda *a, **k: None) if quiet else self.emit
        allb = p.get("knowledge") or []
        q = (text or "").split("\n\nВложения:")[0].strip()
        if not allb or len(q) < 3:
            return ""
        # папка на компьютере — kind "folder" С путём; «Мои папки» на сайте — тоже kind "folder", но с id и без пути
        # (письмо 25.11: «не видит RAG с сайта» — папка сайта уходила в поиск по компьютеру и роняла все знания)
        local = self._persona_local_knowledge(q, [b for b in allb if b.get("kind") == "folder" and b.get("path")], quiet=quiet,
                                              info=info)
        bases = [b for b in allb if not (b.get("kind") == "folder" and b.get("path"))]
        if bases and not self.account.logged_in():   # 28.12: базы сайта Кати вырезаны вместе с аккаунтом — молча ищем только в своих папках
            return local
        if not bases:
            return local
        from concurrent.futures import ThreadPoolExecutor
        from account import AccountError
        labels = ", ".join(f"«{b.get('label')}»" for b in bases)
        emit("tool", name="knowledge", title=f"Ищу в {labels}", status="run")
        if hist is None:
            hist = [{"role": m["role"], "content": m["content"]} for m in self.history[-4:]
                    if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]

        def one(b):
            try:
                return b, self.account.retrieve(q, b, hist), ""
            except AccountError as e:
                return b, None, str(e)
        t0 = time.monotonic()
        with ThreadPoolExecutor(max_workers=min(4, len(bases))) as ex:
            got = list(ex.map(one, bases))
        if turn is not None and turn.cancel.is_set():
            return ""
        parts, empty, errs, images, srcs = [], [], [], [], []
        per = max(1500, 7000 // max(1, len(bases)))           # ~7000 знаков на все базы, но не меньше 1500 на каждую
        for b, r, err in got:
            if err:
                errs.append(f"«{b.get('label')}»: {err}")
            elif r and r["found"]:
                parts.append(f"### Из «{b.get('label')}»\n{r['context'][:per]}")
                images += r["images"]
                srcs += r["sources"]
            else:
                empty.append(f"«{b.get('label')}»")
        log.info("📚 Базы персонажа (%s): найдено в %d из %d за %.1f с%s", labels, len(parts), len(bases),
                 time.monotonic() - t0, ("; ошибки: " + "; ".join(errs)) if errs else "")
        emit("tool", name="knowledge", title=f"Ищу в {labels}", status="error" if errs and not parts else "done",
                  **({"error": errs[0]} if errs and not parts else {}))
        if info is not None:
            for b, r, err in got:
                info.setdefault("errs" if err else "found" if r and r["found"] else "empty", []).append(
                    f"«{b.get('label')}»" + (f": {err}" if err else ""))
        if images and not quiet:
            threading.Thread(target=self._show_rag_images, args=(images,), daemon=True).start()
        out = ""
        if parts:
            out = ("\n\nТВОЯ БАЗА ЗНАНИЙ (сайт Кати) — найдено по вопросу пользователя. Отвечай, опираясь на это: "
                   "где уместно, приводи дословные цитаты и называй источник (книга, глава и стих — или документ и "
                   "страница). Не выдумывай того, чего в найденном нет; если найденное не отвечает на вопрос — скажи "
                   "об этом честно и бережно ответь от себя.\n\n" + "\n\n".join(parts))
            if srcs:
                out += "\n\nИсточники: " + "; ".join(dict.fromkeys(srcs))
        elif empty:
            # «Что ты знаешь?», «о чём ты?» — по таким словам в базе ничего не найти, и персонаж отвечал «в моей базе
            # ничего не нашлось», будто баз нет (письмо 25.11, №985). Теперь он знает, какие базы у него есть
            names = ", ".join(empty)
            one = len(empty) == 1
            out = (f"\n\nТВОИ ЗНАНИЯ — {names} ({'база' if one else 'базы'} на сайте Кати). По словам этого вопроса "
                   f"в {'ней' if one else 'них'} ничего не нашлось. "
                   f"Спрашивают, что ты знаешь, о чём можешь рассказать или чем поможешь, — скажи, что отвечаешь по {names}, "
                   "и предложи спросить о конкретном. Вопрос о другом — ответь от себя и одной фразой скажи, что в "
                   f"{names} об этом нет.")
        if errs and not parts:
            out += f"\n\nБаза знаний сейчас недоступна ({errs[0]}). Ответь от себя и коротко скажи, что база не ответила."
        return local + out

    def _persona_local_knowledge(self, q, folders, quiet=False, info=None):
        """Знания персонажа из папок на этом компьютере (YouTube 27.10: «при создании персонажа нет возможности добавить
        знания из локальной папки, только с сервера»): поиск по отрывкам (knowledge.py, BM25) только в его папках, без
        интернета и входа. -> добавка к подсказке ("" — папок нет)."""
        kn = getattr(self, "knowledge", None)
        if not folders or kn is None:
            return ""
        labels = ", ".join(f"«{b.get('label') or Path(b['path']).name}»" for b in folders)
        paths = [b["path"] for b in folders]
        try:
            rr = getattr(self, "_kb_rerank_ok", lambda: False)()   # мозг — Legasy Brain 🧠: 30 кандидатов, лучшие 6 — реранкер
            res = kn.search(q, limit=30 if rr else 6, within=paths)
            prev = prev_ask(getattr(self, "history", None) or [], q)
            if len(res) < 3 and prev:                     # «а что было дальше?» — слова прошлого вопроса тоже в поиск
                seen = {(r["path"], r["text"][:80]) for r in res}
                res += [r for r in kn.search(prev + " " + q, limit=6, within=paths) if (r["path"], r["text"][:80]) not in seen]
            res = self._kb_rerank(q, res) if rr else res[:6]
        except Exception as e:  # noqa: BLE001
            log.warning("Знания персонажа (папки): %s", e)
            return ""
        log.info("📚 Папки персонажа (%s): найдено отрывков %d", labels, len(res))
        # отзыв 17.11 (человек с книгами в папке персонажа): «то по книге отвечает, то „дай файлы, я прогоню“, хотя всё в
        # подключённой папке; полез в заметки». Модель не знала, что книги у неё есть, — видела только «ничего не нашлось».
        # Теперь всегда: какие файлы в папке, искать дальше самой (search_documents ищет и в её папках), не просить их у
        # человека и не лезть в его заметки
        files = folder_files(kn, paths)
        have = (f" В них: {', '.join(files[:12])}" + (f" и ещё {len(files) - 12}" if len(files) > 12 else "") + "." if files else "")
        rule = (" Эти файлы уже у тебя — НЕ проси человека прислать их или «полный текст». Нужного нет в отрывках — поищи "
                "сама: search_documents с другими словами (имена, события, названия глав). Нужна вся глава, сюжет целиком "
                "или «что было дальше» — не говори «надо прочитать весь текст», а читай: search_documents с file (имя книги) "
                "и from (номер отрывка), порцию за порцией, сколько нужно для ответа; оглавление книги с номерами глав — "
                "search_documents с одним file. Заметки человека (find_notes) не "
                "трогай, если он сам о них не просит.")
        if quiet:                                     # «Бот персонажа»: действий у него нет — искать дальше нечем
            rule = " Это всё, что нашлось к вопросу, — других поисков не будет."
        if info is not None:
            info.setdefault("found" if res else "empty", []).append(labels)
        if not res:
            busy = any(st.get("busy") for st in getattr(kn, "fstate", {}).values())
            if busy:
                return (f"\n\nТвои папки со знаниями ({labels}) ещё читаются — новые файлы проиндексируются за несколько "
                        f"минут.{have} Скажи об этом честно и предложи спросить чуть позже; не выдумывай.")
            return (f"\n\nТВОИ ПАПКИ СО ЗНАНИЯМИ ({labels}).{have} По словам этого вопроса ничего не нашлось.{rule} "
                    "Не нашла и так — скажи честно, что в этих файлах ответа не нашла; от себя — только с этой оговоркой. "
                    "Спрашивают, что ты знаешь или о чём можешь рассказать, — назови эти папки и файлы.")
        if not quiet:
            self.emit("tool", name="knowledge", title=f"Найдено в {labels}", status="done")
        return (f"\n\nТВОЯ БАЗА ЗНАНИЙ (папки на компьютере пользователя: {labels}).{have} Найдено по вопросу — отвечай, "
                f"опираясь на это, называй файл, откуда взято; чего в найденном нет — не выдумывай.{rule}\n\n"
                + "\n\n".join(f"### Файл «{Path(r['path']).name}»" + (f" · отрывок {r['i'] + 1} из {r['of']}" if r.get("of") else "")
                                + f"\n{r['text'][:1500]}" for r in res)[:7000])

    def _show_rag_images(self, images):
        """Картинки к найденному (гравюры, схемы) — в виджет: скачиваем с сайта с токеном входа (до трёх, каждая
        меньше 3 МБ) и отдаём окну как data:-адреса."""
        import base64
        import httpx
        out = []
        for im in images[:3]:
            try:
                r = httpx.get(im["url"], timeout=20, follow_redirects=True,
                              headers={"Authorization": "Bearer " + self.account.token()})
                ct = r.headers.get("content-type", "")
                if r.status_code == 200 and ct.startswith("image/") and len(r.content) < 3_000_000:
                    out.append({"src": f"data:{ct.split(';')[0]};base64," + base64.b64encode(r.content).decode(),
                                "title": im.get("title") or ""})
            except Exception as e:  # noqa: BLE001
                log.info("Картинка из базы не скачалась (%s): %s", im.get("url"), e)
        if out:
            self.emit("media", items=out)

    def _early_done(self, turn):
        """Фоновую задачу только запустили (start_task), а модель уже говорит «Готово», «Сделал», «Вот презентация» —
        результата ещё нет (отзыв 13.10: «говорит "Сделала!", а результат через 20–60 минут или нет»). -> поправка или ""."""
        if "start_task" not in (getattr(turn, "tools_ok", None) or []):
            return ""
        t = (turn.full or "").lower()
        if not EARLY_DONE_RX.search(t) or LATER_RX.search(t):
            return ""
        log.warning("⚠ Модель сказала «готово» сразу после запуска задачи: %s", turn.full[:120])
        return "Поправлюсь: задача только началась — результат появится позже, я сообщу, когда всё будет готово."

    # Владелец 07.12 (00:4x и 00:52): «сделай в полный рост, а платье — зелёным» и «Сгенерируй фото девушки в зелёном платье» —
    # модель ответила «Готово, фото на экране», не вызвав photo. Сказала «сделала / сделаю» про картинку — рисует программа
    # (как «запомни» за модель): обещание становится правдой, а не поправкой «на самом деле не сделано»
    PIC_SAID = re.compile(r"(?<![а-яё])(?:готов\w*|сделал\w*|сделаю|нарисовал\w*|нарисую|рисую|сгенерировал\w*|сгенерирую|"
                          r"переделал\w*|переделаю|на\s+экране|в\s+«?рисунк)", re.I)
    PIC_NO = re.compile(r"(?<![а-яё])(?:не\s+могу|не\s+буду|не\s+стану|не\s+умею|не\s+получится|не\s+подключ|откажусь|нельзя)", re.I)

    def _photo_for_model(self, said, turn, called, sentences):
        """-> True, если программа пыталась нарисовать и не вышло (поправка уже сказана — «Каркас хода» молчит)."""
        if getattr(turn, "raw", False) or getattr(turn, "greet", False):
            return False
        try:
            import tools_photo
            if not tools_photo.caps(self.s)["gen"]:
                return False
            ans = turn.full or ""
            op = tools_photo.photo_asked(said, self.workspace)
            if not op or not self.PIC_SAID.search(ans) or self.PIC_NO.search(ans) or ans.rstrip().endswith("?"):
                return False
            if op == "edit" and not tools_photo.caps(self.s)["edit"]:
                return False
        except Exception:  # noqa: BLE001
            log.debug("фото за модель: проверка", exc_info=True)
            return False
        ask = re.sub(r"\s+", " ", str(said or "").split("\n\nВложения:")[0]).strip()
        args = {"op": op, "prompt": ask}
        if op == "edit" and tools_photo.attached_images(said):   # правим приложенное, а не последнюю картинку (№1365)
            args["files"] = tools_photo.attached_images(said)
        if op == "make":                                # «шапку для ютуб-канала «…»» — обложка нужного размера с надписью
            import banner
            fmt, title = banner.guess(ask)
            if fmt:
                args.update(format=fmt, text=title)
        log.warning("🖼 Просили %s картинку, модель сказала «сделала», но photo не вызвала — рисую сама", "переделать" if op == "edit" else "нарисовать")
        self.emit("tool", name="photo", title="Фото", status="run", args=args)
        try:
            res = tools_photo.t_photo(args, {"settings": self.s, "workspace": self.workspace, "engine": self})
        except Exception as e:  # noqa: BLE001 — ToolError и сбои сети: честно, одной фразой
            why = re.sub(r"^облако не нарисовало:\s*", "", str(e).split(" — ")[0].strip()) or "генератор не ответил"
            self.emit("tool", name="photo", title="Фото", status="error", args=args, result=f"Ошибка: {why}")
            fix = f"Поправлюсь: картинку я на самом деле не {'переделала' if op == 'edit' else 'нарисовала'} — {why}. Попробовать ещё раз?"
            turn.full = (ans.rstrip() + " " + fix).strip()
            sentences.put(fix)
            return True
        called.add("photo")
        self.emit("tool", name="photo", title="Фото", status="done", args=args, result=res)
        if not re.search(r"на\s+экране|рисунк", ans, re.I):
            note = "Картинка на экране и в «Рисунках» → «Фото»."
            turn.full = (ans.rstrip() + " " + note).strip()
            sentences.put(note)
        return False

    def _fake_reminder(self, said, turn):
        """Модель сказала «поставила напоминание», а инструмент не вызывала (бывает у небольших моделей) — честно
        предупредить, а не оставить человека с несуществующим напоминанием. -> текст предупреждения или ""."""
        if getattr(turn, "raw", False) or getattr(turn, "greet", False):
            # владелец 21.11, 21:08: «С возвращением» — «напоминание… уже поставила на 21:26» (правда: поставлено в 19:26
            # без модели), а следом «⚠ на самом деле не поставлено». Служебное поручение (приветствие, дело по расписанию) —
            # не просьба человека: проверять нечего
            return ""
        if not re.search(r"\bнапомни|\bнапоминай|\bразбуди|будильник на|таймер на|засеки|"
                         r"(?:поставь|сделай|заведи)\s+(?:мне\s+)?(?:будильник|таймер|напоминание)", (said or "").lower()):
            return ""
        if any(n in ("set_reminder", "cancel_reminder", "list_reminders") for n in getattr(turn, "tools_ok", [])):
            return ""
        from quality import remind_placed
        if remind_placed(getattr(turn, "tools_ok", None) or (), getattr(turn, "done_calls", None) or ()):
            return ""                                  # «Дела» (dela) поставили или перенесли — стоит (1.1.68)
        full_ = (turn.full or "").strip()
        if full_.endswith("?") or "Поправлюсь" in full_ or "не поставлено" in full_:
            # №1414 (10.12): «Подтверждаю: напомнить в 14:40… Это верно?» — вопрос, а не «поставила»; и правду уже сказали
            # (ворота хода, REMIND_NOT_SET) — второй раз не говорим
            return ""
        if self._reminder_says_exists(turn.full):
            return ""                                  # о напоминании, которое правда стоит (поставлено раньше), — правда
        if not re.search(r"напомн|постав|установ|готово|сделано|добавил|запланир|будильник|таймер", turn.full.lower()):
            return ""
        log.warning("⚠ Модель сказала, что поставила напоминание, но инструмент не вызвала: %s", said[:120])
        # №1414: без «модель не вызвала инструмент» и «студии» — человеку это ни о чём; что сказать, чтобы встало
        return "⚠ Напоминание пока не поставлено — скажите ещё раз, например: «напомни в 14:40 зайти к Ире», и я поставлю."

    def _reminder_says_exists(self, answer):
        """Ответ называет время, на которое у человека правда стоит напоминание (например, поставленное раньше без модели):
        «уже поставила на 21:26» — правда, а не выдумка. Сверка по списку напоминаний, не по словам."""
        times = set(re.findall(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", answer or ""))
        if not times:
            return False
        try:
            items = list(getattr(self.reminders, "items", None) or [])
        except Exception:  # noqa: BLE001
            return False
        have = set()
        for x in items:
            at = str(x.get("at") or x.get("when") or "")
            m = re.search(r"T(\d{2}):(\d{2})", at)
            if m:
                have.add((str(int(m[1])), m[2]))
        return any((str(int(h)), mm) in have for h, mm in times)

    def _set_reminder_fast(self, r, via=None):
        """«Напомни…» разобрали сами — ставим без модели и подтверждаем одной фразой."""
        from when import describe_repeat, human
        item = self.reminders.add(r["at"], r["text"], r["repeat"], r["kind"], extra={"note": r.get("note")})
        rep = describe_repeat(r["repeat"])
        if item.get("exists") and not r.get("att"):
            # шаг 3 плана: такое уже стоит — «отмени» следом не должно снять единственное (ревью 1.1.69), говорим правду
            what_ = r["text"].rstrip(".")
            from outcome import low as _low
            self._say_quick(f"Уже стоит: {_low(what_)} — {human(r['at'])}" + (f", {rep}" if rep else "") + ".", r.get("said") or r["text"], via)
            return
        self._last_made = (item["id"], r["kind"], time.monotonic())      # «отмени» сразу следом — снять это (acts_quick._undo_cmd)
        if r["kind"] == "timer":
            msg = f"Таймер — {human(r['at'])}."
        elif r["kind"] == "alarm":
            msg = f"Будильник — {human(r['at'])}" + (f", {rep}" if rep else "") + "."
        else:
            msg = (f"Хорошо, буду напоминать {rep}: {r['text'].rstrip('.')}. Первый раз — {human(r['at'])}." if rep else
                   f"Хорошо, напомню {human(r['at'])}: {r['text'].rstrip('.')}.")
        if r.get("att"):                                  # напоминание с картинками (engine_answer._reminder_with_files)
            pics = all(f["kind"] == "image" for f in r["att"])
            many = len(r["att"]) > 1
            msg += (" Картинки будут прямо в напоминании." if pics and many else " Картинка будет прямо в напоминании." if pics
                    else " Файлы будут прямо в напоминании." if many else " Файл будет прямо в напоминании.")
        log.info("⏰ Поставлено (без модели): %s — %s %s", r["text"], r["at"], rep)
        self.emit("reminder_set", item=self._reminder_public(item), text=msg)
        self._say_quick(msg, r.get("said", r["text"]), via)

    def _drain_worker(self, turn, sentences):
        """Вместо озвучки для ответа в Telegram: дома не говорим, только вычитываем очередь фраз и отпускаем метки
        ("sync", Event) — их ждёт, например, _confirm, пока договорится сказанное."""
        while True:
            s = sentences.get()
            if s is None:
                break
            if isinstance(s, tuple):
                s[1].set()

    def _tg_transcribe(self, ogg):
        """Голосовое из Telegram (OGG/Opus) → текст тем же слухом, что дома."""
        from eyes import ffmpeg_path
        exe = ffmpeg_path()
        if not exe:
            raise RuntimeError("нет ffmpeg, чтобы прочитать голосовое")
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}     # Windows: CREATE_NO_WINDOW — без окна консоли
        r = subprocess.run([exe, "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1"],
                           input=ogg, capture_output=True, timeout=120, **kw)
        if r.returncode or not r.stdout:
            raise RuntimeError("голосовое не прочиталось")
        for _ in range(180):                     # программа только запустилась — подождём слух (до 90 с)
            if getattr(self, "vosk_stt", None) is not None or getattr(self, "names_off", False) or self.stopping.is_set():
                break
            time.sleep(0.5)
        stt = self.current_stt()
        if stt is None:
            raise RuntimeError("слух ещё загружается — попробуйте через минуту")
        try:
            return stt.transcribe(r.stdout).strip()
        except Exception as e:  # noqa: BLE001
            if getattr(self, "vosk_stt", None) and stt is not self.vosk_stt:
                log.warning("%s не распознал голосовое (%s) — Vosk", getattr(stt, "name", "?"), e)
                return self.vosk_stt.transcribe(r.stdout).strip()
            raise

    def transcribe_file(self, path, cancel=None, chunk=22.0, progress=None):
        """Аудио или видео любой длины -> [(начало_с, конец_с, текст)]: режем по тихим местам на куски до chunk секунд
        (~22 с уверенно слышит GigaAM) и распознаём тем же слухом, что дома; не вышло — запасным Vosk.
        Работает долго (на чтение файла ffmpeg даётся до 30 мин); cancel прерывает между кусками;
        progress(сделано_с, всего_с) — после каждого куска (плагин «Расшифровка», 1.0.33)."""
        import numpy as np
        from eyes import ffmpeg_path
        exe = ffmpeg_path()
        if not exe:
            raise RuntimeError("нет ffmpeg")
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run([exe, "-loglevel", "error", "-i", str(path), "-vn", "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1"],
                           capture_output=True, timeout=1800, **kw)
        if r.returncode or not r.stdout:
            raise RuntimeError("не получилось прочитать звук из файла: " + (r.stderr or b"").decode(errors="replace")[-200:])
        for _ in range(180):                          # программа только запустилась — подождём слух (до 90 с)
            if getattr(self, "vosk_stt", None) is not None or getattr(self, "names_off", False) or self.stopping.is_set():
                break
            time.sleep(0.5)
        stt = self.current_stt()
        if stt is None:
            raise RuntimeError("слух ещё загружается — попробуйте через минуту")
        a = np.frombuffer(r.stdout, dtype=np.int16)
        sr, n = 16000, len(a)
        win = int(0.03 * sr)
        energy = np.sqrt(np.convolve(a.astype(np.float32) ** 2, np.ones(win) / win, mode="same")) if n else np.array([])
        out, start = [], 0
        while start < n:
            if cancel is not None and cancel.is_set():
                break
            end = min(n, start + int(chunk * sr))
            if end < n:                                   # конец куска — в самом тихом месте последних 6 с (кусок не короче 8 с)
                lo = max(start + int(8 * sr), end - int(6 * sr))
                seg = energy[lo:end]
                if len(seg):
                    end = lo + int(np.argmin(seg))
            pcm = a[start:end]
            if len(pcm) > sr // 4 and float(np.abs(pcm).max()) > 300:      # тишину и обрывки короче 0,25 с не распознаём
                try:
                    txt = stt.transcribe(pcm.tobytes()).strip()
                except Exception as e:  # noqa: BLE001
                    if getattr(self, "vosk_stt", None) and stt is not self.vosk_stt:
                        txt = self.vosk_stt.transcribe(pcm.tobytes()).strip()
                    else:
                        raise RuntimeError(f"распознавание: {e}") from e
                if txt:
                    out.append((start / sr, end / sr, txt))
            start = end
            if progress is not None:
                try:
                    progress(start / sr, n / sr)
                except Exception:  # noqa: BLE001 — ход работы не должен ронять распознавание
                    pass
        return out

    def _tg_voice_reply(self, answer, bot=None):
        """На голосовое — ещё и голосом: тем же голосом персонажа, файлом OGG/Opus (как голосовые в Telegram)."""
        from eyes import ffmpeg_path
        text = speakable(answer)[:1500]
        exe = ffmpeg_path()
        if not text or not exe:
            return
        voice = self._voice_cfg()
        for eng in self._engines_for_speech(voice):
            try:
                rate, buf = None, bytearray()
                for r_, pcm in eng.synth(pronounce(text, remote=isinstance(eng, RemoteTTS)), voice, 1.0):
                    rate = rate or r_
                    buf += pcm
                if not buf:
                    continue
                kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
                r = subprocess.run([exe, "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
                                    "-c:a", "libopus", "-b:a", "32k", "-f", "ogg", "pipe:1"],
                                   input=bytes(buf), capture_output=True, timeout=120, **kw)
                if r.returncode == 0 and r.stdout:
                    (bot or self.telegram).send_voice(r.stdout)
                    return
            except Exception as e:  # noqa: BLE001
                log.info("Голосовой ответ в Telegram (%s): %s", type(eng).__name__, e)


def prev_ask(history, q):
    """Прошлый вопрос человека, если нынешний короткий и продолжает его («а дальше?», «кто это сделал?») — его слова тоже
    в поиск по папкам персонажа (отзыв 17.11 «книги»). Длинный самостоятельный вопрос — пусто."""
    if len((q or "").split()) > 8:
        return ""
    asks = [m.get("content") for m in history if m.get("role") == "user" and isinstance(m.get("content"), str)]
    asks = [a for a in asks if a.strip() and a.strip() != (q or "").strip()]
    return asks[-1][:300] if asks else ""


KB_NOTES_RX = re.compile(r"заметк|записк|в записях|мои записи|дневник|напомина|в (?:моей )?памяти|обо мне", re.I)


def folder_files(kn, paths):
    """Имена файлов, уже прочитанных в папки персонажа, — чтобы модель знала, что книги у неё есть (отзыв 17.11 «книги»)."""
    pre = [Path(os.path.expanduser(str(p))).resolve().as_posix().rstrip("/") + "/" for p in paths]
    try:
        keys = list(getattr(kn, "index", {}) or {})
        cloud = kn.root.resolve().as_posix().rstrip("/") + "/" in pre       # «Облако Кати» — файлы «Знаний» без «@»
    except Exception:  # noqa: BLE001
        return []
    names = sorted({Path(k[1:]).name for k in keys if k.startswith("@") and any(k[1:].startswith(x) for x in pre)}
                   | ({Path(k).name for k in keys if not k.startswith("@")} if cloud else set()))
    return names


def _who_am_i():
    """Имя для автоподключения — как человек назван в системе (полное имя, иначе логин); не вышло — «Без имени»."""
    import getpass
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001
        return "Без имени"
    full = ""
    try:
        if os.name == "nt":
            import ctypes
            n = ctypes.c_ulong(0)
            ctypes.windll.secur32.GetUserNameExW(3, None, ctypes.byref(n))     # NameDisplay: «Михаил Исаев»
            if n.value:
                buf = ctypes.create_unicode_buffer(n.value)
                if ctypes.windll.secur32.GetUserNameExW(3, buf, ctypes.byref(n)):
                    full = buf.value
        else:
            import pwd
            full = (pwd.getpwnam(user).pw_gecos or "").split(",")[0]
    except Exception:  # noqa: BLE001
        full = ""
    return (full or user or "Без имени").strip()[:80]
