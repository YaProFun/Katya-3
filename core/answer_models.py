"""Ответ, часть «какая модель отвечает» (примесь AnswerMixin, core/engine_answer.py; чистое ядро 1.0.10): модель персонажа,
запасные пути (своя модель), проба действий, медленная своя модель, ожидание. Облако Кати вырезано — его ветки
оставлены пустышками, чтобы старые вызовы не ломались."""
from engine_base import *  # noqa: F401,F403 — общие импорты и помощники движка


class ModelsMixin:
    def _slow_local(self, prof, sec):
        """Своя модель на этом компьютере думает больше минуты до первого слова (отчёты №121–124, 19.10: llama3 8B на
        4 ядрах без видеокарты — «думает по 600 секунд»): один раз за запуск сказать, что делать, а не молча ждать."""
        url = str(prof.get("base_url") or "")
        if sec < 60 or getattr(self, "_slow_said", False) or not re.search(r"//(127\.0\.0\.1|localhost|\[::1\])[:/]", url):
            return
        self._slow_said = True
        log.warning("Своя модель %s отвечает медленно: первые слова через %.0f с", prof.get("model") or url, sec)
        self.note(f"Модель на этом компьютере начала отвечать только через {round(sec)} с — ей не хватает мощности (нужна "
                  "видеокарта или модель полегче). Возьмите лёгкую (в Ollama: qwen3:1.7b или qwen2.5:3b) — студия → «Мозг».")

    def _coder_brain(self, prof):
        """№370 (28.10): «мозг» — модель для программирования (qwen2.5-coder:7b): по-русски отвечает плохо, сбивается на
        английский и печатает JSON вместо ответа. Один раз за запуск сказать, какую взять для разговора."""
        name = str((prof or {}).get("model") or "")
        if getattr(self, "_coder_said", False) or not self.CODER_RX.search(name):
            return False
        try:
            if self.s.get("persona") == "agent":           # Кодер со своей моделью для кода — так и задумано
                return False
        except Exception:  # noqa: BLE001
            pass
        self._coder_said = True
        log.warning("Мозг — модель для кода (%s): для разговора не годится", name)
        self.note(f"Сейчас «мозг» — модель для программирования ({name}): по-русски она говорит плохо и сбивается на английский. "
                  "Для разговора возьмите обычную — в Ollama qwen2.5:7b или qwen3:8b — в студии → «Мозг». "
                  "Модель для кода пригодится Кодеру.")
        return True

    def persona_llm(self, pid=None):
        """Модель, которой думает персонаж: своя (llm.persona = {pid: id профиля} — студия → «Персонажи» → «Мозг»),
        иначе общая (llm.active). Пакет 27.10, №346 и отзывы с YouTube: «разным персонажам — разных ИИ: один на GPT,
        второй на Gemini, третий на Claude» — раньше мозг был один на всех и его надо было переключать вручную."""
        pid = pid or self.s.get("persona")
        own = ((self.s.get("llm", "persona") or {}).get(pid) or "") if pid else ""
        profs = self.s.get("llm", "profiles") or {}
        if own and own in profs:
            # №403 (29.10): у одного сервера (Ollama) много моделей — персонажу своя модель того же профиля
            # (llm.persona_model[id]); раньше выбор модели менял профиль у всех, «слетало к последнему»
            m = ((self.s.get("llm", "persona_model") or {}).get(pid) or "").strip()
            return dict(profs[own], model=m) if m and not profs[own].get("cloud") else dict(profs[own])
        return self.s.active_llm()

    def _contact_maybe(self):
        """Облако Кати вырезано: автоподключения и опроса контакта больше нет."""
        return None

    def _trial_llm(self):
        """Пробный разговор сайта (облако Кати) вырезан: без подключённой модели ответить нечем -> None."""
        return None

    def llm_profile(self):
        """Модель для фоновых задач: своя из настроек задач, иначе активная."""
        pid = self.s.get("tasks", "llm") or ""
        profs = self.s.get("llm", "profiles") or {}
        return dict(profs[pid], id=pid) if pid in profs else self.s.active_llm()

    def max_steps(self):
        return int(self.s.get("tasks", "max_steps") or 80)

    def code_auto_run(self):
        return bool(self.s.get("tasks", "auto_run"))

    @staticmethod
    def _cloud_said(prof, e):
        """Облако Кати вырезано: его ошибок больше не бывает."""
        return False

    def _cloud_fallback(self, prof, e):
        """Облако Кати вырезано: запасного мозга для него нет."""
        return None

    def _own_fallback(self, prof, e):
        """Своя модель не отвечает: облака Кати больше нет, поэтому один раз за запуск подсказка, что сделать.
        -> профиль запасной модели или None."""
        from health import brain_kind, why_kind
        if brain_kind(prof) not in ("local", "server") or why_kind(e) != "connect":
            return None
        if not getattr(self, "_own_fb_hinted", False):
            self._own_fb_hinted = True
            self.note("Своя модель не отвечает: запустите LM Studio или Ollama (модель должна быть загружена).")
        return None

    def _tools_key(self, prof):
        """Ключ, под которым запоминается режим инструментов модели (llm.tools_modes): «адрес|модель»."""
        return f"{(prof or {}).get('base_url', '').rstrip('/')}|{(prof or {}).get('model', '')}"

    def probe_tools_bg(self, force=False):
        """Узнать в фоне (поток probe-tools), умеет ли активная модель вызывать инструменты и как: native, prompt
        или none. Один раз на «адрес|модель»; force — проверить заново."""
        prof = self.s.active_llm()
        if not prof:
            return
        key = self._tools_key(prof)
        modes = self.s.get("llm", "tools_modes") or {}
        # tools_probe_v 2: проверка первой версии ошибочно записывала «думающие» модели в «не умеет» (none);
        # v3 (22.10): Legasy Brain 🧠 отклоняло проверку из-за chat_template_kwargs, и модель записывалась в «описанием
        # в тексте» (prompt) — такие записи один раз сбрасываем, чтобы проверить заново; найденные native остаются
        # v4 (22.10, вечер): настоящая причина — сайт превращал пустой объект {} в схеме функции в [] (cloud.php
        # chat_schema_fix); после обновления сайта — проверить ещё раз
        # v5 (23.10): «none» больше не выводится из проверки — прежние записи «none» сбрасываем
        if self.s.get("llm", "tools_probe_v") != 5:
            keep = ("native",) if self.s.get("llm", "tools_probe_v") != 4 else ("native", "prompt")
            stale = {k: v for k, v in modes.items() if v in keep}
            with self.s._lock:
                self.s.data.setdefault("llm", {})["tools_modes"] = stale
            self.s.update({"llm": {"tools_probe_v": 5}})
            modes = stale
        if key in self._probing or (not force and key in modes):
            return
        self._probing.add(key)

        def run():
            try:
                mode = probe_tools(prof)
                if mode is None:                      # сервер не ответил — не запоминаем, спросим в следующий раз
                    return
                self.s.update({"llm": {"tools_modes": {key: mode}}})
                if mode == "none":
                    self.note("Эта модель не умеет выполнять действия (музыка, скриншоты, программы) — только отвечать")
            except Exception as e:  # noqa: BLE001
                log.info("Проверка инструментов не удалась: %s", e)
            finally:
                self._probing.discard(key)
        threading.Thread(target=run, name="probe-tools", daemon=True).start()

    CLOUD_OFFER_SEC = 40        # своя модель молчит дольше — «Ответить через Катю» в виджете (commands_brain ask_cloud)

    def _wait_watch(self, turn):
        """№446 (ПК 0.76, 31.10: «неимоверно долго отвечает, устал ждать, непонятно, что не так»): «Думаю…» висело 5 минут,
        а виджет говорил только «Модель отвечает долго — 307 с». Пока у хода нет ни слова, через WAIT_NOTE_SEC в строке
        состояния — чего ждём (сервер не ответил / модель размышляет / готовит действие / медленная модель) и что можно
        сделать (llm.wait_hint); обновляется раз в 5 с, с первым словом или концом хода убирается. Приветствие, на которое
        модель не ответила за GREET_LATE_SEC, отменяется: человек уже за компьютером, «с возвращением» через 5 минут ни к чему."""
        from llm import ollama_diag, wait_hint, wait_info
        t0, shown, last = time.monotonic(), "", 0.0
        diag, asked, offered = [""], [False], [False]

        def ask_diag(base, model):                     # 30.11: спросить Ollama, почему долго (в фоне — строка не ждёт)
            d = ollama_diag(base, model)
            if d:
                diag[0] = d
                log.info("🐢 Своя модель медленная: %s", d)
        try:
            while not turn.cancel.wait(1.0):
                sec = time.monotonic() - t0
                if getattr(turn, "ended", False) or self.turn is not turn or turn.full.strip() or sec > 1800:
                    break
                if getattr(turn, "greet", False) and sec >= self.GREET_LATE_SEC:
                    with self._turn_lock:
                        if self.turn is turn:
                            self._cancel_locked()
                            self.set_state("idle")
                    log.info("👋 Приветствие опоздало (%.0f с без ответа модели) — молчу", sec)
                    break
                if sec < self.WAIT_NOTE_SEC or turn.via or getattr(turn, "via_job", False) or time.monotonic() - last < 5:
                    continue
                info = wait_info(turn.cancel)
                if info and info.get("base") and not asked[0] and not str(info.get("base")).startswith("https://"):
                    asked[0] = True                      # своя модель (не облако, не сервис по https) — спросить один раз
                    threading.Thread(target=ask_diag, args=(info["base"], info.get("model")), name="ollama-diag", daemon=True).start()
                self.note(wait_hint(sec, info, getattr(turn, "think_auto", False), diag[0]))
                shown, last = self.status.get("note") or "", time.monotonic()
                if sec < self.WAIT_NOTE_SEC + 2:
                    log.info("⏳ Модель молчит %.0f с: %s", sec, (info or {}).get("phase", "действие") +
                             (f", размышлений {info['reasoning']} симв." if info and info.get("reasoning") else ""))
        except Exception:  # noqa: BLE001 — строка ожидания не должна ронять ход
            log.debug("ожидание ответа", exc_info=True)
        finally:
            if shown and self.status.get("note") == shown:
                self.note("")
            if offered[0]:
                self.emit("own_slow", on=False)

    def _net_closed(self):
        """«Сеть Кати» не для этого разговора: детский режим или «Для старших» — только главный мозг YaPro_Katya_3."""
        try:
            kids = getattr(self, "kids", None)
            if kids and kids.on():
                return True
            senior = getattr(self, "senior", None)
            return bool(senior is not None and senior.on())
        except Exception:  # noqa: BLE001
            return True

    def _net_rules_ok(self):
        """Правила сети проверены подписью и сеть включена (katyanet.rules_ok — в фоне, раз в час)."""
        try:
            import katyanet
            return katyanet.rules_ok(self)
        except Exception:  # noqa: BLE001
            return False
