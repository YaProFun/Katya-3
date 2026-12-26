"""26.12, п.2 выпуска 1.0.3: «Полная версия всё равно что-то тянет откуда-то».

Полная сборка Windows (рядом с программой лежит data/full.flag) — всё внутри установщика:
  1) голос Piper берётся из data/piper (копируется в папку голосов);
  2) голоса Vosk TTS — из вшитого архива data/vosk-model-tts-ru-*.zip;
  3) GigaAM — из вшитого архива data/gigaam-*.zip (плоская распаковка, int8);
  4) модель имён Vosk — из data/vosk-model-small-ru-*.zip (как и раньше);
  5) библиотека onnx-asr при full из PyPI не докачивается (pydeps не зван).
Ни одного обращения в сеть. Без full.flag — всё как раньше: идёт в сеть.
"""
import os
import sys
import tempfile
import threading
import types
import zipfile
from pathlib import Path

ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
tmp = Path(tempfile.mkdtemp(prefix="katya_full_"))
os.environ.update(KATYA3_STATE_DIR=str(tmp / "st"), KATYA3_CONFIG_DIR=str(tmp / "cfg"))
sys.path.insert(0, str(ROOT / "core"))

fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


import settings  # noqa: E402
import tts  # noqa: E402
import stt  # noqa: E402
import ears_models  # noqa: E402
import listen  # noqa: E402
import updater  # noqa: E402
import pydeps  # noqa: E402
import httpx  # noqa: E402

DATA, MODELS, VOICES = tmp / "data", tmp / "models", tmp / "voices"
DATA.mkdir(parents=True)
MODELS.mkdir(parents=True)
# каталоги — как в рабочем запуске (модули держат свои копии имён)
settings.DATA_DIR = DATA
settings.MODELS_DIR = MODELS
settings.VOICES_DIR = VOICES
tts.DATA_DIR, tts.VOICES_DIR = DATA, VOICES
stt.DATA_DIR, stt.MODELS_DIR = DATA, MODELS
ears_models.DATA_DIR, ears_models.MODELS_DIR = DATA, MODELS


