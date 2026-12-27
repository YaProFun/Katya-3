#!/usr/bin/env python3
"""Тестовый запуск 3D-редактора лица Humanoit (https://github.com/azakhary/humanoit) рядом с Катей.

Это ВЕТКА humanoid-test: эксперимент, в основной сборке Кати его нет. Репозиторий humanoit
не копируется в Катю — он клонируется в _humanoid/ (в .gitignore), зависимости ставятся
туда же, данные персонажа (~83 МБ, MetaHuman от Epic Games) скачиваются ТОЛЬКО с согласия
владельца — флагом --accept-terms (условия: https://www.unrealengine.com/eula/unrealengine).

    python tools/humanoid_test.py              # всё по порядку: подготовить и запустить
    python tools/humanoid_test.py --check      # только показать, что уже готово
    python tools/humanoid_test.py --accept-terms   # разрешить скачать данные персонажа
    python tools/humanoid_test.py --data D:\\Humanoit   # своя папка данных (вне репозитория)
    python tools/humanoid_test.py --online     # открыть онлайн-редактор https://humanoit.dev без установки
    python tools/humanoid_test.py --port 5850  # 5848 (по умолчанию), 5850 или 5872

Нужен Node.js 22.12+ и npm. После запуска редактор откроется на http://127.0.0.1:5848/editor.html
(первый запуск долгий: сборка Vite ~40 с). Остановить — Ctrl+C в этом окне.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "_humanoid" / "humanoit"          # клон humanoit — вне коммита
REPO = "https://github.com/azakhary/humanoit.git"
NODE_MIN = (22, 12)
PORTS = {"5848": 5848, "5850": 5850, "5872": 5872}
DEFAULT_DATA = Path.home() / "Humanoit"           # по умолчанию вне репозитория, как советует humanoit
TERMS = "https://www.unrealengine.com/eula/unrealengine"


def say(*a):
    print(*a, flush=True)


def have(cmd):
    return shutil.which(cmd) is not None


def npm():
    """На Windows npm — это npm.ps1/npm.cmd: Python умеет запускать только .cmd."""
    return "npm.cmd" if os.name == "nt" else "npm"


def node_version():
    if not have("node"):
        return None
    try:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=15)
        v = out.stdout.strip().lstrip("v").split(".")
        return tuple(int(x) for x in v[:2])
    except Exception:
        return None


def run(cmd, cwd=None, check=True):
    say("  $", " ".join(str(c) for c in cmd))
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None)
    if check and r.returncode != 0:
        raise SystemExit("команда завершилась с ошибкой (%d): %s" % (r.returncode, " ".join(str(c) for c in cmd)))


def data_ready(home):
    """local-setup пишет это в <home>/PrivateAssets/CharacterRuntime/."""
    d = Path(home) / "PrivateAssets" / "CharacterRuntime"
    return (d / "sha256.json").exists() and (d / "model.json").exists()


def prepare(accept_terms, data_dir):
    v = node_version()
    if v is None:
        raise SystemExit("Не найден Node.js. Поставьте Node 22.12+ (https://nodejs.org) и повторите.")
    if v < NODE_MIN:
        raise SystemExit("Node.js %d.%d — нужен 22.12 или новее." % v)
    say("Node.js %d.%d, npm есть: %s" % (v[0], v[1], have("npm")))
    if not (ENGINE / "package.json").exists():
        say("Клонирую humanoit в", ENGINE)
        ENGINE.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", REPO, str(ENGINE)])
    else:
        say("humanoit уже скачан:", ENGINE)
    if not (ENGINE / "node_modules" / "vite" / "package.json").exists():
        say("Ставлю зависимости (npm ci, ~10 с)…")
        run([npm(), "ci", "--no-audit", "--no-fund"], cwd=ENGINE)
    else:
        say("Зависимости уже стоят.")
    home = Path(data_dir) if data_dir else DEFAULT_DATA
    if data_ready(home):
        say("Данные персонажа уже готовы:", home)
        return home
    say("\nДанных персонажа пока нет. Они весят ~83 МБ и включают MetaHuman от Epic Games.")
    say("Условия издателя:", TERMS)
    if not accept_terms:
        say("\nЗапустите ещё раз с флагом --accept-terms, если принимаете условия — тогда данные скачаются в:")
        say("  " + str(home))
        raise SystemExit(2)
    if ROOT.resolve() in home.resolve().parents or home.resolve() == ROOT.resolve():
        raise SystemExit("Папка данных должна быть ВНЕ репозитория Кати (например %s)." % DEFAULT_DATA)
    say("Скачиваю данные в", home, "…")
    run(["node", "scripts/local-setup.mjs", "--home", str(home), "--accept-terms", "--yes"], cwd=ENGINE)
    return home


def start_editor(home, port):
    env = dict(os.environ, HUMANOIT_HOME=str(home), NO_COLOR="1")
    say("Запускаю редактор (первая сборка ~40 с)…")
    p = subprocess.Popen(["node", "scripts/start-editor.mjs", "--port", str(port)], cwd=str(ENGINE), env=env)
    url = "http://127.0.0.1:%d/editor.html" % port
    deadline = time.time() + 180
    while time.time() < deadline:
        if p.poll() is not None:
            raise SystemExit("Редактор завершился с кодом %s (см. сообщение выше)." % p.returncode)
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(2)
    else:
        raise SystemExit("Редактор не поднялся за 3 минуты.")
    say("Готово:", url)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    say("Остановить — Ctrl+C.")
    try:
        p.wait()
    except KeyboardInterrupt:
        p.terminate()
        try:
            p.wait(timeout=10)
        except Exception:
            p.kill()


def main():
    ap = argparse.ArgumentParser(description="Тестовый запуск 3D-редактора лица Humanoit рядом с Катей (ветка humanoid-test).")
    ap.add_argument("--check", action="store_true", help="только показать, что уже готово")
    ap.add_argument("--accept-terms", action="store_true", help="согласие с условиями MetaHuman (разрешает скачать ~83 МБ)")
    ap.add_argument("--data", default="", help="папка данных персонажа вне репозитория (по умолчанию ~/Humanoit)")
    ap.add_argument("--online", action="store_true", help="открыть онлайн-редактор https://humanoit.dev без установки")
    ap.add_argument("--port", default="5848", choices=sorted(PORTS))
    a = ap.parse_args()
    if a.online:
        webbrowser.open("https://humanoit.dev/editor.html")
        say("Открыт онлайн-редактор: https://humanoit.dev/editor.html (без локальной установки).")
        return
    home = Path(a.data) if a.data else DEFAULT_DATA
    if a.check:
        v = node_version()
        say("Node.js:", ("%d.%d" % v) if v else "нет")
        say("humanoit скачан:", (ENGINE / "package.json").exists(), "->", ENGINE)
        say("зависимости:  ", (ENGINE / "node_modules" / "vite" / "package.json").exists())
        say("данные:       ", data_ready(home), "->", home)
        say("онлайн-версия без установки: https://humanoit.dev/editor.html")
        return
    home = prepare(a.accept_terms, a.data)
    start_editor(home, PORTS[a.port])


if __name__ == "__main__":
    main()
