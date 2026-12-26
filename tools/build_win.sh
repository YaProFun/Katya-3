#!/bin/bash
# Сборка установщика Windows:
#   tools/build_win.sh            → dist/YaPro-Katya3-Setup-X.Y.Z-full.exe   полный (~1,3 ГБ): Python, библиотеки,
#                                   голоса и все модели внутри (data/full.flag) — при установке и работе ничего не качает
#   tools/build_win.sh --online   → dist/YaPro-Katya3-Setup-X.Y.Z-lite.exe   компактный (~29 МБ): Python и программа внутри,
#                                   библиотеки (~100 МБ) скачиваются с PyPI при установке по requirements-win.lock,
#                                   модели — при первом выборе голоса/слуха
# Нужно: makensis (apt install nsis), uv, zip или python3 (собрать архив GigaAM), ImageMagick не обязателен (иконка готова).
# Python для Windows — python-build-standalone (скачивается один раз в кэш), библиотеки — колёса win_amd64.
# Модели для полной сборки (26.12, выпуск 1.0.3) качаются один раз в кэш $CACHE/full и сверяются по sha256.
set -euo pipefail
ONLINE=0; [ "${1:-}" = "--online" ] && ONLINE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$ROOT/core/version.py")
CACHE=${KATYA_WIN_CACHE:-$HOME/wincache}
PYREL=${KATYA_WIN_PYREL:-20260929}
PYVER=${KATYA_WIN_PYVER:-3.12.14}
TAR="cpython-${PYVER}+${PYREL}-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
# Контрольная сумма архива Python — сверяется при скачивании и перед каждой сборкой (подменённый архив в кэше или по пути
# не попадёт в установщик). Сменили PYREL/PYVER — впишите сумму нового архива из SHA256SUMS выпуска python-build-standalone.
PYSHA=${KATYA_WIN_PYSHA:-f38e68f4d612ade6dd50c894fc80b14c0be0c3b5201145d6fff5f20b9323204d}
UV=$(command -v uv || echo /opt/katya3/bin/uv)
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$CACHE" "$ROOT/dist"

# fetch <url> <имя в кэше> <sha256> <что это> — скачать в $CACHE/full/<имя> и сверить сумму; уже есть верный — не качаем.
fetch() {
  local url="$1" name="$2" sha="$3" what="$4" dst="$CACHE/full/$2"
  mkdir -p "$(dirname "$dst")"
  if [ -f "$dst" ]; then
    if [ "$(sha256sum "$dst" | cut -c1-64)" = "$sha" ]; then return 0; fi
    echo "В кэше ($dst) файл не совпал с контрольной суммой — скачиваю заново" >&2
    rm -f "$dst"
  fi
  echo "Скачиваю: $what…"
  curl -fsSL --retry 3 --retry-delay 5 -o "$dst.part" "$url"
  if [ "$(sha256sum "$dst.part" | cut -c1-64)" != "$sha" ]; then
    rm -f "$dst.part"
    echo "Не совпал sha256: $what ($url) — файл на сайте изменился? Впишите новую сумму в tools/build_win.sh" >&2
    exit 1
  fi
  mv "$dst.part" "$dst"
}

if [ ! -f "$CACHE/$TAR" ]; then
  echo "Скачиваю Python для Windows…"
  curl -fL -o "$CACHE/$TAR.part" "https://github.com/astral-sh/python-build-standalone/releases/download/$PYREL/$TAR"
  echo "$PYSHA  $CACHE/$TAR.part" | sha256sum -c --quiet || { rm -f "$CACHE/$TAR.part"; echo "Архив Python не совпал с контрольной суммой" >&2; exit 1; }
  mv "$CACHE/$TAR.part" "$CACHE/$TAR"
fi
echo "$PYSHA  $CACHE/$TAR" | sha256sum -c --quiet || { echo "Архив Python в кэше ($CACHE/$TAR) не совпал с контрольной суммой — удалите его" >&2; exit 1; }

