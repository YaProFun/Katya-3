"""№706 (пакет 14.11): «Раздел «Мозг»: при обновлении слетел адрес сервера для модели» — на снимке у «YaPro Katya_3 Осмысление Облака»
протокол Anthropic и «не найдено: проверьте адрес». Облако YaPro Katya_3 Осмысление отвечает только по OpenAI-протоколу: профиль облака
приводится к openai при загрузке и при каждом сохранении настроек, а в студии протокол облака не меняется."""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(os.environ.get("KATYA3_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "core"))
fails = []


def ok(c, m):
    print(("✅ " if c else "❌ ") + m)
    if not c:
        fails.append(m)


import settings as S  # noqa: E402
d = Path(tempfile.mkdtemp())
f = d / "settings.json"
CLOUD = {"name": "YaPro Katya_3 Осмысление Облако", "kind": "anthropic", "base_url": "https://katya3.local/dwrapp/cloud.php?p=", "api_key": "k",
         "model": "chat", "cloud": True}
OWN = {"name": "ProxyAPI", "kind": "anthropic", "base_url": "https://api.proxyapi.ru", "model": "x"}
f.write_text(json.dumps({"llm": {"active": "katya3-cloud", "profiles": {"katya3-cloud": CLOUD, "own": OWN}}}), encoding="utf-8")
st = S.Settings(f)
ok(st.get("llm", "profiles", "katya3-cloud", "kind") == "openai", "при загрузке облако — снова OpenAI-протокол")
ok(st.get("llm", "profiles", "own", "kind") == "anthropic", "свой Anthropic-сервер не трогаем")
st.update({"llm": {"profiles": {"katya3-cloud": dict(CLOUD)}}})
ok(json.loads(f.read_text(encoding="utf-8"))["llm"]["profiles"]["katya3-cloud"]["kind"] == "openai",
   "переключили в студии на Anthropic — сохраняется OpenAI")
js = (ROOT / "ui/studio/brain.js").read_text(encoding="utf-8")
ok('p.cloud && k === "kind"' in js and "inp.disabled = true" in js, "в студии протокол облака не выбирается")
print("\nИТОГ:", "всё прошло" if not fails else f"провалов {len(fails)}")
sys.exit(1 if fails else 0)
