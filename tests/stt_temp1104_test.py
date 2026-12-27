"""№513 (пакет 04.11): GigaAM ещё грузится — речь серверу не отдаём, выбор человека на месте.

28.12: облако Кати вырезано. Временного «отдам речь серверу» больше нет: _stt_temp_server всегда False,
настройки не меняются, авто-возврата нет. Тест проверяет, что при сбое своей модели выбор человека
сохраняется и в настройках ничего не переписывается."""
import os, sys, tempfile, types
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
tmp = Path(tempfile.mkdtemp())
os.environ.update(KATYA3_CONFIG_DIR=str(tmp / "cfg"), KATYA3_STATE_DIR=str(tmp / "st"), KATYA3_WORKSPACE=str(tmp / "ws"))
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


import settings, stt  # noqa: E402,E401
from engine_brain import BrainMixin  # noqa: E402

ok(settings.DEFAULTS["stt"].get("auto_from") == "", "в настройках есть stt.auto_from (выбор человека на время замены)")

class FakeGiga(stt.GigaAMSTT):
    """GigaAM без файлов: load() — успех или ошибка по флагу; скачан ли — по флагу have."""
    good, have, loads = False, True, 0

    def cached(self):
        return FakeGiga.have

    def load(self, on_progress=None):
        FakeGiga.loads += 1
        if FakeGiga.good:
            self.model = object()
            self.error = ""
            return True
        self.error = "No module named 'onnx_asr'"
        return False


class Eng(BrainMixin):
    def __init__(self):
        self.s = settings.Settings(tmp / "cfg" / f"s{id(self)}.json")
        self.s.update({"cloud": {"key": "", "stt_ok": False}, "stt": {"engine": "gigaam"}})
        self.status = {"stt_ready": False}
        self.pushes, self.applied = [], 0
        self.gigaam = FakeGiga("gigaam-v3-e2e-rnnt")
        self.stt = self.gigaam
        self.vosk_stt = object()

    def apply_engines(self):
        self.applied += 1
        self.stt = self.gigaam

    def push(self, title, text, **k):
        self.pushes.append(title)

    def emit(self, *a, **k):
        pass


# 1) GigaAM ещё грузится (ошибки нет) — сервер не трогаем
e = Eng()
e.gigaam.loading = True
ok(not e._own_stt_failed() and not e._stt_temp_server(), "GigaAM ещё грузится — речь серверу не отдаём")
e.gigaam.loading = False
ok(not e._stt_temp_server() and e.s.get("stt", "engine") == "gigaam", "ошибки нет — тоже не отдаём")
ok(e.s.get("stt", "engine") == "gigaam" and not e.s.get("stt", "auto_from"), "выбор человека — GigaAM — на месте")

# 2) GigaAM правда не загрузился — ошибку видно, но никуда не переключаем (облака нет)
FakeGiga.good = False
e.gigaam.load()
ok(e._own_stt_failed(), "ошибка загрузки — «не загрузился»")
n = len(e.pushes)
ok(e._stt_temp_server() is False, "своя модель не загрузилась — серверной замены нет (облако вырезано)")
st = e.s.get("stt")
ok(st["engine"] == "gigaam" and not st.get("auto_from") and len(e.pushes) == n,
   f"настройки не тронуты, выбор gigaam на месте: {st.get('engine')!r}, auto_from={st.get('auto_from')!r}")

# 3) возврат и повтор своей модели — не нужны: всё уже своё
ok(e._stt_retry_own(every=0) is False and e._stt_retry_load(e.gigaam, "gigaam") is None and e._stt_back_own("gigaam") is False,
   "возврата с сервера и фоновой догрузки нет — они больше не нужны")
ok(e._stt_choice_back() is False and e.s.get("stt", "engine") == "gigaam", "запуск: временной замены не было, выбор не трогаем")

# 4) нехватка памяти узнаётся, GigaAM её помнит
ok(stt.oom_error(MemoryError()) and stt.oom_error(RuntimeError("onnxruntime: Failed to allocate memory for requested buffer"))
   and not stt.oom_error(RuntimeError("No module named 'onnx_asr'")), "нехватка памяти узнаётся (MemoryError, onnxruntime)")
src_s = (ROOT / "core/stt.py").read_text(encoding="utf-8")
ok("self.oom = oom_error(e)" in src_s and "str(e) or type(e).__name__" in src_s, "GigaAM помнит, что упал по памяти; MemoryError без текста — тоже ошибка")

# 5) студия: временного переключения не показывает
js = (ROOT / "ui/studio/brain.js").read_text(encoding="utf-8")
ok('const sttTemp = () => ""' in js, "в «Слухе» временного сервера нет — строка пустая")

print("ИТОГ:", "OK" if not fails else f"{len(fails)} ошибок")
sys.exit(1 if fails else 0)
