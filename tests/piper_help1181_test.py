"""№1181 (29.11): «попытался установить Piper и голос через задачи — показала, что всё установилось, а по факту нет: YaPro Katya_3 Осмысление
ищет голоса в …\\YaPro Katya_3 Осмысление\\voices, а модели легли в …\\YaPro Katya_3 Осмысление\\Piper\\voices». Задача взяла путь из справки (katya3-help), а
там его не было — придумала. Теперь справка говорит прямо: Piper встроен, голос скачивает студия сама, а папка — voices
в папке данных YaPro Katya_3 Осмысление (как VOICES_DIR в core/settings.py), не Piper\\voices."""
import os, sys
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
import settings  # noqa: E402
skill = (ROOT / "data/skills/katya3-help/SKILL.md").read_text(encoding="utf-8")
ok1 = settings.VOICES_DIR.name == "voices" and settings.VOICES_DIR.parent == settings.STATE_DIR
ok2 = "%LOCALAPPDATA%\\YaPro Katya_3 Осмысление\\voices" in skill and "~/.local/share/katya3/voices" in skill and "не в `Piper\\voices`" in skill
ok3 = "Piper уже встроен" in skill and "скачается сам" in skill
for c, m in ((ok1, "голоса YaPro Katya_3 Осмысление — STATE_DIR/voices"), (ok2, "справка называет ту же папку и предупреждает про Piper\\voices"),
             (ok3, "справка: Piper встроен, голос скачивает студия")):
    print(("✅ " if c else "❌ ") + m)
sys.exit(0 if ok1 and ok2 and ok3 else 1)
