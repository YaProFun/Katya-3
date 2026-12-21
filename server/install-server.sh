#!/bin/bash
# YaPro Katya_3 Осмысление Server — ставится на ваш сервер (где уже работает vLLM).
#   sudo ./install-server.sh                 — распознавание GigaAM и русские голоса Vosk TTS на CPU (порт 8090)
#   sudo ./install-server.sh --with-tts      — плюс голоса Qwen3-TTS через vLLM-Omni на видеокарте (порт 8091)
#   sudo ./install-server.sh --tts-only      — только голоса Qwen3-TTS (распознавание у вас уже есть своё, например в Docker)
#   Видеокарта для голоса — KATYA3_TTS_GPU в /etc/katya3-server.env (номер как в nvidia-smi), доля её памяти — KATYA3_TTS_GPU_UTIL.
# Настройки: /etc/katya3-server.env  (ключ, порты, модели). Логи: journalctl -u katya3-speech -f
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Запустите через sudo"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR=/opt/katya3-server
WITH_TTS=0; TTS_ONLY=0
case "${1:-}" in --with-tts) WITH_TTS=1 ;; --tts-only) WITH_TTS=1; TTS_ONLY=1 ;; esac

apt-get install -y -q python3-venv ffmpeg >/dev/null
mkdir -p "$DIR"; cp -r "$HERE/speech" "$HERE/tts" "$DIR/"
# числа словами и латиница русскими буквами для голоса — тот же модуль, что у YaPro Katya_3 Осмысление на компьютере
for f in "$HERE/../core/speechnorm.py" "$HERE/core/speechnorm.py"; do [ -f "$f" ] && cp "$f" "$DIR/speech/"; done
id katya3 >/dev/null 2>&1 || useradd --system --home "$DIR" --shell /usr/sbin/nologin katya3

if [ ! -f /etc/katya3-server.env ]; then
  cat > /etc/katya3-server.env <<ENV
# Ключ, который клиенты YaPro Katya_3 Осмысление указывают в настройках (пусто = без ключа, только для доверенной сети)
KATYA3_SPEECH_KEY=$(head -c 18 /dev/urandom | base64 | tr -d '/+=')
KATYA3_SPEECH_PORT=8090
KATYA3_SPEECH_MODEL=gigaam-v3-e2e-rnnt
# Голоса на CPU в том же сервисе (/v1/audio/speech), ~0,2 ГБ, скачиваются при первом запуске; 0 — выключить
KATYA3_SPEECH_TTS=vosk-model-tts-ru-0.9-multi
# Голос Qwen3-TTS (--with-tts): 0.6B — около 4 ГБ видеопамяти, 1.7B — заметно лучше, около 8 ГБ
KATYA3_TTS_PORT=8091
KATYA3_TTS_MODEL=Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice
# видеокарта для голоса — номер как в nvidia-smi; доля её памяти (0.35 от 24 ГБ — около 8,4 ГБ)
KATYA3_TTS_GPU=0
KATYA3_TTS_GPU_UTIL=0.35
HF_HOME=$DIR/hf
ENV
  chmod 640 /etc/katya3-server.env; chgrp katya3 /etc/katya3-server.env
fi

grep -q '^KATYA3_TTS_GPU=' /etc/katya3-server.env || echo 'KATYA3_TTS_GPU=0' >> /etc/katya3-server.env
if [ $TTS_ONLY = 0 ]; then
echo "== Распознавание (GigaAM)"
python3 -m venv "$DIR/speech-venv"
"$DIR/speech-venv/bin/pip" install -q --upgrade pip
ORT=onnxruntime; command -v nvidia-smi >/dev/null && ORT=onnxruntime-gpu
"$DIR/speech-venv/bin/pip" install -q fastapi "uvicorn[standard]" python-multipart numpy "onnx-asr[hub]" "$ORT"
# голоса Vosk TTS: без зависимостей — иначе pip поставит onnxruntime для CPU поверх onnxruntime-gpu
"$DIR/speech-venv/bin/pip" install -q --no-deps vosk-tts && "$DIR/speech-venv/bin/pip" install -q requests tokenizers tqdm
grep -q '^KATYA3_SPEECH_TTS=' /etc/katya3-server.env || echo 'KATYA3_SPEECH_TTS=vosk-model-tts-ru-0.9-multi' >> /etc/katya3-server.env
cat > /etc/systemd/system/katya3-speech.service <<UNIT
[Unit]
Description=YaPro Katya_3 Осмысление Speech — распознавание речи GigaAM и голоса Vosk TTS (OpenAI API)
After=network-online.target
[Service]
User=katya3
EnvironmentFile=/etc/katya3-server.env
WorkingDirectory=$DIR/speech
ExecStart=/bin/sh -c 'exec $DIR/speech-venv/bin/uvicorn server:app --host 0.0.0.0 --port \${KATYA3_SPEECH_PORT}'
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
fi
mkdir -p "$DIR/hf"; chown -R katya3:katya3 "$DIR"

if [ $WITH_TTS = 1 ]; then
  echo "== Голос (Qwen3-TTS в vLLM-Omni) — это самый тяжёлый шаг, 5–15 минут"
  python3 -m venv "$DIR/tts-venv"
  "$DIR/tts-venv/bin/pip" install -q --upgrade pip
  "$DIR/tts-venv/bin/pip" install -q "git+https://github.com/vllm-project/vllm-omni.git"
  cat > /etc/systemd/system/katya3-tts.service <<UNIT
