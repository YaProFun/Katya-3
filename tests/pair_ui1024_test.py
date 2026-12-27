"""Студия: общий помощник escH — в core.js (первый файл студии), поэтому виден всегда, даже если один файл студии
не загрузился; ошибки страницы уходят в журнал ядра (js_errors).

28.12: подключение по коду с другого устройства (аккаунт katya3.pro, поля #dk-key/#dk-go/#dk-res) вырезано —
проверок про форму кода больше нет. Остались проверки core.js, от которых зависела перерисовка после сбоя."""
import os, re
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


FAKE = "window.pywebview = { api: new Proxy({}, { get: () => () => Promise.resolve(true) }) };"
CORE = r"""
(() => { window.calls = [];
  const ready = () => { if (!window.core) return setTimeout(ready, 5);
    core.retry = () => {}; core.connect = () => {}; if (core.ws) { core.ws.onclose = null; core.ws.onerror = null; try { core.ws.close(); } catch (e) {} }
    core.call = async (c, a) => { calls.push([c, a]); return {}; };
    setTimeout(() => core.emit("hello", {}), 300); };
  ready(); })();
"""
with sync_playwright() as p:
    b = p.chromium.launch()
    for broken in (False, True):
        pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []
        pg.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
        pg.route(re.compile(r"^https?://"), lambda r: r.abort())
        if broken:                                              # как у человека: один файл студии не загрузился
            pg.route(re.compile(r"studio/folder\.js$"), lambda r: r.abort())
        pg.add_init_script(FAKE); pg.add_init_script(CORE)
        pg.goto((ROOT / "ui/settings.html").as_uri() + "?port=1"); pg.wait_for_timeout(1200)
        what = "один файл студии не загрузился" if broken else "всё загрузилось"
        ok(pg.evaluate("typeof escH") == "function", f"{what}: escH есть всегда (core.js)")
        if broken:
            pg.wait_for_timeout(2500)
            ok(pg.evaluate("calls.some(c => c[0] === 'js_errors')") or not pg.evaluate("(window.__jsErr || []).length"), "ошибки страницы уходят в журнал ядра")
            ok(not any("escH" in e for e in errs), f"ошибок «escH is not defined» нет: {errs[:2]}")
        pg.close()
    b.close()
print("ИТОГ:", "все проверки пройдены" if not fails else f"не пройдено {len(fails)}")
if fails:
    raise SystemExit(1)
