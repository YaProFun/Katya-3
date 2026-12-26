"""№1298 (03.12): «когда вы почините vosk tts… работает 1–2 диалога и сам отваливается и переходит на пипер… переустановка
Windows не помогла». Vosk на этом компьютере синтезировал фразу из 55 знаков 5,3 с — и через три такие фразы Катя сама
ставила Piper; человек выбирал Vosk снова — и всё повторялось. Сначала это лечили флагом vosk_keep (выбрал руками — не
трогаем), а 26.12 владелец: «то одним голосом, то другим» — теперь _vosk_slow НИКОГДА не меняет голос сам: только запись
в журнал. Голос меняет человек (студия → «Голос»)."""
import os
import sys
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
    def __init__(self, tts):
        self.d = {"tts": dict(tts), "persona": "katya"}

    def get(self, *k):
        v = self.d
        for x in k:
            v = (v or {}).get(x)
        return v

    def update(self, p):
        self.d["tts"].update(p["tts"])


notes = []


def vme(tts, load=139):
    return types.SimpleNamespace(s=FakeS(tts), vosk_tts=types.SimpleNamespace(load_s=load), note=notes.append,
                                 apply_engines=lambda: None, ensure_voice=lambda p: None)


# Vosk по умолчанию, медленный — голос остаётся прежним, подсказок и записей в виджет нет
m = vme({"engine": "vosk"})
for _ in range(3):
    ER.RemoteMixin._vosk_slow(m, 55, 5.3)
ok(m.s.d["tts"]["engine"] == "vosk" and not notes,
   f"три медленные фразы — голос по-прежнему Vosk, в виджет ничего не пишем: {m.s.d['tts']} {notes}")

# десять медленных — тоже остаётся, никаких auto_piper и vosk_keep не появляется
notes.clear()
m = vme({"engine": "vosk", "vosk_keep": True})
for _ in range(10):
    ER.RemoteMixin._vosk_slow(m, 55, 5.3)
ok(m.s.d["tts"]["engine"] == "vosk" and not notes, "Vosk выбран руками — десять медленных фраз, голос тот же, без подсказок")
ok(m.s.d["tts"] == {"engine": "vosk", "vosk_keep": True}, f"автоматика не трогает настройки: {m.s.d['tts']}")

# голос, выбранный Piper, медленная фраза не возвращает на Vosk
m3 = vme({"engine": "piper"})
ER.RemoteMixin._vosk_slow(m3, 120, 17.7)
ok(m3.s.d["tts"]["engine"] == "piper", "выбран Piper — медленный Vosk его не трогает")

# студия: смена голоса руками ставит или снимает vosk_keep
src = (ROOT / "core/commands_brain.py").read_text(encoding="utf-8")
ok('"vosk_keep": after["tts"].get("engine") == "vosk"' in src, "студия: выбрали Vosk — запомнили выбор; выбрали другой — сняли")

if fails:
    sys.exit(1)
