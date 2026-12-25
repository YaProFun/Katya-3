"""Обновления для двух ОС из одной карты YaPro-Katya3-latest.json: publish_update кладёт .deb и .exe, Linux видит свой пакет,
Windows — свои разделы "windows" (полный офлайн) и "lite" (компактный онлайн); контрольная сумма проверяется;
карта без раздела Windows не ломает клиентов.
На Linux Windows-клиент изображается подменой updater.WIN; под Windows — настоящий."""
import http.server, json, os, socket, subprocess, sys, tempfile, threading
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
SRC = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp())
os.environ["KATYA3_CONFIG_DIR"] = str(tmp / "cfg")
sys.path.insert(0, str(ROOT / "core"))
import updater  # noqa: E402
ok = lambda c, m: print(("✅ " if c else "❌ ") + m)

site = tmp / "www" / "dwrapp"; site.mkdir(parents=True)
deb = tmp / "katya3-assistant_99.2.0_all.deb"; deb.write_bytes(b"!<arch>\n" + os.urandom(4000))
exe = tmp / "YaPro-Katya3-Setup-99.3.0-full.exe"; exe.write_bytes(b"MZ" + os.urandom(6000))
lite = tmp / "YaPro-Katya3-Setup-99.3.0-lite.exe"; lite.write_bytes(b"MZ" + os.urandom(2500))
pub = lambda *a: subprocess.run([sys.executable, str(SRC / "tools/publish_update.py"), *map(str, a)], capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
MAP = "YaPro-Katya3-latest.json"
r = pub(deb, site, "--notes", "Linux")
man = json.loads((site / MAP).read_text(encoding="utf-8"))
ok(r.returncode == 0 and man.get("deb") == deb.name and "windows" not in man, f"сначала только .deb ({r.stderr.strip()[-120:]})")
r = pub(exe, site, "--notes", "Windows")
man = json.loads((site / MAP).read_text(encoding="utf-8"))
w = man.get("windows") or {}
ok(r.returncode == 0 and w.get("exe") == exe.name and w.get("version") == "99.3.0" and len(w.get("sha256", "")) == 64
   and (site / exe.name).exists(), "полный установщик Windows — свой раздел windows в карте обновления")
ok(man.get("deb") == deb.name and man.get("version") == "99.2.0", "раздел Linux не тронут")
r = pub(lite, site)
man = json.loads((site / MAP).read_text(encoding="utf-8"))
li = man.get("lite") or {}
ok(r.returncode == 0 and li.get("exe") == lite.name and li.get("version") == "99.3.0" and len(li.get("sha256", "")) == 64
   and (site / lite.name).exists() and man.get("windows") == w and man.get("notes") == "Windows",
   "компактный установщик Windows — раздел lite рядом с полным, прежние данные целы")

s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
H = type("H", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), lambda *a, **k: H(*a, directory=str(tmp / "www"), **k))
threading.Thread(target=srv.serve_forever, daemon=True).start()


class S:
    def get(self, *k):
        return {"updates": {"url": f"http://127.0.0.1:{port}/dwrapp/YaPro-Katya3-latest.json"}}.get(k[0], {}).get(k[1]) if len(k) > 1 else None


def client(win, name):
    updater.WIN = win
    return updater.Updater(S(), "0.12.0", tmp / name, emit=lambda *a, **k: None)


real_win = os.name == "nt"
u = client(True, "st_win")
i = u.check()
ok(i and i["version"] == "99.3.0" and Path(i["path"]).name == exe.name and Path(i["path"]).read_bytes() == exe.read_bytes(),
   f"Windows-клиент скачал свой установщик{' (настоящий Windows)' if real_win else ''}")
u = client(False, "st_lin")
i = u.check()
ok(i and i["version"] == "99.2.0" and i["path"].endswith(".deb"), "Linux-клиент скачал .deb, Windows-раздел не видит")

man["windows"]["sha256"] = "0" * 64
(site / MAP).write_text(json.dumps(man), encoding="utf-8")
u = client(True, "st_win2")
ok(u.check() is None and "контрольная" in u.last.get("error", ""), "подменённый установщик не принимается")

del man["windows"]
(site / MAP).write_text(json.dumps(man), encoding="utf-8")
ok(client(True, "st_win3").check() is None, "карта без раздела Windows — Windows-клиент просто не видит обновления")
man["windows"] = {"version": "0.11.0", "exe": exe.name, "sha256": w["sha256"]}
(site / MAP).write_text(json.dumps(man), encoding="utf-8")
ok(client(True, "st_win4").check() is None, "версия на сайте старше — не предлагаем")
srv.shutdown()
updater.WIN = real_win