def mkzip(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


G = "gigaam-v3-e2e-rnnt"
# --- «вшитое» в полную сборку (в жизни — настоящие архивы на сотни МБ, здесь — крошечные заглушки) ---
mkzip(DATA / f"{G}.zip", {
    "v3_e2e_rnnt_encoder.int8.onnx": b"enc", "v3_e2e_rnnt_decoder.int8.onnx": b"dec",
    "v3_e2e_rnnt_joint.int8.onnx": b"jnt", "v3_e2e_rnnt_vocab.txt": "а б в\n".encode("utf-8"),
    "config.json": b"{}",
})
mkzip(DATA / "vosk-model-tts-ru-0.9-multi.zip", {"vosk-model-tts-ru-0.9-multi/model.onnx": b"vosk-tts"})
mkzip(DATA / "vosk-model-small-ru-0.22.zip", {"vosk-model-small-ru-0.22/am/final.mdl": b"ru", "vosk-model-small-ru-0.22/conf/mfcc.conf": b"--"})
mkzip(DATA / "vosk-model-small-en-us-0.15.zip", {"vosk-model-small-en-us-0.15/am/final.mdl": b"en", "vosk-model-small-en-us-0.15/conf/mfcc.conf": b"--"})
(DATA / "piper").mkdir(parents=True)
for vid, body in (("ru_RU-denis-medium", b"onnx-denis"), ("ru_RU-irina-medium", b"onnx-irina")):
    (DATA / "piper" / f"{vid}.onnx").write_bytes(body)
    (DATA / "piper" / f"{vid}.onnx.json").write_text('{"voice": "%s"}' % vid, encoding="utf-8")
(DATA / "full.flag").write_text("full", encoding="utf-8")

ok(settings.is_full() is True, "признак полной сборки — data/full.flag")

# --- шпионы за сетью ---
NET = []


class NetSpy(RuntimeError):
    pass


def _spy(*a, **k):
    NET.append(a)
    raise NetSpy(f"сеть в полной сборке не нужна: {a[:1]}")


httpx.get = _spy
httpx.post = _spy
httpx.stream = _spy
updater.download = _spy
tts._download = _spy
pydeps.ensure = _spy

# ===================== 1. Голос Piper — из data/piper =====================
pt = tts.PiperTTS()
prog = []
res = pt.ensure("ru_RU-denis-medium", on_progress=prog.append)
m, c = pt.paths("ru_RU-denis-medium")
ok(res is True and pt.has("ru_RU-denis-medium"), "голос Piper берётся из data/piper (копируется в папку голосов)")
ok(m.read_bytes() == b"onnx-denis" and "denis" in c.read_text(encoding="utf-8"), "…файлы голоса дошли целиком")
ok(prog == [1.0], "…ход копирования показан (1.0)")
ok(not NET, "…сеть не понадобилась")
ok(pt.ensure("ru_RU-denis-medium") is True and len(prog) == 1, "повторный вызов — голос уже на месте, ничего не делает")
try:
    pt.ensure("ru_RU-zhanna-medium")
    miss = ""
except RuntimeError as e:
    miss = str(e)
ok("не входит в эту сборку" in miss, "голоса нет в сборке — понятная ошибка, без похода в сеть")
ok(not (VOICES / "ru_RU-zhanna-medium.onnx").exists(), "…и половинчатых файлов не осталось")

# ===================== 2. Голоса Vosk TTS — из вшитого архива =====================
vt = tts.VoskTTS(MODELS / "vosk-tts")
st_at = []
vt._load = lambda path, synth=None: setattr(vt, "path", path)      # без настоящего движка
ok(vt.installed() is None, "до запуска голосов Vosk TTS нет")
ok(vt.ensure(on_status=st_at.append) is True, "Vosk TTS ставится из data/vosk-model-tts-ru-*.zip")
inst = vt.installed()
ok(inst is not None and inst.name == "vosk-model-tts-ru-0.9-multi" and (inst / "model.onnx").exists(),
   "…распаковалось в MODELS_DIR/vosk-tts/vosk-model-tts-ru-0.9-multi/model.onnx")
ok(any("распаковываю" in s for s in st_at), "…человеку сказано «Готовлю голоса Vosk TTS (распаковываю)…»")
ok(not NET, "…сеть не понадобилась")
ok(vt.ensure() is True and not NET, "повторно — уже распаковано (сеть снова не нужна)")

# ===================== 3. Что покажет студия «Слух и голос» до распаковки GigaAM =====================
class FakeS:
    def __init__(self):
        self.d = {"stt": {}, "tts": {"engine": "vosk"}, "ui": {}}

    def get(self, sec, key=None, default=None):
        v = self.d.get(sec) or {}
        return v.get(key, default) if key else v


class E(ears_models.ModelsMixin):
    def __init__(self):
        self.s = FakeS()
        self.status = {"downloads": {}}
        self.personas = types.SimpleNamespace(all=lambda: [])
        self.piper = pt
        self.vosk_tts = vt
        self.gigaam = None
        self.english = None
        self.notes = []
        self._model_busy = set()

    def _ui_en(self):
        return False

    def note(self, t):
        self.notes.append(t)

    def emit(self, *a, **k):
        pass

    def _load(self, *a):
        pass

    def _loaded(self, *a):
        pass


e = E()
its = {it["key"]: it for it in e.models_status()["items"]}
ok(its["gigaam"]["installed"] is True, "витрина: GigaAM показан установленным (архив лежит в сборке)")
ok(its["vosk_tts"]["installed"] is True and isinstance(its["vosk_tts"]["mb"], int),
   "витрина: голоса Vosk TTS установлены (архив в сборке), размер посчитан")
ok(its["piper:ru_RU-irina-medium"]["installed"] is True, "витрина: голос Piper из data/piper — установлен")
ok(its["names"]["installed"] is True, "витрина: модель имён Vosk — установлена")
ok(not (MODELS / G).exists(), "(GigaAM ещё не распакован — витрина смотрела на архив)")

# ===================== 4. GigaAM — из вшитого архива, onnx-asr без PyPI =====================
LOADS = []


class _Model:
    def recognize(self, a, sample_rate=16000):
        return "проверка"


def _load_model(name, path=None, quantization=None, sess_options=None):
    LOADS.append({"name": name, "path": path, "q": quantization})
    return _Model()


fake_asr = types.ModuleType("onnx_asr")
fake_asr.load_model = _load_model
fake_ort = types.ModuleType("onnxruntime")


class _SO:
    def __init__(self):
        self.intra_op_num_threads = self.inter_op_num_threads = 0


fake_ort.SessionOptions = _SO
sys.modules["onnx_asr"] = fake_asr
sys.modules["onnxruntime"] = fake_ort

g = stt.GigaAMSTT(G)
ok(g._local_ok() is False, "GigaAM: до распаковки папки модели нет")
msgs = []
ok(g.load(on_status=msgs.append) is True, "полная сборка: GigaAM распакован из data/gigaam-v3-e2e-rnnt.zip")
ok((g.local_dir / "v3_e2e_rnnt_encoder.int8.onnx").exists() and (g.local_dir / "v3_e2e_rnnt_vocab.txt").exists(),
   "…файлы модели в MODELS_DIR/gigaam-v3-e2e-rnnt")
ok(LOADS and LOADS[-1]["path"] == str(g.local_dir) and LOADS[-1]["q"] == "int8",
   "…onnx-asr открыл готовую папку (int8), модель загружена")
ok(not NET, "…сеть и PyPI не понадобились (pydeps не зван)")
ok(not any("скачивается" in m for m in msgs), "…подписей «скачивается ~N МБ» нет")
ok(g.transcribe(b"\0" * 3200) == "проверка", "…распознавание работает")
ok((DATA / f"{G}.zip").exists(), "…вшитый архив остался на месте (пригодится после переустановки)")

joint = g.local_dir / "v3_e2e_rnnt_joint.int8.onnx"
joint.unlink()
ok(g._local_ok() is False, "_local_ok точен: без joint папка не считается готовой моделью")
g._unpack_zip(DATA / f"{G}.zip")
ok(g._local_ok() is True, "…повторная распаковка возвращает все части")
(g.local_dir / "v3_e2e_rnnt_vocab.txt").unlink()
ok(g._local_ok() is False, "_local_ok точен: без словаря — не готова")
g._unpack_zip(DATA / f"{G}.zip")
ok(g._local_ok() is True, "…и снова готова")

g2 = stt.GigaAMSTT(G)
before = len(LOADS)
ok(g2.load() is True and len(LOADS) == before + 1, "повторный запуск: модель уже распакована — только загрузилась")

# нет архива / битый / неполный — понятная ошибка, без сети
keep_d, keep_m = stt.DATA_DIR, stt.MODELS_DIR
try:
    empty = tmp / "data_empty"
    empty.mkdir()
    stt.DATA_DIR, stt.MODELS_DIR = empty, tmp / "models_missing"
    g3 = stt.GigaAMSTT(G)
    ok(g3.load() is False and "не входит в эту сборку" in g3.error, "архива в сборке нет — честная ошибка «не входит в эту сборку»")
    (tmp / "models_missing").mkdir()
    bad = tmp / "data_bad"
    bad.mkdir()
    (bad / f"{G}.zip").write_bytes("это не архив".encode("utf-8"))
    stt.DATA_DIR, stt.MODELS_DIR = bad, tmp / "models_bad"
    (tmp / "models_bad").mkdir()
    g4 = stt.GigaAMSTT(G)
    ok(g4.load() is False and bool(g4.error), "битый архив — ошибка, а не молчание")
    d5 = tmp / "data_short"
    mkzip(d5 / f"{G}.zip", {"v3_e2e_rnnt_encoder.int8.onnx": b"enc", "v3_e2e_rnnt_vocab.txt": b"w"})
    stt.DATA_DIR, stt.MODELS_DIR = d5, tmp / "models_short"
    (tmp / "models_short").mkdir()
    g5 = stt.GigaAMSTT(G)
    ok(g5.load() is False and "не входит в эту сборку" in g5.error, "неполный архив (без decoder/joint) — «не входит в эту сборку»")
finally:
    stt.DATA_DIR, stt.MODELS_DIR = keep_d, keep_m
ok(not NET, "ни одна из ошибок не привела к походу в сеть")

# ===================== 5. Модель имён Vosk и английская — из data/*.zip =====================
d = listen.ensure_vosk(DATA, MODELS)
ok((d / ".complete").exists(), "модель имён Vosk распакована из data/vosk-model-small-ru-0.22.zip")
from lang2 import EN_MODEL, EN_URLS  # noqa: E402

de = listen.ensure_model(EN_MODEL, EN_URLS, None, DATA, MODELS)
ok((de / ".complete").exists(), "английская модель Vosk распакована из data/vosk-model-small-en-us-0.15.zip")
ok(not NET, "…сеть не понадобилась")

# ===================== 6. models_get (кнопка «Скачать») при full =====================
real_thread = threading.Thread


class SyncThread:
    def __init__(self, target=None, name=None, daemon=None, **k):
        self._t = target

    def start(self):
        if self._t:
            self._t()


ears_models.threading.Thread = SyncThread
try:
    r = e.models_get("names")
    ok(r == {"started": True} and not any("Не скачалось" in n for n in e.notes), "models_get(«имена») при full — без сети и без ошибок")
    r = e.models_get("piper:ru_RU-irina-medium")
    ok(pt.has("ru_RU-irina-medium") and not any("Не скачалось" in n for n in e.notes), "models_get(голос Piper) при full — скопирован из data/piper")
finally:
    ears_models.threading.Thread = real_thread
ok(not NET, "…ни одного сетевого вызова за весь сценарий полной сборки")

# ===================== 6б. Отпечаток голоса CAM++ (суфлёр) — из data/speaker =====================
import speaker as SP  # noqa: E402

SP.DATA_DIR, SP.MODELS_DIR = DATA, MODELS
(DATA / "speaker").mkdir(parents=True, exist_ok=True)
(DATA / "speaker" / SP.MODEL_NAME).write_bytes(b"campplus-model")
sp = SP.Speaker()
ok(sp.ready() is False, "отпечаток голоса CAM++: до первого «Запомнить мой голос» модели нет")
pr = []
p_sp = sp.ensure(on_progress=pr.append)
ok(p_sp.is_file() and p_sp.read_bytes() == b"campplus-model" and pr == [1.0],
   "…в полной сборке берётся из data/speaker (скопирован, ход показан)")
ok(not NET, "…сеть не понадобилась")
(DATA / "speaker" / SP.MODEL_NAME).unlink()
p_sp.unlink()
try:
    sp.ensure()
    msg = ""
except RuntimeError as ex:
    msg = str(ex)
ok("не входит в эту сборку" in msg and not NET, "…нет модели в сборке — понятная ошибка «не входит в эту сборку», без сети")
(DATA / "speaker" / SP.MODEL_NAME).write_bytes(b"campplus-model")

# ===================== 7. Без full.flag — всё как раньше (идёт в сеть) =====================
(DATA / "full.flag").unlink()
ok(settings.is_full() is False, "без full.flag сборка обычная (компактная)")
pt2 = tts.PiperTTS()
voices_keep = tts.VOICES_DIR
tts.VOICES_DIR = tmp / "voices2"
got = ""
try:
    try:
        pt2.ensure("ru_RU-denis-medium")
    except NetSpy as ex:
        got = str(ex)
finally:
    tts.VOICES_DIR = voices_keep
    (DATA / "full.flag").write_text("full", encoding="utf-8")
ok(bool(got), "без full.flag голос Piper, как и раньше, скачивается из сети")

print()
if fails:
    print(f"❌ провалов: {len(fails)}")
    for f in fails:
        print("   -", f)
    sys.exit(1)
print("✅ всё хорошо: полная сборка ничего не скачивает")
