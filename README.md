# Yoto Audio Manager

Local-first Yoto audio library, improv-story workspace, and MCP server. Designed for a LAN-hosted NAS as the source of truth, with opportunistic compute helpers (GPU rig / other PCs) for transcription and analysis work.

## Current status

Scaffolded with an initial **import-first library slice**:

- FastAPI backend + SQLite/SQLModel
- Take import by NAS-visible path or file upload
- SHA-256 dedupe, basic metadata (duration, recorded-at guess from Voice Memos filename)
- React/Vite frontend for search and import
- Helper CLI scaffold (job protocol not implemented yet)

## Key defaults/decisions

- **Browser is LAN-facing**, not localhost-only in deployment. Localhost dev is still supported.
- **Import-first** for existing Apple Voice Memos; no native browser recording in v1.
- **NAS is the always-on server** and will host MCP.
- **GPU rig is opportunistic** (sleep timer OK): MCP client + compute helper when awake.
- **Local NAS Whisper/transcription compute is disabled by default** (`LOCAL_COMPUTE_ENABLED=false`). The Atom should not do heavy transcription initially.

## Quick start (dev)

### Backend

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL (default `http://localhost:5173`). It proxies `/api` to the backend.

## Importing existing Voice Memos

- Use **Import local folder/file path** with a path visible to the NAS/server process.
- Supported: `.m4a`, `.mp3`, `.wav`, `.aac`, `.flac`, `.ogg`, `.opus`.
- Originals are copied into `data/audio/` by default and deduped by SHA-256.
- `transcript_status` starts as `pending`; transcription jobs/workers are next implementation steps.

## Planned next slices

1. Durable job queue + helper lease/heartbeat/result protocol
2. Whisper transcription worker profiles (remote helpers first; NAS local compute optional later)
3. Transcript editor + FTS search
4. Saga/episode/segment/fact story workspace
5. MCP server (Streamable HTTP) with read/analyze/staged-write tools
6. Yoto OAuth + upload/transcode/publish

## Notes

- Do not expose to the internet. For LAN use, set strong `UI_PASSWORD`, `MCP_BEARER_TOKEN`, and `HELPER_BEARER_TOKEN`; add TLS/reverse proxy before real LAN password use.
- Yoto API calls should be mocked in tests; never hit live Yoto in CI/tests.
