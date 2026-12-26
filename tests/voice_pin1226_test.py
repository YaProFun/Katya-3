"""26.12: «говорит и пишет она то на русском одним голосом, то на английском уже другим. То зависает».

Три правила (п. 6 выпуска 1.0.3):
1) Один голос на весь ответ: английские/немецкие куски по умолчанию читает тот же голос персонажа
   (tts.english=False); прежнее смешение — только при явном tts.english=True.
2) Голос не меняется сам посреди разговора: _vosk_slow больше не ставит Piper.
3) Один голос на запуск: если Vosk выбран, но к первой фразе ещё не готов (докачивается/загружается) —
   до перезапуска говорим Piper, а не «первый ответ Piper, второй Vosk». Ручная смена голоса/персонажа
   снимает этот выбор (commands_brain).
4) Берётся первая фраза быстро: _wait_vosk_tts не ждёт загрузку голоса в потоке речи (раньше до 40 с).
"""
import os
import sys
import time
import types
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


import engine_remote as ER  # noqa: E402


class FakeS:
    def __init__(self, tts=None, ui=None):
        self.d = {"tts": dict(tts or {"engine": "vosk"}), "ui": dict(ui or {})}

    def get(self, *k):
        v = self.d
        for x in k:
            v = (v or {}).get(x) if isinstance(v, dict) else None
        return v


class FakeVosk:
    def __init__(self, ready=False, installed=True, error=""):
        self.ready, self._installed, self.error = ready, installed, error
        self.load_s = 0

    def installed(self):
        return "vosk-model-tts-ru-0.9-multi" if self._installed else None


class FakePiper:
    def __init__(self, has=True):
        self._has = has
        self.synth_calls = []

    def has(self, vid):
        return self._has


class FakeEspeak:
    def available(self):
        return False


VOICE = {"piper": "ru_RU-denis-medium"}


def me(vosk, piper_has=True):
    return types.SimpleNamespace(s=FakeS(), vosk_tts=vosk, piper=FakePiper(piper_has), espeak=FakeEspeak(),
                                 _vosk_loading=False)


# ── 1. Один голос на запуск ──
o = me(FakeVosk(ready=False, installed=False))
a = ER.RemoteMixin._engines_for_speech(o, VOICE)
ok(o.piper in a and o.vosk_tts not in a and getattr(o, "_voice_pin", None) == "piper",
   "Vosk ещё качается — первую фразу читает Piper (запасной голос есть)")
o.vosk_tts.ready = True                       # догрузился между ответами
b = ER.RemoteMixin._engines_for_speech(o, VOICE)
ok(o.piper in b and o.vosk_tts not in b, "…а следующий ответ — ТЕМ ЖЕ голосом Piper, а не Vosk (один голос на запуск)")

o = me(FakeVosk(ready=True))
a = ER.RemoteMixin._engines_for_speech(o, VOICE)
ok(a == [o.vosk_tts] and o._voice_pin == "vosk", "Vosk готов на первую фразу — говорим только им")
o.vosk_tts.error = "сломался"
b = ER.RemoteMixin._engines_for_speech(o, VOICE)
ok(o.piper in b, "готовый Vosk сломался посреди разговора — запасной голос, а не тишина")

# Vosk вообще не установлен и не качается (нет настройки/движок не выбран) — просто Piper
o = me(FakeVosk(ready=False, installed=False), piper_has=False)
a = ER.RemoteMixin._engines_for_speech(o, VOICE)
ok(a == [], "ни Vosk, ни Piper, ни eSpeak — цепочка пустая (честно: говорить нечем)")

# «prefer: piper» у персонажа — Piper и раньше ставился, поведение то же
o = me(FakeVosk(ready=True))
a = ER.RemoteMixin._engines_for_speech(o, dict(VOICE, prefer="piper"))
ok(o.piper in a and o.vosk_tts not in a, "персонаж выбрал Piper (prefer) — Vosk его не подменяет")

