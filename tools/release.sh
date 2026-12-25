#!/bin/bash
# Локальный выпуск новой версии ОДНОЙ командой: собирает пакет Linux (.deb), установщики Windows (-full и -lite)
# и, если есть Android SDK, APK для телефона; затем раскладывает файлы и карту YaPro-Katya3-latest.json в папку.
# Публикация на GitHub отдельной командой: .github/workflows/release.yml (он же собирает APK на раннере).
#
#   tools/release.sh /путь/к/папке/раздачи            # всё сразу
#   tools/release.sh /путь/к/папке/раздачи --docker   # deb и exe собрать в контейнере (ничего не ставится в систему)
#   tools/release.sh /путь/к/папке/раздачи --models   # плюс первый раз выложить модели (≈0,7 ГБ)
#
# Нужно (без --docker): curl, dpkg-deb, makensis (apt install nsis), python3; для APK — android-sdk и build-tools
# (см. android/tools/build_apk.sh). uv поставится сам в ~/.local/bin.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${1:-}"; shift || true
[ -n "$DEST" ] || { sed -n '2,10p' "$0"; exit 1; }
DOCKER=0; EXTRA=()
for a in "$@"; do
  case "$a" in --docker) DOCKER=1 ;; *) EXTRA+=("$a") ;; esac
done
mkdir -p "$DEST"; DEST="$(cd "$DEST" && pwd)"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$ROOT/core/version.py")
echo "== Катя $VERSION → $DEST"

if [ "$DOCKER" = 1 ]; then
  command -v docker >/dev/null || { echo "Нет docker"; exit 1; }
  docker run --rm -v "$ROOT":/src -v "${KATYA3_WIN_CACHE:-$HOME/.cache/katya3-win}":/cache ubuntu:24.04 bash -c '
    set -e; export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq nsis curl ca-certificates dpkg python3 >/dev/null
    curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null; export PATH=$HOME/.local/bin:$PATH
    cd /src && KATYA3_WIN_CACHE=/cache tools/build_deb.sh /src/dist && KATYA3_WIN_CACHE=/cache tools/build_win.sh \
      && KATYA3_WIN_CACHE=/cache tools/build_win.sh --online'
else
  for c in curl dpkg-deb makensis python3; do
    command -v $c >/dev/null || { echo "Не хватает $c. Поставьте: sudo apt install nsis curl dpkg python3  (или запустите с --docker)"; exit 1; }
  done
  if ! command -v uv >/dev/null && [ ! -x "$HOME/.local/bin/uv" ]; then
    echo "Ставлю uv (менеджер пакетов Python) в ~/.local/bin…"; curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
  fi
  export PATH="$HOME/.local/bin:$PATH"
  echo "== Пакет Linux";   "$ROOT/tools/build_deb.sh" "$ROOT/dist"
  echo "== Установщик Windows полный (5–10 минут, первый раз скачивается Python для Windows)"; "$ROOT/tools/build_win.sh"
  echo "== Установщик Windows компактный (<30 МБ, библиотеки скачивает при установке)"; "$ROOT/tools/build_win.sh" --online
fi

DEB="$ROOT/dist/katya3-assistant_${VERSION}_all.deb"
FULL="$ROOT/dist/YaPro-Katya3-Setup-$VERSION-full.exe"
LITE="$ROOT/dist/YaPro-Katya3-Setup-$VERSION-lite.exe"
APK="$ROOT/dist/YaPro-Katya3-$VERSION.apk"
FILES=()
for f in "$DEB" "$FULL" "$LITE"; do
  if [ -f "$f" ]; then FILES+=("$f"); else echo "Нет файла: $(basename "$f")"; fi
done
if [ -f "$ROOT/android/tools/build_apk.sh" ]; then
  echo "== APK для телефона (один файл, «руки» уже внутри)"
  if ! "$ROOT/android/tools/build_apk.sh" "$ROOT/dist"; then
    echo "APK не собран: нет Android SDK или ключа подписи — выпускаем без него (в GitHub-сборке APK делает android/tools/build_apk.sh в отдельном шаге)."
  fi
fi
if [ -f "$APK" ]; then FILES+=("$APK"); fi
[ "${#FILES[@]}" -gt 0 ] || { echo "Сборка не получилась — пакетов нет в dist/"; exit 1; }
NOTES=()
[ -f "$ROOT/RELEASE_NOTES.md" ] && NOTES=(--notes "$(cat "$ROOT/RELEASE_NOTES.md")")
echo "== Раскладываю в $DEST"
python3 "$ROOT/tools/publish_update.py" "${FILES[@]}" "$DEST" "${NOTES[@]}" "${EXTRA[@]}"
echo
echo "Готово. Файлы и карта YaPro-Katya3-latest.json лежат в $DEST:"
for f in "${FILES[@]}"; do echo "  $(basename "$f")"; done
echo "Публикация в GitHub: .github/workflows/release.yml (release/latest/download/YaPro-Katya3-latest.json)."
