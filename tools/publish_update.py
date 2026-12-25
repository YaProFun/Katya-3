#!/usr/bin/env python3
"""Собрать папку для раздачи Катя 3: файлы выпуска, модели и карта YaPro-Katya3-latest.json.

    # Linux-пакет (.deb) и, сразу же, модели (≈0,7 ГБ; их можно докачать и позже)
    python3 publish_update.py katya3-assistant_X.Y.Z_all.deb папка --models

    # всё для выпуска одной командой: установщики Windows, пакет Ubuntu и приложение для телефона
    python3 publish_update.py YaPro-Katya3-Setup-X.Y.Z-full.exe YaPro-Katya3-Setup-X.Y.Z-lite.exe \
        YaPro-Katya3-X.Y.Z.apk katya3-assistant_X.Y.Z_all.deb папка --notes "Что нового"

    # файлы уже лежат в папке — папку можно не указывать
    python3 publish_update.py katya3-assistant_X.Y.Z_all.deb

    # только модели, без новых файлов
    python3 publish_update.py папка --models

Что можно положить:
    katya3-assistant_X.Y.Z_all.deb            один пакет Ubuntu (22.04/24.04) — верхний уровень карты;
    YaPro-Katya3-Setup-X.Y.Z-full.exe         полный офлайн-установщик Windows — раздел "windows";
    YaPro-Katya3-Setup-X.Y.Z-lite.exe         компактный онлайн-установщик Windows — раздел "lite";
    YaPro-Katya3-X.Y.Z.apk                    один APK для телефона, «руки» уже внутри — раздел "android".
Старые сборки с приставками (-hands, -store, -online) не принимаются; копий без версии и
«запасных адресов» карта больше не хранит. Версия .deb берётся из пакета (dpkg-deb, иначе из имени
файла), .exe и .apk — из имени файла. Оба установщика Windows должны быть одной версии.

Что получается в папке:
    YaPro-Katya3-latest.json             карта обновления: версия, имя файла, sha256, размер, что нового,
                                         список моделей. Формат — тот, что читает core/updater.py:
                                         {"version","deb","sha256","size","notes",
                                          "windows":{"version","exe","sha256","size"},
                                          "lite":{...}, "android":{"version","apk","sha256","size"}}
    пакеты, установщики, .apk             старые версии не удаляются — можно откатиться
    models/                              распознавание имён (Vosk), GigaAM, голоса Vosk TTS и Piper

Нужен только Python 3 (стандартная библиотека) и интернет, если докачиваются модели: они скачиваются с
исходных сайтов (alphacephei.com, huggingface.co; другие адреса — KATYA3_SRC_ALPHACEPHEI, KATYA3_SRC_HF)
один раз и дальше раздаются вашим пользователям из этой папки. Модель, которую скачать не удалось,
клиенты берут с исходного сайта.

Секретов здесь нет: в папке только публичные файлы. Не кладите в неё .env и ничего служебного.
"""
import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ALPHA = os.environ.get("KATYA3_SRC_ALPHACEPHEI", "https://alphacephei.com/vosk/models").rstrip("/")
HF = os.environ.get("KATYA3_SRC_HF", "https://huggingface.co").rstrip("/")

VOSK_SMALL = "vosk-model-small-ru-0.22"
VOSK_SMALL_SHA = "961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4"
VOSK_TTS_DEFAULT = "vosk-model-tts-ru-0.9-multi"
GIGAAM_REPO = "istupakov/gigaam-v3-onnx"
GIGAAM_NAME = "gigaam-v3-e2e-rnnt"
GIGAAM_PATTERNS = ["config.json", "v3_e2e_rnnt_encoder?int8.onnx", "v3_e2e_rnnt_decoder?int8.onnx",
                   "v3_e2e_rnnt_joint?int8.onnx", "v3_e2e_rnnt_vocab.txt"]
PIPER = ["ru_RU-denis-medium", "ru_RU-dmitri-medium", "ru_RU-ruslan-medium", "ru_RU-irina-medium"]