# выключенная речь — []
o = types.SimpleNamespace(s=FakeS({"engine": "off"}), vosk_tts=FakeVosk(), piper=FakePiper(), espeak=FakeEspeak())
ok(ER.RemoteMixin._engines_for_speech(o, VOICE) == [], "голос выключен — цепочка пустая")

# ── 2. Ждём первую фразу сразу ──
o = me(FakeVosk(ready=False, installed=True))
o._vosk_loading = False
calls = []
o.ensure_vosk_tts = lambda: calls.append("ensure")
t0 = time.monotonic()
ER.RemoteMixin._wait_vosk_tts(o, VOICE)
dt = time.monotonic() - t0
ok(dt < 0.5 and calls == ["ensure"], f"_wait_vosk_tts только запускает загрузку в фоне и не ждёт: {dt:.3f} с")
o._vosk_loading = True
o.ensure_vosk_tts = lambda: calls.append("again")
t0 = time.monotonic()
ER.RemoteMixin._wait_vosk_tts(o, VOICE, limit=40)
ok(time.monotonic() - t0 < 0.5 and "again" not in calls, "загрузка уже идёт (40 с по старому коду) — не ждём и не запускаем дважды")
o = me(FakeVosk(ready=False, installed=True), piper_has=True)
o._vosk_loading = True
t0 = time.monotonic()
ER.RemoteMixin._wait_vosk_tts(o, dict(VOICE, prefer="piper"))
ok(time.monotonic() - t0 < 0.5, "персонаж на Piper — Vosk не ждём вовсе")

# ── 3. Сброс выбора голоса руками ──
src = (ROOT / "core/commands_brain.py").read_text(encoding="utf-8")
ok('self._voice_pin = None' in src and 'before.get("persona") != after.get("persona")' in src,
   "смена голоса или персонажа руками снимает «залипание» Piper")

# ── 4. Автоперехода Vosk→Piper больше нет ──
o = types.SimpleNamespace(s=FakeS({"engine": "vosk"}), vosk_tts=FakeVosk(), note=lambda t: None)
for _ in range(6):
    ER.RemoteMixin._vosk_slow(o, 55, 5.3)
ok(o.s.d["tts"]["engine"] == "vosk" and "auto_piper" not in o.s.d["tts"], "медленные фразы — голос не переключается сам")

# ── 5. Голос один и он русский — модель отвечает по-русски (иначе тот же голос читает английский текст по-русски) ──
import answer_prompt as AP  # noqa: E402


def ctx(ui, eng, text):
    fake = types.SimpleNamespace(
        conv=types.SimpleNamespace(turn_note=lambda: ""), _scene_on=lambda: False,
        s=types.SimpleNamespace(get=lambda *k: {"ui": {"lang": ui}, "tts": {"english": eng}}.get(k[0], {}).get(k[1])),
        skills=types.SimpleNamespace(hint_for=lambda q: ""), rules_line=lambda: "",
        mine_now_line=lambda: "", media_now_line=lambda: "", _slim_prompt=lambda: False)
    return AP.PromptMixin._turn_context(fake, text)


a = ctx("ru", False, "What's the weather?")
ok("Голос Кати только русский" in a and "ответь по-английски" not in a,
   "tts.english=False: английский вопрос — модель отвечает по-русски (один русский голос)")
b = ctx("ru", True, "What's the weather?")
ok("ответь по-английски" in b and "Голос Кати только русский" not in b,
   "tts.english=True: английский вопрос — модель отвечает по-английски (второй голос есть)")
c = ctx("ru", False, "Привет, как дела?")
ok("по-английски" not in c and "Голос Кати только русский" not in c, "русский вопрос — лишних подсказок о языке нет")
d = ctx("en", False, "Привет, как дела?")
ok("голос Кати только русский" in d and "ответь по-английски" not in d,
   "интерфейс английский, голос один русский — русскому собеседнику отвечаем по-русски")

print("\nИТОГ:", "всё прошло" if not fails else f"провалов {len(fails)}")
sys.exit(1 if fails else 0)
