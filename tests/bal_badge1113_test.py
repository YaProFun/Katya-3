"""1.0.4 (владелец: «как на компьютере»): видимых талеров на телефоне нет. Значка баланса у имени персонажа
больше не существует (раньше — оранжевая плашка «1,7» с подсказкой «1,7630 тал.»); balBadge при этом не падает
и ничего не показывает, откуда бы его ни позвали."""
import os, re, subprocess, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


www = Path(tempfile.mkdtemp()) / "www"
subprocess.run(["bash", str(ROOT / "android/tools/www_assemble.sh"), str(www)], check=True, capture_output=True)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 393, "height": 820}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route(re.compile(r"^https?://"), lambda r: r.abort())
    pg.goto((www / "index.html").as_uri()); pg.wait_for_timeout(1300); pg.evaluate("closeSheets()")
    ok(pg.locator("#bal").count() == 0 and pg.locator("#bal-t").count() == 0, "значка баланса в шапке нет")
    pg.evaluate("S.llm = Object.assign({}, S.llm, { cloud: true }); balBadge({ site: true, balance: 1.763, balance_text: '1,7630 тал.', percent: 5 }); balBadge(null)")
    ok(pg.locator("#bal, #bal-t").count() == 0 and not errs, f"balBadge не падает и ничего не показывает: {errs[:1]}")
    html = (www / "index.html").read_text(encoding="utf-8")
    ok("Пополнить талеры" not in html and "баланс" not in html.lower(), "в каркасе нет ни кнопки баланса, ни слов о пополнении")
    b.close()
print("ИТОГ:", "всё прошло" if not fails else f"{len(fails)} ошибок")
sys.exit(1 if fails else 0)
