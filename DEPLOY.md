# Deploy

## NAS (Docker Compose)

Target: `dadisc01@nasomv`, app dir `/home/dadisc01/yoto-audio-manager`, LAN port `8789` (Portainer uses 8000). HTTPS is provided by Tailscale Serve at `https://nasomv.tailc05f54.ts.net/` (see below); the plain HTTP LAN URL still works.

```bash
rsync -az --delete \
  --exclude '.git' --exclude '.venv' --exclude 'frontend/node_modules' \
  --exclude 'data' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude '.pytest_cache' --exclude 'backend/yoto_audio_manager.egg-info' \
  --exclude '.env' --exclude 'config/' \
  ./ dadisc01@nasomv:/home/dadisc01/yoto-audio-manager/

ssh dadisc01@nasomv 'cd /home/dadisc01/yoto-audio-manager && \
  [ -f config/.env ] || cp .env.example config/.env && \
  docker compose up -d --build'
```

**Never overwrite `config/.env` during deploy.** It contains `UI_PASSWORD`, `HELPER_BEARER_TOKEN`, `MCP_BEARER_TOKEN`.

## Required prod env

Served from `config/.env` (bind-mounted into the container so the UI can replace it atomically):

```env
APP_ENV=prod
ALLOW_ORIGINS=http://nasomv:8789,http://192.168.1.33:8789,https://nasomv.tailc05f54.ts.net
UI_PASSWORD=<strong-random>
MCP_BEARER_TOKEN=<strong-random>
HELPER_BEARER_TOKEN=<strong-random>
LOCAL_COMPUTE_ENABLED=false

# Host path mounted at /app/data (SQLite DB + audio + transcripts)
YOTO_DATA_DIR=/srv/dev-disk-by-uuid-4dcccb3a-e560-4c0f-8f7e-9aa204169738/storage/docker/yoto-audio-manager

# Yoto publishing (public client via browser-based PKCE flow; no secret)
YOTO_CLIENT_ID=<yoto-client-id>
# YOTO_CLIENT_SECRET is not used with public clients (leave unset/empty)
# PKCE callback — HTTPS URL registered in the Yoto dashboard (e.g. https://nasomv.tailc05f54.ts.net/auth/callback)
YOTO_REDIRECT_URI=<registered-callback-url>
YOTO_SCOPE=user:content:manage offline_access
```

## HTTPS via Tailscale Serve (iPhone-trusted)

The NAS already runs Tailscale and MagicDNS is enabled. Tailscale Serve issues a Let's Encrypt certificate for the `ts.net` hostname, so iOS trusts it without installing a CA profile. The iPhone must be connected to the same tailnet.

```bash
ssh dadisc01@nasomv
sudo tailscale serve --bg 8789
tailscale serve status
```

Result:

```text
https://nasomv.tailc05f54.ts.net/
|-- proxy http://127.0.0.1:8789
```

Open that URL on the iPhone while Tailscale is connected. To turn it off: `sudo tailscale serve --https=443 off` (or `sudo tailscale serve reset`). This exposes the app **only to your tailnet**, not the public internet. If you want public access later, use Funnel or a real domain + reverse proxy instead.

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

MCP endpoint: `https://nasomv.tailc05f54.ts.net/mcp/` (or `http://192.168.1.33:8789/mcp/` on LAN), Streamable HTTP, `Authorization: Bearer <MCP_BEARER_TOKEN>`.
Tools are read/analyze/staged-enqueue only; no silent Yoto publish/canon mutation.

The bearer token is **static and permanent** rather than short-lived (see `docs/mcp-static-token.md`). The token lives in `config/.env` on the NAS and is carried locally in `~/.config/opencode/yoto-mcp-token` (`{file:...}` substitution in the global OpenCode config). To rotate it: replace the token on the NAS and locally, restart the app, and confirm `opencode mcp list` still connects.
