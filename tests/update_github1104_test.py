"""04.11, владелец: «Занят: проверяет обновления — 113 с… то нормально работает, а то по 5 минут открывает сайт».
Тогда (0.82.2) обновления шли с сайта, а GitHub был запасным путём по полю "github" в latest.json.

1.0.2: обновления теперь только с GitHub — карта YaPro-Katya3-latest.json лежит в последнем выпуске
(https://github.com/YaProFun/Katya-3/releases/latest/download/YaPro-Katya3-latest.json), у неё разделы
windows/lite/android, а пакет для Linux — верхний уровень (deb, sha256, size). Тест проверяет это поведение:
- адрес по умолчанию и пустой адрес в настройках — GitHub-карта; старый адрес сайта (katya3.local) заменяется на неё;
- пакет берётся по адресу из карты (относительное имя — от адреса самой карты), на старый сайт запросов нет;
- sha256 сверяется всегда — подменённый файл не принимается, .part удаляется;
- оборвалось — докачка с места обрыва (Range);
- ручная проверка при медленном сервере качает своим темпом до конца; фоновая — бросает и откладывает на час;
- фоновая проверка качает через случайную задержку 0–6 ч (помнится между запусками), ручная — сразу;
- ручная проверка отвечает за секунды, скачивание идёт в фоне с ходом: «Скачиваю 99.2.0 — 45 % (с …)» — и в виджете;
- карта недоступна (503/молчит), версия не новее, пакета для этой системы нет — ничего не качаем;
- updates.mirror_github = false и старое поле "github" в карте больше ни на что не влияют: GitHub — основной источник;
- publish_update.py пишет карту нового образца: поле "github" не пишется, ключ --no-github удалён."""
import srctext  # noqa: E402 — текст исходника вместе с частями (tests/srctext.py)
import hashlib, json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
tmp = Path(tempfile.mkdtemp())
os.environ.update(KATYA3_STATE_DIR=str(tmp / "st"), KATYA3_CONFIG_DIR=str(tmp / "cfg"))
for k in [k for k in os.environ if "proxy" in k.lower()]:
    os.environ.pop(k)
sys.path.insert(0, str(ROOT / "core"))
import updater as UP  # noqa: E402
UP.UPDATE_EVERY = UP.UPDATE_JITTER = 0          # ритм «раз в 2–3 дня» (1.0.53) проверяет update_cadence1120_test
UP.Updater.fresh_install = lambda self: False   # «первая версия — сразу» (1.0.71) проверяет update_cadence1120_test; здесь — обычные обновления
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


DATA = os.urandom(300_000)
SHA = hashlib.sha256(DATA).hexdigest()
OTHER = os.urandom(300_000)
NAME = "katya3-assistant_99.2.0_all.deb"
WIN_NAME = "YaPro-Katya3-Setup-99.2.0-full.exe"
PKG = WIN_NAME if UP.WIN else NAME       # каким разделом карты пользуется ядро на этой системе: windows.exe или deb
MODE = {"map": "ok", "gh": "ok"}     # карта: ok | 503 | silent;  пакет на GitHub-адресе: ok | slow | silent | 503 | cut | other
HITS = []                            # (кто, Range): кто = gh (адрес выпуска /releases/) или site (старый сайт /dwrapp/)
MAPS = []                            # пути, по которым просили карту latest.json


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        who = "gh" if "/releases/" in self.path else "site"
        if self.path.endswith("latest.json"):
            MAPS.append(self.path)
            if MODE["map"] == "503":
                self.send_response(503); self.send_header("Content-Length", "0"); self.end_headers(); return
            if MODE["map"] == "silent":
                time.sleep(4); self.close_connection = True; return
            body = json.dumps(LATEST).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        HITS.append((who, self.headers.get("Range")))
        mode = MODE.get(who, "ok")
        if mode == "503":
            self.send_response(503); self.send_header("Content-Length", "0"); self.end_headers(); return
        if mode == "silent":
            time.sleep(4); return
        data = OTHER if mode == "other" else DATA
        start = 0
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            start = int(rng[6:].split("-")[0])
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            self.send_response(200)
        part = data[start:]
        self.send_header("Content-Length", str(len(part))); self.end_headers()
        try:
            if mode == "cut" and not rng:                      # первый заход обрывается на трети
                self.wfile.write(part[:100_000]); self.wfile.flush(); self.close_connection = True
                self.connection.shutdown(2); return
            if mode == "slow":
                for i in range(0, len(part), 2000):
                    self.wfile.write(part[i:i + 2000]); self.wfile.flush(); time.sleep(0.05)
                return
            self.wfile.write(part)
        except OSError:
            pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
