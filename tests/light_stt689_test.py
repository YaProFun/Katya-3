"""№689 (13.11, Андрей, Windows 10, 0.93.0): «у меня стоит локальное распознавание, но периодически оно сбрасывается на YaPro Katya_3
и обратно не возвращается». Лёгкий режим (сам включается, когда компьютеру не хватает памяти) отдавал распознавание серверу
YaPro Katya_3, а выключаясь — возвращал только голос. Теперь: что отдал лёгкий режим — он и возвращает; выбранное человеком
(свой сервер распознавания, облако по своему выбору) — не трогает."""
import os, sys, tempfile, types
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
os.environ["KATYA3_CONFIG_DIR"], os.environ["KATYA3_STATE_DIR"] = tempfile.mkdtemp(), tempfile.mkdtemp()
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


from settings import Settings  # noqa: E402
import engine_brain as EB  # noqa: E402


def eng(cloud_ok=False, acc=""):   # 28.12: _cloud_stt_ok всегда False — как в ядре
    s = Settings(); s.update({"tts": {"engine": "vosk"}, "stt": {"engine": "gigaam"}})
    me = types.SimpleNamespace(s=s, device={"sig": "x"}, stt=None, apply_engines=lambda: None, ensure_voice=lambda p: None,
                               emit=lambda *a, **k: None, device_status=lambda: {}, _cloud_stt_ok=lambda: cloud_ok)
    me.account = types.SimpleNamespace(service_url=lambda k: acc, token=lambda: "t")
    me.cloud = types.SimpleNamespace(set_stt=lambda on: None)   # 28.12: облако Кати — заглушка
    me._apply_light_stt = lambda how: EB.BrainMixin._apply_light_stt(me, how)
    return me, s


# 28.12: облако Кати вырезано — лёгкий режим больше не отдаёт распознавание серверу, а ставит свой лёгкий Vosk
me, s = eng()
EB.BrainMixin.set_light(me, True)
ok(s.get("stt", "engine") == "vosk" and s.get("device", "light_stt") == "vosk", "лёгкий режим: распознавание — своим лёгким Vosk")
ok(s.get("tts", "engine") == "piper", "голос — лёгкий Piper")
done = EB.BrainMixin.set_light(me, False)
ok(s.get("stt", "engine") == "gigaam" and not (s.get("stt", "remote") or {}).get("cloud"), f"выключился — распознавание снова точный GigaAM: {done}")
ok(s.get("tts", "engine") == "vosk", "и голос — снова Vosk, как было")

# даже если «по старой привычке» указан аккаунт — по-прежнему свой Vosk: вход в аккаунт сайта вырезан
me, s = eng(cloud_ok=False, acc="https://katya3.local/stt")
EB.BrainMixin.set_light(me, True)
ok(s.get("stt", "engine") == "vosk" and s.get("device", "light_stt") == "vosk", "через аккаунт больше не отдаём — свой лёгкий Vosk")
EB.BrainMixin.set_light(me, False)
ok(s.get("stt", "engine") == "gigaam", "и тоже возвращается")

me, s = eng()
s.update({"stt": {"engine": "remote", "remote": {"base_url": "https://katya3.local/x", "cloud": True}}})   # человек сам выбрал облако
EB.BrainMixin.set_light(me, True)
EB.BrainMixin.set_light(me, False)
ok(s.get("stt", "engine") == "remote", "облако, выбранное человеком (не лёгким режимом), — не трогаем")
print("ИТОГ:", "всё прошло" if not fails else f"{len(fails)} ошибок")
sys.exit(1 if fails else 0)