if [ "$ONLINE" = 0 ]; then
  # ── Полная сборка: всё, что нужно для работы, кладём в data/ (при установке рядом появится data/full.flag) ──
  # 1) модель имён Vosk (45 МБ) — архив исходников её не везёт
  fetch "https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip" "vosk-model-small-ru-0.22.zip" \
        "961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4" "понимание имени (Vosk, 45 МБ)"
  # 2) понимание английской речи (41 МБ)
  fetch "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip" "vosk-model-small-en-us-0.15.zip" \
        "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498" "понимание английской речи (Vosk, 41 МБ)"
  # 3) голоса Vosk TTS (747 МБ) — естественная речь без piper
  fetch "https://alphacephei.com/vosk/models/vosk-model-tts-ru-0.9-multi.zip" "vosk-model-tts-ru-0.9-multi.zip" \
        "0aa332451ce46bfdbd620e74765fc16a4087988067c299969121ed0f8ed5bdf2" "голоса Vosk TTS (747 МБ)"
  # 4) голоса Piper (4 × ~63 МБ): onnx и конфиг рядом
  for v in denis dmitri irina ruslan; do
    case $v in
      denis)  S_ONNX=879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841; S_JSON=5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb;;
      dmitri) S_ONNX=9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a; S_JSON=c3741c9c1558fc38e902fd80d39155c32a7d019d7d17e3a43eac66b7bd3fbe09;;
      irina)  S_ONNX=4b728cb782e535c3042df35a7f29c08a720e72ceb3ad681d5bc786db4011fadd; S_JSON=f525573fbc96f2f8c07cb4a1299496bd1aee3b807c81a27f408a6a282310491f;;
      ruslan) S_ONNX=0e1ca670683224328d07a6b28d45295dd00de18f50d4b94b62882b8e39681ffa; S_JSON=430d08ebafe33b6d187a7d7918517b9ab410534230d426db94452b32ebb13de1;;
    esac
    F="https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/$v/medium/ru_RU-$v-medium"
    fetch "$F.onnx?download=true" "piper/ru_RU-$v-medium.onnx" "$S_ONNX" "голос Piper $v (~63 МБ)"
    fetch "$F.onnx.json?download=true" "piper/ru_RU-$v-medium.onnx.json" "$S_JSON" "настройки голоса Piper $v"
  done
  # 5) отпечаток голоса CAM++ (28 МБ) — «Запомнить мой голос» в суфлёре
  fetch "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx" \
        "speaker/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx" \
        "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b" "отпечаток голоса CAM++ (28 МБ)"
  # 6) точное распознавание речи GigaAM v3 (int8, onnx-asr): на Hugging Face лежит по файлам — собираем в один архив
  GIGAAM="$ROOT/data/gigaam-v3-e2e-rnnt.zip"
  if [ ! -f "$GIGAAM" ]; then
    HF="https://huggingface.co/istupakov/gigaam-v3-onnx/resolve/main"
    GIGAAM_SHA=(
      "v3_e2e_rnnt_encoder.int8.onnx 4e0e076a6076cd110277e529b8ac8f32cd5297f7fbebad5341ae8ddb7d00817b"
      "v3_e2e_rnnt_decoder.int8.onnx 89014e134865615b91e037157e46e389b1271e6072460efc010ea08e61e23146"
      "v3_e2e_rnnt_joint.int8.onnx ade116563dbf66e503b0994efab6b5861412743e52bf31c39fc3fffa3783d5d1"
      "v3_e2e_rnnt_vocab.txt 39abae20e692998290c574e606f11a9edef2902a1995463fcff63d1490cf22b7"
      "config.json a1f7fafb2f1c5ebc540390e9236370bbb2cdf38eb3b680c6981f10fd35bd2899"
      "v3_e2e_rnnt.yaml d23270a1f327e365ebc4554b7ceee69ac12898e21092c18085151516aa58f91b"
      "LICENSE.txt f00de6715714c7a63d08639cdbfaa40224eefc407302614bd19f1a8b98c875aa"
    )
    for item in "${GIGAAM_SHA[@]}"; do
      set -- $item
      fetch "$HF/$1?download=true" "gigaam/$1" "$2" "GigaAM v3 — $1"
    done
    echo "Собираю архив GigaAM…"
    GZIP_FULL="$CACHE/full/gigaam-v3-e2e-rnnt.zip"
    rm -f "$GZIP_FULL"
    if command -v zip >/dev/null 2>&1; then                       # -j: файлы плоско, без папок
      for item in "${GIGAAM_SHA[@]}"; do set -- $item; zip -q -j "$GZIP_FULL" "$CACHE/full/gigaam/$1"; done
    else                                                          # на Windows-машинах без zip — через python
      python3 - "$GZIP_FULL" "${GIGAAM_SHA[@]}" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    for item in sys.argv[2:]:
        name = item.split()[0]
        z.write(sys.argv[1].rsplit("/", 1)[0] + "/gigaam/" + name, name)
