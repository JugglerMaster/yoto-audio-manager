import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from app.api.jobs import router as jobs_router
from app.api.schedules import router as schedules_router
from app.api.setup import router as setup_router
from app.api.story import router as story_router
from app.api.suggestions import router as suggestions_router
from app.api.takes import router as takes_router
from app.api.workers import router as workers_router
from app.api.yoto import router as yoto_router
from app.auth import require_mcp_auth
from app.config import settings
from app.db import get_session, init_db
from app.mcp_server import mcp_http_app
from app.services.yoto import complete_pkce_auth
from app.services.yoto_client import YotoError

mcp_app = mcp_http_app()


async def _scheduler_loop() -> None:
    from app.db import engine
    from app.services.scheduler import Scheduler
    from sqlmodel import Session

    while True:
        try:
            with Session(engine) as session:
                Scheduler(session).fire_due_schedules()
        except Exception:
            pass  # never block the app or the scheduler loop
        await asyncio.sleep(30)

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = asyncio.create_task(_scheduler_loop())
    async with mcp_app.lifespan(_):
        yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Yoto Audio Manager", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(takes_router)
app.include_router(jobs_router)
app.include_router(workers_router)
app.include_router(suggestions_router)
app.include_router(story_router)
app.include_router(yoto_router)
app.include_router(setup_router)
app.include_router(schedules_router)

# MCP Streamable HTTP endpoint (FastMCP). Bearer auth required outside dev.

@app.middleware("http")
async def mcp_auth_middleware(request, call_next):
    if request.url.path.startswith("/mcp"):
        try:
            require_mcp_auth(request.headers.get("authorization"))
        except Exception as e:
            from fastapi.responses import JSONResponse
            status = getattr(e, "status_code", 401)
            return JSONResponse({"detail": getattr(e, "detail", "Unauthorized")}, status_code=status)
    return await call_next(request)

app.mount("/mcp", mcp_app)


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "env": settings.app_env,
        "local_compute_enabled": settings.local_compute_enabled,
    }


@app.get("/auth/callback")
def pkce_callback(code: str | None = None, state: str | None = None, session: Session = Depends(get_session)):
    """Public route: completes the Yoto PKCE flow by exchanging the code, then
    redirects the browser back to the app. No UI auth required — the browser
    arrives via the Yoto redirect, not a normal app navigation."""
    from urllib.parse import quote

    if not code or not state:
        return RedirectResponse(url="/?yoto_login=error&reason=missing-code", status_code=303)
    try:
        complete_pkce_auth(session, code=code, state=state)
    except YotoError as exc:
        return RedirectResponse(url=f"/?yoto_login=error&reason={quote(str(exc)[:120])}", status_code=303)
    return RedirectResponse(url="/?yoto_login=success", status_code=303)


static_dir = Path(__file__).resolve().parents[1] / "static"
if static_dir.exists():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        if full_path.startswith("api"):
            return {"detail": "Not Found"}
        index = static_dir / "index.html"
        if index.exists():
            return FileResponse(index)
        return {"detail": "Frontend not built"}