MAP_PATH = "/releases/download/v99.2.0/YaPro-Katya3-latest.json"
PKG_URL = BASE + MAP_PATH.rsplit("/", 1)[0] + "/" + PKG   # куда карта указывает пакет этой системы
# Карта как её пишет tools/publish_update.py: пакет Linux — верхний уровень (deb, sha256, size), пакет Windows — раздел
# windows (exe, version, sha256, size); имена файлов относительные — от адреса самой карты; поля "github" нет.
LATEST = {"name": "YaPro Katya_3", "source": "github", "version": "99.2.0", "deb": NAME, "sha256": SHA, "size": len(DATA),
          "windows": {"version": "99.2.0", "exe": WIN_NAME, "sha256": SHA, "size": len(DATA)}}
UP.SLOW_FOR, UP.SLOW_SPEED, UP.WAIT = 1, 200_000, 2      # «медленно» и «молчит» — за секунды, а не минуты


class S:
    def __init__(self, **kw):
        self.kw = kw

    def get(self, *k):
        if k == ("updates", "url"):
            return BASE + MAP_PATH                          # адрес карты в последнем выпуске GitHub (подставлен мок)
        if k == ("updates", "mirror_github"):
            return self.kw.get("mirror", True)
        return None


def client(name, **kw):
    ev = []
    u = UP.Updater(S(**kw), "0.82.1", tmp / name, emit=lambda *a, **k: ev.append(k.get("update")))
    return u, ev


def reset(gh="ok", map="ok"):
    MODE.update(map=map, gh=gh); HITS.clear(); MAPS.clear()


# 1. карта и пакет — по GitHub-адресу; сумма сверена, на старый сайт не ходили
reset()
u, ev = client("a")
i = u.check()
ok(i and Path(i["path"]).read_bytes() == DATA and i.get("from") == "127.0.0.1" and i["url"] == PKG_URL
   and MAPS == [MAP_PATH] and HITS and all(h[0] == "gh" for h in HITS),
   f"карта и пакет с GitHub-адреса — скачано, сумма сверена: {i and i.get('url')}, просили карту {MAPS}, пакет {HITS}")

# 1а. та же карта понимается и другой платформой: подменяем решение «это Windows?» — берётся второй пакет
reset()
WIN0 = UP.WIN
try:
    UP.WIN = not WIN0
    u, ev = client("other-platform")
    i = u.check()
finally:
    UP.WIN = WIN0
OTHER_PKG = NAME if WIN0 else WIN_NAME
ok(i and Path(i["path"]).read_bytes() == DATA and i["url"] == BASE + MAP_PATH.rsplit("/", 1)[0] + "/" + OTHER_PKG and i.get("from") == "127.0.0.1",
   f"другая платформа берёт свой раздел карты ({'deb' if WIN0 else 'windows.exe'}): {i and i.get('url')}")

# 2. ручная проверка: сервер медленный — качаем своим темпом до конца, ход показывает источник
reset(gh="slow")
u, ev = client("b")
i = u.check()
ok(i and Path(i["path"]).read_bytes() == DATA and i.get("from") == "127.0.0.1" and HITS and all(h[0] == "gh" for h in HITS),
   f"сервер медленный — ручная проверка докачала до конца: {i and i.get('from')}")
ok(any(e and e.get("downloading") and e["downloading"]["from"] == "127.0.0.1" for e in ev),
   "ход скачивания показывает, откуда — хост 127.0.0.1")

# 3. фоновая проверка: медленный сервер — бросаем и откладываем на час, не долбим
reset(gh="slow")
u, ev = client("c")
i = u.check(manual=False)                                   # фоновая: сначала случайная задержка 0–6 ч
spread = json.loads((tmp / "c" / "updates" / "spread.json").read_text()); spread["at"] = 0
(tmp / "c" / "updates" / "spread.json").write_text(json.dumps(spread))   # задержка уже прошла
i = u.check(manual=False)
ok(i is None and 3500 < u.public()["next"] - time.time() <= 3600 and "медленно" in u.last["error"]
   and "через час" in u.last["error"] and len(HITS) == 1,
   f"медленно и фоном — следующая попытка через час, без повторов: {u.last['error']!r}, запросов {len(HITS)}")
reset()
ok(u.check(manual=False) is None and not HITS, "в этот час фоновая проверка сервер не дёргает")
i = u.check()
ok(i and Path(i["path"]).read_bytes() == DATA and HITS, "а «Проверить обновления» руками — сразу и до конца")

# 4. сервер подсунул другой файл — отказ, ничего не принято, недокачанное убрано
reset(gh="other")
u, ev = client("d")
i = u.check()
ok(i is None and not list((tmp / "d" / "updates").glob("*.deb")) and not list((tmp / "d" / "updates").glob("*.exe"))
   and not list((tmp / "d" / "updates").glob("*.part"))
   and "контрольная сумма не совпала" in u.last["error"],
   f"отдан другой файл — не принят: {u.last['error'][:120]}")

