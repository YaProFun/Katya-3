"""Телефон — одна сборка (решение владельца 1.0.2): отдельной сборки «для магазинов» и сборки без «рук» больше нет.
build_apk.sh делает один APK YaPro-Katya3-X.Y.Z.apk: один aapt2 link по одному манифесту, «руки» и самообновление
(REQUEST_INSTALL_PACKAGES, UpdateProvider) — в каждом. Приложение больше не спрашивает у моста про магазин."""
import os, sys
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
bad = 0


def ok(c, m):
    global bad
    bad += 0 if c else 1
    print(("✅ " if c else "❌ ") + m)


sh = (ROOT / "android/tools/build_apk.sh").read_text(encoding="utf-8")
ok(sh.count("aapt2") >= 2 and sh.count(" link ") == 1, "ресурсы линкуются один раз — по одному манифесту")
ok("-hands" not in sh and "-store" not in sh and "hands.apk" not in sh and "store.apk" not in sh, "нет отдельных имён для «магазина» и сборки без «рук»")
ok('APK="$OUT/YaPro-Katya3-$VER.apk"' in sh and 'sign --ks "$KS"' in sh and 'apksigner" verify' in sh, "имя файла и проверка подписи — как у единственного выпуска")
ok('fgs_type.py" "$B/base.apk"' in sh, "тип службы поправлен в единственной собранной основе")
ok("<<'PY'" not in sh, "текста питона внутри скрипта уже нет")
full = (ROOT / "android/AndroidManifest.xml").read_text(encoding="utf-8")
ok("REQUEST_INSTALL_PACKAGES" in full and "UpdateProvider" in full, "в единой сборке есть самообновление")
ok(".Hands" in full and "pro.katya3.store" not in full, "«руки» есть, метки магазина нет")
br = (ROOT / "android/src/pro/yapro/katya3/Bridge.java").read_text(encoding="utf-8")
ok('.put("store"' not in br and "private boolean store()" not in br and "pro.katya3.store" not in br, "мост больше не сообщает про магазин")
app = (ROOT / "android/assets/www/app.js").read_text(encoding="utf-8")
ok("inf.store" not in app and "Обновления приходят через магазин приложений" not in app, "интерфейс телефона не ищет ветку магазина")
print("ИТОГ:", "всё в порядке" if not bad else f"ошибок {bad}")
sys.exit(1 if bad else 0)