PY
    fi
    cp "$GZIP_FULL" "$GIGAAM"
  fi
  # всё скачанное — в data/ рядом с программой (оттуда же берётся и установщик)
  for f in vosk-model-small-ru-0.22.zip vosk-model-small-en-us-0.15.zip vosk-model-tts-ru-0.9-multi.zip; do
    cp "$CACHE/full/$f" "$ROOT/data/$f"
  done
  mkdir -p "$ROOT/data/piper" "$ROOT/data/speaker"
  cp "$CACHE/full/piper/"* "$ROOT/data/piper/"
  cp "$CACHE/full/speaker/"* "$ROOT/data/speaker/"
fi

tar -xzf "$CACHE/$TAR" -C "$STAGE"                         # → $STAGE/python
# msvcp140*.dll для onnxruntime — рядом с python.exe: на Windows 10 без Visual C++ Redistributable их нет
cp "$ROOT/packaging/windows/vcruntime/"*.dll "$STAGE/python/"
if [ "$ONLINE" = 0 ]; then
  echo "Библиотеки (колёса win_amd64)…"
  "$UV" pip install -q --target "$STAGE/python/Lib/site-packages" --python-platform x86_64-pc-windows-msvc \
        --python-version "${PYVER%.*}" -r "$ROOT/requirements-win.lock"
fi

mkdir -p "$STAGE/app"
cp -r "$ROOT/core" "$ROOT/ui" "$ROOT/data" "$ROOT/icons" "$STAGE/app/"
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$STAGE/python/Lib/test" "$STAGE/python/Lib/idlelib" "$STAGE/python/Lib/tkinter" "$STAGE/python/tcl" 2>/dev/null || true
cp "$ROOT/packaging/windows/katya3.ico" "$ROOT/packaging/windows/welcome.bmp" "$ROOT/packaging/windows/header.bmp" "$STAGE/"
cp "$ROOT/requirements-win.lock" "$STAGE/app/"

if [ "$ONLINE" = 0 ]; then
  # №1.0.3 (26.12): модели уже лежат в data/ (их принесло cp -r выше) — ставим признак полной сборки:
  # программа при установке и работе ничего не качает (core/settings.py is_full(), core/stt.py, core/tts.py, core/speaker.py)
  printf 'full' > "$STAGE/app/data/full.flag"
fi

# №1226 / №1237: отпечаток Python с библиотеками (и колёс компактного установщика) — обновление, у которого он тот же,
# папку python не переписывает и pip не зовёт (katya3.nsi PythonSame); полный кладёт его сразу, компактный — после pip
PYSTAMP=$( { echo "$PYVER $PYREL $PYSHA"; cat "$ROOT/requirements-win.lock"; sha256sum "$ROOT/packaging/windows/vcruntime/"*.dll | cut -c1-64; cat "$ROOT/packaging/windows/wheels/"*.whl 2>/dev/null | sha256sum | cut -c1-64; } | sha256sum | cut -c1-24)
if [ "$ONLINE" = 1 ]; then
  rm -f "$STAGE/app/data/"*.zip "$STAGE/app/data/full.flag"        # модель имён и остальные программа скачает сама при первом выборе
  rm -rf "$STAGE/app/data/piper" "$STAGE/app/data/speaker"
  # на PyPI у двух крошечных библиотек нет готовых колёс (только исходники) — везём колёса с собой,
  # чтобы установка ничего не собирала (packaging/windows/wheels, сделаны `uv build --wheel`)
  cp -r "$ROOT/packaging/windows/wheels" "$STAGE/app/wheels"
  OUT="$ROOT/dist/YaPro-Katya3-Setup-$VERSION-lite.exe"
  makensis -V2 -DVERSION="$VERSION" -DSTAGE="$STAGE" -DOUT="$OUT" -DONLINE=1 -DPYSTAMP="$PYSTAMP" "$ROOT/packaging/windows/katya3.nsi"
else
  printf '%s' "$PYSTAMP" > "$STAGE/python/katya-python.stamp"
  OUT="$ROOT/dist/YaPro-Katya3-Setup-$VERSION-full.exe"
  makensis -V2 -DVERSION="$VERSION" -DSTAGE="$STAGE" -DOUT="$OUT" -DPYSTAMP="$PYSTAMP" "$ROOT/packaging/windows/katya3.nsi"
fi
ls -la "$OUT"