# 5. карта недоступна — обновления нет, в ошибке адрес, пакет не просим
reset(map="503")
u, ev = client("e")
i = u.check()
ok(i is None and not HITS and BASE in u.last["error"] and "503" in u.last["error"],
   f"карта ответила 503 — обновления нет: {u.last['error'][:110]}")
reset(map="silent")
t0 = time.time()
i = u.check()
ok(i is None and not HITS and time.time() - t0 < 15, f"карта молчит — через {time.time() - t0:.0f} с сдались, пакет не просили")

# 6. версия не новее или пакета для этой системы нет — ничего не качаем
reset()
LATEST["version"] = "0.82.1"                                # ровно та, что стоит у клиента
LATEST["windows"]["version"] = "0.82.1"
u, ev = client("f")
ok(u.check() is None and not HITS, "версия в карте не новее установленной — обновления нет")
LATEST["version"] = "99.2.0"
LATEST["windows"]["version"] = "99.2.0"
if WIN0:                                                    # Windows смотрит только в раздел windows
    win0 = LATEST.pop("windows")
    ok(u.check() is None and not HITS, "в карте только Linux-пакет — на Windows обновления нет, не качаем")
    LATEST["windows"] = win0
else:
    deb0 = LATEST.pop("deb")
    ok(u.check() is None and not HITS, "в карте только Windows-пакет — на Linux обновления нет, не качаем")
    LATEST["deb"] = deb0

# 7. GitHub — основной источник: настройка «запасной путь» и старое поле "github" в карте ни на что не влияют
reset()
LATEST["github"] = f"{BASE}/gh/{NAME}"                      # так писал старый публикатор; теперь этого поля нет
LATEST["windows"]["github"] = f"{BASE}/gh/{WIN_NAME}"
u, ev = client("g", mirror=False)
i = u.check()
ok(i and Path(i["path"]).read_bytes() == DATA and i["url"] == PKG_URL
   and HITS and all(h[0] == "gh" for h in HITS),
   f"updates.mirror_github = false и поле github в карте не мешают — скачано по адресу из карты: {i and i.get('from')}")
LATEST.pop("github")
LATEST["windows"].pop("github")

# 8. обрыв — докачка с места обрыва
reset(gh="cut")
u, ev = client("h")
i = u.check()
resumed = [int(h[1][6:-1]) for h in HITS if h[1]]
ok(i and Path(i["path"]).read_bytes() == DATA and len(HITS) == 2 and resumed and 0 < resumed[0] <= 100_000,
   f"оборвалось — докачано с места обрыва (Range): {HITS}")

# 9. фоновая проверка — случайная задержка 0–6 ч, помнится; ручная — сразу
reset()
u, ev = client("i")
t0 = time.time()
i = u.check(manual=False)
nxt = u.public()["next"]
ok(i is None and not HITS and t0 <= nxt <= t0 + UP.SPREAD + 1, f"фоновая: не качает сразу, а около {time.strftime('%H:%M', time.localtime(nxt))}")
u2, _ = client("i")
u2.check(manual=False)
ok(abs(u2.public()["next"] - nxt) < 1, "после перезапуска — то же время (жребий не перебрасывается)")
ats = set()
for n in range(6):
    x, _ = client(f"r{n}")
    x.check(manual=False); ats.add(round(x.public()["next"]))
ok(len(ats) == 6, "у каждого компьютера своё время")
src = (ROOT / "core/updater.py").read_text(encoding="utf-8")
ok("self.check(manual=False)" in src and "nxt - time.time()" in src, "фоновый цикл проверяет с manual=False и просыпается к своему времени")

# 10. ручная проверка — ответ за секунды, скачивание в фоне с ходом
reset(gh="slow")
u, ev = client("j")
t0 = time.time()
i = u.check(wait=False)
dt = time.time() - t0
pub = u.public()
ok(i and i.get("downloading") and not i.get("path") and dt < 2 and pub["downloading"]["version"] == "99.2.0",
   f"«Проверить обновления» ответила за {dt:.1f} с, скачивание идёт в фоне")
for _ in range(200):
    if u.available:
        break
    time.sleep(0.05)
pcts = [e["downloading"]["pct"] for e in ev if e and e.get("downloading")]
ok(u.available and Path(u.available["path"]).read_bytes() == DATA and ev[-1].get("available"), "скачалось — событие «Доступна версия»")
ok(len(set(pcts)) >= 3 and max(pcts) > 50 and all(e["downloading"]["from"] == "127.0.0.1" for e in ev if e and e.get("downloading")),
   f"по дороге — ход в процентах и источник: {sorted(set(pcts))[:6]}…")
ok(u.public()["downloading"] is None, "скачалось — хода больше нет")

