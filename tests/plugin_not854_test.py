"""№854 (18.11): «Катя, ответь одним словом: сколько будет 2 + 3? Не используй инструменты и навыки.» — запрет
приняли за просьбу к своему плагину «Навыки YaPro Katya_3 Осмысление» (над ответом — его значок). Куски «не используй / не запускай …»
плагин больше не узнают; просьба к нему по имени — как раньше."""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
tmp = Path(tempfile.mkdtemp())
os.environ["KATYA3_STATE_DIR"] = str(tmp / "st"); os.environ["KATYA3_CONFIG_DIR"] = str(tmp / "cfg")
sys.path.insert(0, str(ROOT / "core"))
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


pd = tmp / "cfg/plugins/dwskills"
pd.mkdir(parents=True)
(pd / "plugin.json").write_text(json.dumps({"id": "dwskills", "name": "Навыки YaPro Katya_3 Осмысление", "icon": "🧩", "category": "Разное",
                                            "tagline": "Аудит и проверка навыков", "description": "Проверяет навыки YaPro Katya_3 Осмысление."},
                                           ensure_ascii=False), encoding="utf-8")
import settings as ST  # noqa: E402
import plugins as PL  # noqa: E402
P = PL.Plugins(ST.Settings(tmp / "s.json"))
P.install("dwskills")
ok((P.match("Проверь мои навыки YaPro Katya_3 Осмысление") or {}).get("id") == "dwskills", "просьба к «Навыкам YaPro Katya_3 Осмысление» — узнаётся")
ok(P.match("Катя, ответь одним словом: сколько будет 2 + 3? Не используй инструменты и навыки.") is None,
   "«Не используй инструменты и навыки» — не просьба к плагину")
ok(P.match("Ответь на один вопрос. Не запускай навыки и инструменты. Если путь неизвестен, ответь: «Путь неизвестен».") is None,
   "«Не запускай навыки» — тоже")
print("\nИТОГ:", "всё прошло" if not fails else f"провалов {len(fails)}")
sys.exit(1 if fails else 0)
