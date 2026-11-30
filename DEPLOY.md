# Deploy

## NAS (Docker Compose)

Target: `dadisc01@nasomv`, app dir `/home/dadisc01/yoto-audio-manager`, LAN port `8789` (Portainer uses 8000).

```bash
rsync -az --delete \
  --exclude '.git' --exclude '.venv' --exclude 'frontend/node_modules' \
  --exclude 'data' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude '.pytest_cache' --exclude 'backend/yoto_audio_manager.egg-info' \
  --exclude '.env' \
  ./ dadisc01@nasomv:/home/dadisc01/yoto-audio-manager/

ssh dadisc01@nasomv 'cd /home/dadisc01/yoto-audio-manager && \
  [ -f .env ] || cp .env.example .env && \
  grep -q "\"8789:8000\"" docker-compose.yml || sed -i "s/\"8000:8000\"/\"8789:8000\"/" docker-compose.yml && \
  docker compose up -d --build'
```

**Never overwrite `.env` during deploy.** It contains `UI_PASSWORD`, `HELPER_BEARER_TOKEN`, `MCP_BEARER_TOKEN`.

## Required prod env

```env
APP_ENV=prod
ALLOW_ORIGINS=http://nasomv:8789,http://192.168.1.33:8789
UI_PASSWORD=<strong-random>
MCP_BEARER_TOKEN=<strong-random>
HELPER_BEARER_TOKEN=<strong-random>
LOCAL_COMPUTE_ENABLED=false

# Yoto publishing (optional until used)
YOTO_CLIENT_ID=<yoto-client-id>
YOTO_CLIENT_SECRET=<yoto-client-secret-if-confidential>
YOTO_SCOPE=user:content:manage offline_access
```

## Helper (GPU rig / ollm)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ./helper[whisper]  # or pip install httpx faster-whisper 'av>=10,<16'
YOTO_NAS_URL=http://192.168.1.33:8789 \
YOTO_HELPER_TOKEN=<HELPER_BEARER_TOKEN> \
YOTO_WORKER_ID=gpu-rig \
yoto-helper --model small --device auto --compute-type int8
```

Mock mode: `yoto-helper --mock --once`.

## MCP client

MCP endpoint: `http://192.168.1.33:8789/mcp/` (Streamable HTTP), `Authorization: Bearer <MCP_BEARER_TOKEN>`.
Tools are read/analyze/staged-enqueue only; no silent Yoto publish/canon mutation.