# 10. publish_update.py (1.0.2): обновления только с GitHub — карта без поля "github", --no-github больше нет
deb = tmp / NAME
deb.write_bytes(DATA)
site = tmp / "site"
penv = dict(os.environ, DWR_GH_API="http://127.0.0.1:9")     # GitHub API недоступен: публикатору он больше не нужен
MAP = "YaPro-Katya3-latest.json"
r = subprocess.run([sys.executable, str(ROOT / "tools/publish_update.py"), str(deb), str(site)], env=penv, capture_output=True, text=True)
L = json.loads((site / MAP).read_text(encoding="utf-8"))
ok(r.returncode == 0 and L.get("source") == "github" and L.get("name") == "YaPro Katya_3" and L.get("deb") == NAME
   and L.get("sha256") == SHA and L.get("version") == "99.2.0", f"publish_update: карта {MAP} с пакетом и суммой: {r.stdout[-200:]}")
ok("github" not in L and (site / NAME).exists(), "карта без поля github (старое зеркало не пишется), файл лежит в папке раздачи")
r = subprocess.run([sys.executable, str(ROOT / "tools/publish_update.py"), str(deb), str(site), "--no-github"], env=penv, capture_output=True, text=True)
ok(r.returncode == 2 and "--no-github" in r.stderr, "--no-github — ключ удалён: обновления теперь только с GitHub")

# 11. виджет: честная подпись с ходом; скачалось по нажатию — ставится
from playwright.sync_api import sync_playwright  # noqa: E402
FAKE = """window.apiCalls = []; window.pywebview = { api: new Proxy({}, { get: (_, k) => (...a) => { apiCalls.push([k, ...a]);
  if (k === 'install_update') return Promise.resolve({ ok: true, started: false }); return Promise.resolve(true); } }) };"""
CORE = r"""
(() => { window.calls = [];
  const ready = () => { if (!window.core) return setTimeout(ready, 5);
    core.retry = () => {}; core.connect = () => {}; if (core.ws) { core.ws.onclose = null; core.ws.onerror = null; try { core.ws.close(); } catch (e) {} }
    core.call = async (c, a) => { calls.push([c, a]);
      if (c === "update_check") return { current: "0.82.1", available: null, error: "", downloading: { version: "0.82.2", pct: 0, from: "katya3.local", manual: true } };
      return {}; };
    setTimeout(() => core.emit("hello", { version: "0.82.1" }), 200); };
  ready(); })();
"""
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    pg = b.new_page(viewport={"width": 300, "height": 420}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("http*://**", lambda r: r.abort())
    pg.add_init_script(FAKE); pg.add_init_script(CORE)
    pg.goto((ROOT / "ui/hud.html").as_uri()); pg.wait_for_timeout(1500)
    pg.hover("#card"); pg.click("#b-upd"); pg.wait_for_timeout(300)
    ok("Скачиваю 0.82.2 — 0 % (с katya3.local)" in pg.inner_text("#upd"), f"сразу после проверки — «Скачиваю…», а не «Проверяю» минутами: {pg.inner_text('#upd')!r}")
    pg.evaluate("core.emit('update', { update: { current: '0.82.1', available: null, downloading: { version: '0.82.2', pct: 45, from: 'GitHub', manual: true } } })")
    pg.wait_for_timeout(200)
    ok(pg.inner_text("#upd").strip() == "Скачиваю 0.82.2 — 45 % (с GitHub)", f"ход: {pg.inner_text('#upd')!r}")
    ok(not [c for c in pg.evaluate("apiCalls") if c[0] == "install_update"], "пока качается — не ставит")
    pg.evaluate("core.emit('update', { update: { current: '0.82.1', available: { version: '0.82.2', path: '/tmp/z.deb' }, downloading: null } })")
    pg.wait_for_timeout(500)
    inst = [c for c in pg.evaluate("apiCalls") if c[0] == "install_update"]
    ok(inst and inst[0][1] == "/tmp/z.deb", f"скачалось по нажатию значка — ставится, как раньше: {inst}")
    # фоновое скачивание (не по нажатию) виджет не показывает — только плашку, когда готово
    pg.reload(); pg.wait_for_timeout(1200)
    pg.evaluate("core.emit('update', { update: { current: '0.82.1', available: null, downloading: { version: '0.82.3', pct: 30, from: 'katya3.local', manual: false } } })")
    pg.wait_for_timeout(200)
    ok("Скачиваю" not in pg.inner_text("#upd") or not pg.is_visible("#upd"), "фоновое скачивание — тихо")
    ok(not errs, f"без ошибок на странице: {errs[:3]}")
    b.close()
src = srctext.text(ROOT, "core/engine_commands.py")
ok("self.updater.check(wait=False)" in src, "команда update_check не ждёт скачивания")
srv.shutdown()
print("\nИТОГ:", "всё прошло" if not fails else f"провалов {len(fails)}")
sys.exit(1 if fails else 0)
