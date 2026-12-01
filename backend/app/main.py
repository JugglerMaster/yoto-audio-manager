from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.jobs import router as jobs_router
from app.api.story import router as story_router
from app.api.suggestions import router as suggestions_router
from app.api.setup import router as setup_router
from app.api.takes import router as takes_router
from app.api.workers import router as workers_router
from app.api.yoto import router as yoto_router
from app.auth import require_mcp_auth
from app.config import settings
from app.db import init_db
from app.mcp_server import mcp_http_app


mcp_app = mcp_http_app()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    async with mcp_app.lifespan(_):
        yield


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