[Unit]
Description=YaPro Katya_3 Осмысление TTS — Qwen3-TTS через vLLM-Omni (OpenAI /v1/audio/speech)
After=network-online.target
[Service]
User=katya3
EnvironmentFile=/etc/katya3-server.env
Environment=CUDA_DEVICE_ORDER=PCI_BUS_ID
ExecStart=/bin/sh -c 'exec env CUDA_VISIBLE_DEVICES=\${KATYA3_TTS_GPU:-0} $DIR/tts-venv/bin/vllm serve \${KATYA3_TTS_MODEL} --omni --host 0.0.0.0 --port \${KATYA3_TTS_PORT} --gpu-memory-utilization \${KATYA3_TTS_GPU_UTIL}'
Restart=on-failure
RestartSec=10
[Install]
WantedBy=multi-user.target
UNIT
  chown -R katya3:katya3 "$DIR"
fi

# Описание сервера для клиентов (/.well-known/katya3.json): адреса моделей, код доступа — заглушкой ${KEY}
set -a; . /etc/katya3-server.env; set +a     # экспорт — генератору описания нужны эти переменные
IP=$(hostname -I | awk '{print $1}')
HOST="${KATYA3_PUBLIC_HOST:-$IP}"
VLLM_URL="${KATYA3_VLLM_URL:-http://$HOST:8000/v1}"
mkdir -p /etc/katya3-server
python3 - "$HOST" "$VLLM_URL" "$WITH_TTS" > /etc/katya3-server/katya3.json <<'PY'
import json, os, socket, sys
host, vllm, tts = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
key = bool(os.environ.get("KATYA3_SPEECH_KEY"))
m = {"katya3": 1, "name": f"YaPro Katya_3 Осмысление Server ({socket.gethostname()})",
     "llm": {"active": "katya3-server", "profiles": {"katya3-server": {
         "name": "YaPro Katya_3 Осмысление Server — vLLM", "kind": "openai", "base_url": vllm,
         "api_key": "${KEY}" if os.environ.get("KATYA3_VLLM_USES_KEY") == "1" else "", "model": "", "disable_thinking": True}}},
     "stt": {"engine": "remote", "remote": {"base_url": f"http://{host}:{os.environ.get('KATYA3_SPEECH_PORT', '8090')}/v1",
                                            "api_key": "${KEY}" if key else "", "model": "gigaam-v3", "language": "ru"}}}
if key:
    m["key"] = {"required": True, "hint": "Код доступа выдаёт владелец сервера"}
if os.environ.get("KATYA3_SPEECH_TTS", "1") not in ("", "0", "off"):     # голоса Vosk TTS в этом же сервисе
    m["tts"] = {"engine": "remote", "remote": {"base_url": f"http://{host}:{os.environ.get('KATYA3_SPEECH_PORT', '8090')}/v1",
                "api_key": "${KEY}" if key else "", "model": "vosk-tts", "sample_rate": 22050}}
if tts:
    m["tts"] = {"engine": "remote", "remote": {"base_url": f"http://{host}:{os.environ.get('KATYA3_TTS_PORT', '8091')}/v1",
                "model": os.environ.get("KATYA3_TTS_MODEL", ""), "sample_rate": 24000, "extra": {"language": "Russian"}}}
print(json.dumps(m, ensure_ascii=False, indent=2))
PY
chmod 644 /etc/katya3-server/katya3.json

systemctl daemon-reload
[ $TTS_ONLY = 0 ] && systemctl enable --now katya3-speech.service
[ $WITH_TTS = 1 ] && systemctl enable --now katya3-tts.service
if [ $TTS_ONLY = 1 ]; then
  echo
  echo "Готово: голос Qwen3-TTS ставится на видеокарту $KATYA3_TTS_GPU (первый запуск скачивает модель, 5–15 минут):"
  echo "  journalctl -u katya3-tts -f        — ждите строку о запуске сервера на порту $KATYA3_TTS_PORT"
  echo "Потом одна строка в .env сайта — и голос появится у всех (телефоны, компьютеры, у каждого персонажа свой):"
  echo "  KATYA3_CLOUD_TTS=http://$IP:$KATYA3_TTS_PORT/v1"
  exit 0
fi
echo
echo "Готово. На компьютерах: студия YaPro Katya_3 Осмысление → «Подключение» → адрес  $HOST:$KATYA3_SPEECH_PORT"
echo "  (код доступа: $KATYA3_SPEECH_KEY). Описание сервера: /etc/katya3-server/katya3.json — его можно править."
echo "  Своё доменное имя: KATYA3_PUBLIC_HOST=katya3.ru в /etc/katya3-server.env и повторите установку."
echo "  Ссылка для сайта: katya3://connect?server=$HOST:$KATYA3_SPEECH_PORT"
echo
echo "Или вручную:"
echo "  Слух  → «Сервер распознавания»: адрес http://$IP:$KATYA3_SPEECH_PORT/v1  ключ $KATYA3_SPEECH_KEY"
echo "  Голос → «Сервер синтеза»: адрес http://$IP:$KATYA3_SPEECH_PORT/v1  ключ $KATYA3_SPEECH_KEY  (голоса Vosk TTS)"
echo "  Сайт katya3.local (облако): в .env  KATYA3_CLOUD_TTS=http://$IP:$KATYA3_SPEECH_PORT/v1  KATYA3_CLOUD_TTS_KEY=$KATYA3_SPEECH_KEY"
echo "    — и телефоны без русского голоса заговорят голосом YaPro Katya_3 Осмысление"
[ $WITH_TTS = 1 ] && echo "  Голос Qwen3 → «Сервер синтеза»: адрес http://$IP:$KATYA3_TTS_PORT/v1  модель $KATYA3_TTS_MODEL  частота 24000"
echo "Первый запуск скачивает модели — следите: journalctl -u katya3-speech -u katya3-tts -f"
