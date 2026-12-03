# Yoto Audio Manager

Local-first Yoto audio library, improv-story workspace, and MCP server. Designed for a LAN-hosted NAS as the source of truth, with opportunistic compute helpers (GPU rig / other PCs) for transcription and analysis work.

## Status

Implemented slices:
- FastAPI backend + SQLite/SQLModel
- Audio import (NAS-visible path or upload), SHA-256 fingerprinting with no silent skips, basic metadata
- Durable job queue with lease/heartbeat/progress logs/complete/fail
- Remote-helper-friendly audio download endpoint: `GET /api/jobs/{id}/audio?lease_token=...`
- Transcript storage (text + segments + FTS5 index) and take transcript endpoints
- React UI: tabbed Home (pending audio/workers/jobs), Transcripts (finished-only library with hoverable story rows, original recorded date, title/date sorting, and reader), Story-Canon, Playback, and Yoto workspace; multi-file upload, job queue with single and queue-all-pending transcription plus automatic recovery of orphaned running jobs, full transcript reader (text/timestamps/search/copy/download); paginated tables with 10/50/100 rows (10 default)
- `yoto-helper` worker: `--mock` or real `faster-whisper` (if installed)
- MCP Streamable HTTP server with read/analyze/staged-write tools
- Saga/episode/segment/canon workspace (rename/edit/delete an episode — segments cascade on delete, canon facts stay in the saga; move a story/episode between sagas) and staged suggestions
- Playback tab: per-saga library of canon facts (play the recording a fact sources) and stories with a queued 
  audio player (Play/Pause, +5s/+15s time-jumps, seek bar, keyboard shortcuts); `GET /api/takes/{take_id}/audio`
- Yoto MYO plan/auth/upload/transcode/create flow: agents stage only; UI approves and publishes
- Docker Compose deployment for NAS

## Key defaults

- **Browser LAN-facing deployment**; dev localhost still supported.
- **Import-first** for existing Apple Voice Memos; no native browser recording in v1.
- **NAS is always-on server** and will host MCP.
- **GPU rig is opportunistic** (sleep timer OK): MCP client + compute helper when awake.
- **Local NAS Whisper/transcription compute disabled by default** (`LOCAL_COMPUTE_ENABLED=false`).

## Dev quick start

### Backend
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env
PYTHONPATH=backend uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Docker (NAS / nasomv)

```bash
# config/.env (bind-mounted into the container so the UI can replace it atomically)
mkdir -p config && cp .env.example config/.env
# edit ALLOW_ORIGINS, tokens, YOTO_CLIENT_ID, etc.
docker compose up -d --build
```

App: `http://192.168.1.33:8789` on the LAN, or `https://nasomv.tailc05f54.ts.net` over Tailscale (iPhone-trusted HTTPS; see `DEPLOY.md`). On NAS, data persists on the media drive at `/srv/dev-disk-by-uuid-4dcccb3a-e560-4c0f-8f7e-9aa204169738/storage/docker/yoto-audio-manager`, mounted at `/app/data`; local dev still uses `./data`.

## Importing Voice Memos

- UI: import by NAS-visible path or upload a file.
- API: `POST /api/takes/import-path?path=/path/to/folder`
- Supported: `.m4a,.mp3,.wav,.aac,.flac,.ogg,.opus`
- Originals copied to `data/audio/` by default. Every uploaded file gets its own recording; byte-identical files reuse the stored audio and are marked `duplicate_of` instead of being silently dropped. A post-upload review panel lets you keep or delete each flagged copy; originals cannot be deleted there.

## Transcription flow

1. Enqueue: UI button or `POST /api/jobs/transcribe` with `{"take_ids":[1]}` (internal API name unchanged)
2. Helper claims job: `POST /api/jobs/claim`
3. Helper downloads audio: `GET /api/jobs/{id}/audio?lease_token=...`
4. Helper submits result: `POST /api/jobs/{id}/complete`
5. NAS stores transcript text/segments and updates FTS.

## Playback

A self-contained "Playback" tab lets you check stories audio-first, organized by story/canon:

- Saga selector (same pattern as the Story / Canon tab).
- Canon facts for the saga (saga-level, read-only besides the play button): clicking a fact with a source recording plays that recording.
- Stories (episodes) as cards with their recordings, sorted by `order_index`, and a **Play story** button that plays the story's recordings in order (one `<audio>` queue). Recordings are linked directly to the story (independent of segments) via `GET/POST/DELETE /api/story/episodes/{episode_id}/recordings`; a card also lists which recordings are not yet linked and offers a select to add one.
- The player has Play/Pause, **+5s** and **+15s** time-jumps (not playback-speed changes), a seek bar, time display, and keyboard shortcuts (space / arrows).
- Audio is served via `GET /api/takes/{take_id}/audio` (same header-token pattern as the rest of the UI) and loaded into an `<audio>` element via blob URLs, so tokens never end up in URLs.

### Helper

```bash
cd helper
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
# mock mode
yoto-helper --nas-url http://192.168.1.33:8789 --token $HELPER_BEARER_TOKEN --mock
# real mode (install faster-whisper in env first)
yoto-helper --nas-url http://192.168.1.33:8789 --token $HELPER_BEARER_TOKEN
```

## Yoto publishing workflow

1. Configure a **public client** via browser-based PKCE — this app uses no secret (public client; the dashboard shows Client Secret as “not in use with public clients”). Add `YOTO_CLIENT_ID` and `YOTO_REDIRECT_URI` — the Yoto tab's **Yoto configuration** panel writes the server-side env file in place (`frontend/src/App.tsx` talks to `/api/setup/env-file`); the running server (and its MCP tools) pick up the new values immediately — no restart needed. Required scopes in the dashboard: `user:content:manage` and `offline_access` (`family:library:view`, `user:content:view` and `user:icons:manage` are auto-included). See `.env.example`.
   - The callback URL in `YOTO_REDIRECT_URI` must be an HTTPS URL that is registered in the Yoto dashboard's allowed-callback list. Example: `https://nasomv.tailc05f54.ts.net/auth/callback`.
2. In the UI, click **Start Yoto login** — the browser redirects to Yoto and back to `/auth/callback`. Alternatively paste a refresh token in the Yoto tab.
3. Stage a MYO plan from one or more recording IDs (UI button or MCP `stage_yoto_publication`).
4. A human approves the plan in the UI.
5. The UI publishes: request upload URL, upload original audio, poll transcode, create content card.

Yoto tokens are stored in the local SQLite database; keep the data volume private. MCP tools can stage plans but **cannot** approve or publish. Tests use `httpx.MockTransport` and never contact Yoto.

## Security notes

- Do not expose publicly. For LAN, set strong `UI_PASSWORD`, `MCP_BEARER_TOKEN`, `HELPER_BEARER_TOKEN`.
- Use the Tailscale Serve HTTPS URL for iPhone/remote clients; keep plain HTTP for trusted wired LAN only.
- Helper auth is dev-permissive if token is unset/default; set `HELPER_BEARER_TOKEN` in deployment.
- Yoto API calls should be mocked in tests; never hit live Yoto in CI/tests.

## Next slices

- Optional NAS-local Whisper profile (disabled by default)
- Broader job cancellation and progress alerting
- Public-domain reverse proxy only if remote access outside Tailscale is needed