def say(msg):
    print(msg, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


SPEAKER_NAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
SPEAKER_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/" + SPEAKER_NAME
SPEAKER_SHA = "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"


def fetch(url, dst, expect_sha=None):
    """Скачать url → dst (через .part). Уже есть и сумма та — не качаем заново."""
    dst = Path(dst)
    if dst.exists() and (not expect_sha or sha256(dst) == expect_sha):
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    say(f"  ↓ {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "katya3-publish"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if expect_sha and sha256(tmp) != expect_sha:
        tmp.unlink()
        raise RuntimeError(f"{url}: контрольная сумма не совпала")
    tmp.replace(dst)
    return dst


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "katya3-publish"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def entry(target, path, **extra):
    return dict({"url": path.relative_to(target).as_posix(), "sha256": sha256(path), "size": path.stat().st_size}, **extra)


def models_vosk_small(target, md):
    z = fetch(f"{ALPHA}/{VOSK_SMALL}.zip", md / f"{VOSK_SMALL}.zip", VOSK_SMALL_SHA)
    return entry(target, z, name=VOSK_SMALL)


def models_vosk_tts(target, md):
    name = VOSK_TTS_DEFAULT
    try:
        ru = [m for m in get_json(f"{ALPHA}/model-list.json")
              if "tts-ru" in m.get("name", "") and str(m.get("obsolete", "false")) != "true"]
        if ru:
            name = sorted(ru, key=lambda m: [int(n) for n in re.findall(r"\d+", m["name"])])[-1]["name"]
    except Exception as e:  # noqa: BLE001
        say(f"  (список моделей alphacephei недоступен: {e} — беру {name})")
    z = fetch(f"{ALPHA}/{name}.zip", md / f"{name}.zip")
    with zipfile.ZipFile(z) as zz:
        if zz.testzip():
            z.unlink()
            raise RuntimeError(f"{name}.zip повреждён — запустите ещё раз")
    return entry(target, z, name=name)


def models_gigaam(target, md):
    info = get_json(f"{HF}/api/models/{GIGAAM_REPO}")
    names = [s["rfilename"] for s in info.get("siblings", [])]
    want = []
    for pat in GIGAAM_PATTERNS:
        hit = [n for n in names if fnmatch.fnmatch(n, pat)]
        if not hit and pat != "config.json":
            raise RuntimeError(f"в {GIGAAM_REPO} нет файла {pat}")
        want += hit
        base = pat.removesuffix(".onnx")                      # большие модели — с внешними данными .onnx.data
        want += [n for n in names if pat.endswith(".onnx") and fnmatch.fnmatch(n, base + ".onnx?data")]
    tmp = md / f".{GIGAAM_NAME}"
    for n in want:
        fetch(f"{HF}/{GIGAAM_REPO}/resolve/main/{n}", tmp / Path(n).name)
    z = md / f"{GIGAAM_NAME}-int8.zip"
    part = z.with_name(z.name + ".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as zz:
        for n in want:
            zz.write(tmp / Path(n).name, Path(n).name)
    part.replace(z)
    shutil.rmtree(tmp, ignore_errors=True)
    return entry(target, z, name=GIGAAM_NAME)


def models_piper(target, md):
    d = md / "piper"
    files = {}
    for vid in PIPER:
        _, name, quality = vid.split("-", 2)
        for ext in (".onnx.json", ".onnx"):
            p = fetch(f"{HF}/rhasspy/piper-voices/resolve/main/ru/ru_RU/{name}/{quality}/{vid}{ext}", d / f"{vid}{ext}")
            files[p.name] = sha256(p)
    return {"url": d.relative_to(target).as_posix() + "/", "files": files}


def models_speaker(target, md):
    """Голос владельца для суфлёра на очной встрече (core/speaker.py): CAM++ 3D-Speaker, ~28 МБ.
    Имя, адрес и сумма — те же, что MODEL_NAME, MODEL_URL, MODEL_SHA256 в core/speaker.py."""
    p = fetch(SPEAKER_URL, md / "speaker" / SPEAKER_NAME, SPEAKER_SHA)
    return entry(target, p, name=SPEAKER_NAME)


def fill_models(target, data):
    md = target / "models"
    models = dict(data.get("models") or {})
    for key, fn, what in [("vosk_small", models_vosk_small, "распознавание имён Vosk (45 МБ)"),
                          ("gigaam", models_gigaam, "распознавание речи GigaAM (≈250 МБ)"),
                          ("vosk_tts", models_vosk_tts, "голоса Vosk TTS"),
                          ("piper", models_piper, "голоса Piper (4 × 60 МБ)"),
                          ("speaker", models_speaker, "голос владельца для суфлёра (28 МБ)")]:
        say(f"• {what}")
        try:
            models[key] = fn(target, md)
            say("  готово")
        except Exception as e:  # noqa: BLE001
            say(f"  не получилось: {e}. Клиенты будут брать эту модель с исходного сайта.")
    data["models"] = models
    if "vosk_tts" in models:                  # старые клиенты читают зеркало Vosk TTS только строкой из mirrors
        data.setdefault("mirrors", {})["vosk_tts"] = models["vosk_tts"]["url"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", metavar="файл … [папка]", help="файлы выпуска и, необязательно, папка для раздачи")
    ap.add_argument("--notes", default=None, help="что нового (Markdown)")
    ap.add_argument("--models", action="store_true", help="скачать все модели в папку (models/)")
    ap.add_argument("--model", help=argparse.SUPPRESS)                   # скрытый: выложить готовый архив Vosk TTS вместо скачивания
    a = ap.parse_args()
    given = [(Path(p), p.lower()) for p in a.paths]
    exes = [p for p, s in given if s.endswith(".exe")]
    apks = [p for p, s in given if s.endswith(".apk")]
    debs = [p for p, s in given if s.endswith(".deb")]
    rest = [p for p, s in given if not s.endswith((".exe", ".apk", ".deb"))]
    win = {}
    for exe in exes:
        kind = next((k for k in ("full", "lite") if exe.name.lower().endswith(f"-{k}.exe")), None)
        if kind is None:
            sys.exit(f"не понял вид установщика {exe.name}: нужен YaPro-Katya3-Setup-X.Y.Z-full.exe (офлайн) "
                     f"или YaPro-Katya3-Setup-X.Y.Z-lite.exe (онлайн)")
        if kind in win:
            sys.exit(f"установщиков вида -{kind}.exe больше одного — нужен ровно один каждого вида")
        win[kind] = exe
    for apk in apks:
        if apk.stem.lower().endswith(("-hands", "-store", "-online")):
            sys.exit(f"{apk.name}: выпускается один YaPro-Katya3-X.Y.Z.apk — «руки» уже внутри, отдельные сборки не нужны")
    if len(debs) > 1 or len(apks) > 1 or len(rest) > 1 or not (debs or exes or apks or rest):
        sys.exit("укажите файлы выпуска и, при желании, папку, например:\n"
                 "  python3 publish_update.py katya3-assistant_X.Y.Z_all.deb YaPro-Katya3-X.Y.Z.apk папка --models")
    if not (debs or exes or apks) and not (a.models or a.model):
        sys.exit("нечего публиковать: передайте хотя бы один файл выпуска (.deb, .exe или .apk) либо --models — "
                 "тогда в папку скачаются только модели")
    target = rest[0] if rest else (debs or exes or apks)[0].resolve().parent   # папку не указали — та, где лежит пакет
    say(f"Папка для раздачи: {target.resolve()}")
    target.mkdir(parents=True, exist_ok=True)
    if (target / ".env").exists():
        say("ВНИМАНИЕ: в папке лежит .env — уберите его, эта папка публичная!")
    MAP = "YaPro-Katya3-latest.json"
    data = {}
    for name in (MAP, "latest.json"):                 # прежнюю карту читаем лишь ради списка моделей
        if (target / name).is_file():
            try:
                data = json.loads((target / name).read_text(encoding="utf-8"))
            except ValueError:
                data = {}
            break
    data.pop("github", None)                          # запасной адрес прежней схемы больше не пишем
    data["name"] = "YaPro Katya_3"
    data["source"] = "github"
    if debs:
        deb = debs[0]
        if not deb.is_file():
            sys.exit(f"нет файла {deb}")
        try:
            ver = subprocess.run(["dpkg-deb", "-f", str(deb), "Version"], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            m = re.search(r"_(\d+(?:\.\d+)+)_", deb.name)
            ver = m.group(1) if m else ""
        if not ver:
            sys.exit("не понял версию пакета")
        if deb.resolve() != (target / deb.name).resolve():
            shutil.copy2(deb, target / deb.name)
        data.update(version=ver, date=dt.date.today().isoformat(), deb=deb.name, sha256=sha256(deb),
                    size=deb.stat().st_size, notes=a.notes or "")
        say(f"Linux: {deb.name} ({deb.stat().st_size / 1e6:.1f} МБ), версия {ver}")
    elif a.notes is not None and not apks:            # заметки к телефону не трогают «что нового» на компьютере
        data["notes"] = a.notes
    if a.model:
        mp = Path(a.model)
        (target / "models").mkdir(exist_ok=True)
        shutil.copy2(mp, target / "models" / mp.name)
        e = entry(target, target / "models" / mp.name, name=mp.name.removesuffix(".zip"))
        data.setdefault("models", {})["vosk_tts"] = e
        data.setdefault("mirrors", {})["vosk_tts"] = e["url"]
    if a.models:
        fill_models(target, data)
    data.setdefault("mirrors", {})
    if win:                                            # установщики Windows: каждый в своём разделе, Linux-клиенты их не видят
        vers = {}
        for kind, exe in win.items():
            if not exe.is_file():
                sys.exit(f"нет файла {exe}")
            m = re.search(r"-(\d+(?:\.\d+)+)-(?:full|lite)\.exe$", exe.name, re.IGNORECASE)
            if not m:
                sys.exit(f"не понял версию из имени {exe.name} (ожидается YaPro-Katya3-Setup-X.Y.Z-full.exe или …-lite.exe)")
            vers[kind] = m.group(1)
        if len(set(vers.values())) > 1:
            sys.exit("полный и компактный установщики Windows разной версии — опубликуйте оба из одного выпуска")
        for kind, exe in win.items():
            if exe.resolve() != (target / exe.name).resolve():
                shutil.copy2(exe, target / exe.name)
            data["lite" if kind == "lite" else "windows"] = {
                "version": vers[kind], "exe": exe.name, "sha256": sha256(exe), "size": exe.stat().st_size}
            say(f"Windows, {'компактный онлайн' if kind == 'lite' else 'полный офлайн'}: {exe.name} ({exe.stat().st_size / 1e6:.0f} МБ)")
    if apks:                                           # Android: свой раздел — телефон проверяет его сам
        apk = apks[0]
        if not apk.is_file():
            sys.exit(f"нет файла {apk}")
        m = re.search(r"(\d+(?:\.\d+)+)", apk.name)
        if not m:
            sys.exit("не понял версию из имени (ожидается YaPro-Katya3-X.Y.Z.apk)")
        if apk.resolve() != (target / apk.name).resolve():
            shutil.copy2(apk, target / apk.name)
        data["android"] = {"version": m.group(1), "apk": apk.name, "sha256": sha256(apk), "size": apk.stat().st_size}
        say(f"Android: {apk.name} ({apk.stat().st_size / 1e6:.1f} МБ) — один файл, «руки» уже внутри")
    tmp = target / (MAP + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(target / MAP)
    say(f"Карта обновления готова → {target / MAP}" + (f" (версия {data['version']})" if data.get("version") else ""))
    if data.get("models"):
        say("Модели в папке: " + ", ".join(sorted(data["models"])))
    say("GitHub Actions (release.yml) кладёт такую же карту в выпуск: ссылки в ней ведут на файлы выпуска,")
    say("а клиенты проверяют /releases/latest/download/YaPro-Katya3-latest.json.")


if __name__ == "__main__":
    main()
