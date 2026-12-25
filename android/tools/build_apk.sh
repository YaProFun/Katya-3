#!/bin/bash
# Сборка Катя для Android без Gradle и Google Maven: инструменты из пакетов Ubuntu
#   sudo apt install android-sdk android-sdk-platform-23 android-framework-res dalvik-exchange
# Ресурсы линкуются с framework-res из пакетов (атрибуты манифеста до Android 11; новее — fgs_type.py), Java — против android.jar API 23
# (новые API — отражением, см. Compat.java). Подпись — ключом KATYA3_KEYSTORE (по умолчанию ~/katya3-keys).
# Использование: android/tools/build_apk.sh [папка-результата]
#                android/tools/build_apk.sh --check   — только проверить сборку (ресурсы, манифест, Java, dex) без ключа
#                                                       подписи и без APK: для проверок (tests/phone_alarm_late087_test.py)
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"; ROOT="$(cd "$HERE/.." && pwd)"
CHECK=""; [ "${1:-}" = "--check" ] && { CHECK=1; shift; }
OUT="${1:-$ROOT/dist}"; [ -n "$CHECK" ] || mkdir -p "$OUT"
BT=${ANDROID_BUILD_TOOLS:-$HOME/android-sdk/build-tools/29.0.3}
FR=${ANDROID_FRAMEWORK_RES:-/usr/share/android-framework-res/framework-res.apk}
AJ=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
KS="${KATYA3_KEYSTORE:-${KATYA_KEYSTORE:-$HOME/katya3-keys/katya-release.jks}}"
KP="${KATYA_KEYPASS:-}"                                  # пароль — только из окружения или файла рядом с ключом (<ключ>.pass), не из кода
[ -z "$KP" ] && [ -f "$KS.pass" ] && KP=$(cat "$KS.pass")
[ -n "$KP" ] || [ -n "$CHECK" ] || { echo "нет пароля ключа подписи: задайте KATYA_KEYPASS или положите его в $KS.pass" >&2; exit 1; }
VER=$(sed -n 's/.*static final String VERSION = "\([0-9.]*\)".*/\1/p' "$HERE/src/pro/yapro/katya3/BuildInfo.java")
CODE=$(echo "$VER" | awk -F. '{print $1*10000+$2*100+$3}')
B=$(mktemp -d); trap 'rm -rf "$B"' EXIT
mkdir -p "$B/gen" "$B/classes" "$B/assets/www"
# интерфейс: свои файлы + облики персонажей из настольного приложения
bash "$HERE/tools/www_assemble.sh" "$B/assets/www"             # интерфейс: тот же набор, что у веб-версии (tools/build_web.sh)

"$BT/aapt2" compile --dir "$HERE/res" -o "$B/res.zip"
# Одна сборка из одного кода, одной подписью: YaPro-Katya3-X.Y.Z.apk — с «руками» (Hands.java).
# Манифест берётся как есть; отдельных вариантов (без «рук», для магазинов) больше нет.
"$BT/aapt2" link -I "$FR" --manifest "$HERE/AndroidManifest.xml" --java "$B/gen" -A "$B/assets" -o "$B/base.apk" \
  --min-sdk-version 24 --target-sdk-version 35 --version-code "$CODE" --version-name "$VER" "$B/res.zip"
python3 "$HERE/tools/fgs_type.py" "$B/base.apk"   # тип службы CloseLive — remoteMessaging (см. сам файл)
javac -nowarn -Xlint:-options -encoding UTF-8 -source 8 -target 8 -bootclasspath "$AJ" -d "$B/classes" \
  $(find "$HERE/src" "$B/gen" -name "*.java") 2>&1 | grep -v "JAVA_TOOL_OPTIONS" | tee "$B/javac.log" || true
if grep -q "exception has occurred in the compiler\|error:" "$B/javac.log"; then echo "Java не скомпилировалась (см. выше)"; rm -f "$ROOT"/javac.*.args; exit 1; fi
[ -n "$(find "$B/classes" -name '*.class' | head -1)" ] || { echo "Java не скомпилировалась"; exit 1; }
if command -v dalvik-exchange >/dev/null 2>&1; then
  dalvik-exchange --dex --min-sdk-version=24 --output="$B/classes.dex" "$B/classes" 2>&1 | grep -v JAVA_TOOL_OPTIONS || true
else
  "$BT/d8" --min-api 24 --output "$B" $(find "$B/classes" -name '*.class') 2>&1 | grep -v JAVA_TOOL_OPTIONS || true
fi
if [ -n "$CHECK" ]; then
  [ -s "$B/classes.dex" ] || { echo "dex не собрался" >&2; exit 1; }
  echo "сборка проходит: ресурсы, манифест, Java и dex — без подписи, APK не создан"; exit 0
fi
cp "$B/base.apk" "$B/u.apk"; (cd "$B" && zip -q u.apk classes.dex)
"$BT/zipalign" -f -p 4 "$B/u.apk" "$B/a.apk"
APK="$OUT/YaPro-Katya3-$VER.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$KP" --ks-key-alias katya3 --out "$APK" "$B/a.apk" 2>&1 | grep -v JAVA_TOOL_OPTIONS || true
"$BT/apksigner" verify "$APK" >/dev/null 2>&1 || { echo "подпись $APK не прошла проверку" >&2; exit 1; }   # неподписанный файл в выпуск не уходит
ls -la "$APK"
