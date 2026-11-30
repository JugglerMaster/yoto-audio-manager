from typing import Optional

from fastmcp import FastMCP
from sqlmodel import Session, select

from app.config import settings
from app.db import engine
from app.models.job import Job
from app.models.take import Take
from app.models.transcript import TranscriptSegment
from app.services.jobs import enqueue_transcription, serialize_job
from app.services.suggestions import create_suggestion, list_suggestions
from app.services.workers import list_workers


mcp = FastMCP("Yoto Audio Manager", instructions="Read/analyze/stage tools for Yoto audio library. Do not silently publish to Yoto.")


@mcp.tool
def health() -> dict:
    return {"ok": True, "env": settings.app_env, "local_compute_enabled": settings.local_compute_enabled}


@mcp.tool
def list_takes(q: str = "", transcript_status: str = "", limit: int = 50) -> list[dict]:
    with Session(engine) as session:
        stmt = select(Take).order_by(Take.imported_at.desc()).limit(min(limit, 200))
        if q:
            like = f"%{q}%"
            stmt = stmt.where((Take.title.ilike(like)) | (Take.original_filename.ilike(like)) | (Take.transcript_text.ilike(like)))
        if transcript_status:
            stmt = stmt.where(Take.transcript_status == transcript_status)
        takes = session.exec(stmt).all()
        return [{
            "id": t.id, "title": t.title, "original_filename": t.original_filename,
            "duration_seconds": t.duration_seconds, "recorded_at": t.recorded_at.isoformat() if t.recorded_at else None,
            "transcript_status": t.transcript_status, "transcript_model": t.transcript_model,
        } for t in takes]


@mcp.tool
def get_take(take_id: int) -> dict:
    with Session(engine) as session:
        take = session.get(Take, take_id)
        if not take:
            return {"error": "not_found"}
        segs = session.exec(select(TranscriptSegment).where(TranscriptSegment.take_id == take_id).order_by(TranscriptSegment.idx.asc())).all()
        return {
            "id": take.id, "title": take.title, "original_filename": take.original_filename,
            "source_path": take.source_path, "duration_seconds": take.duration_seconds,
            "transcript_status": take.transcript_status, "transcript_text": take.transcript_text,
            "transcript_language": take.transcript_language, "transcript_model": take.transcript_model,
            "transcript_error": take.transcript_error,
            "segments": [{"idx": s.idx, "start": s.start_seconds, "end": s.end_seconds, "text": s.text} for s in segs],
        }


@mcp.tool
def search_transcripts(query: str, limit: int = 20) -> list[dict]:
    with Session(engine) as session:
        like = f"%{query}%"
        stmt = select(Take).where(Take.transcript_text.ilike(like)).order_by(Take.imported_at.desc()).limit(min(limit, 100))
        takes = session.exec(stmt).all()
        out = []
        for t in takes:
            text = t.transcript_text or ""
            idx = text.lower().find(query.lower())
            snippet = text[max(0, idx - 80): idx + 180] if idx >= 0 else text[:200]
            out.append({"take_id": t.id, "title": t.title, "snippet": snippet, "transcript_status": t.transcript_status})
        return out


@mcp.tool
def list_jobs(status: str = "", limit: int = 50) -> list[dict]:
    with Session(engine) as session:
        stmt = select(Job).order_by(Job.created_at.desc()).limit(min(limit, 200))
        if status:
            stmt = stmt.where(Job.status == status)
        return [serialize_job(j) for j in session.exec(stmt).all()]


@mcp.tool
def enqueue_transcription_job(take_ids: list[int], profile: str = "draft-int8-cpu", force: bool = False) -> dict:
    """Stage transcription jobs. Does not modify canon/story content."""
    with Session(engine) as session:
        jobs = [serialize_job(enqueue_transcription(session, tid, profile=profile, force=force)) for tid in take_ids]
        return {"jobs": jobs, "count": len(jobs)}


@mcp.tool
def list_workers_tool() -> list[dict]:
    with Session(engine) as session:
        return list_workers(session)


def mcp_http_app():
    # FastMCP 4.x: http_app() returns ASGI app
    return mcp.http_app(path="/")


@mcp.tool
def propose_suggestion(kind: str, title: str, body: str, take_id: int | None = None) -> dict:
    """Create a staged suggestion for human review. Never applies/publishes automatically."""
    with Session(engine) as session:
        s = create_suggestion(session, kind=kind, title=title, body=body, take_id=take_id, source="mcp")
        return {"id": s.id, "kind": s.kind, "status": s.status, "title": s.title, "take_id": s.take_id}


@mcp.tool
def list_suggestions_tool(status: str = "", limit: int = 50) -> list[dict]:
    with Session(engine) as session:
        items = list_suggestions(session, status=status or None, limit=min(limit, 200))
        return [{"id": i.id, "kind": i.kind, "status": i.status, "title": i.title, "body": i.body, "take_id": i.take_id, "source": i.source, "created_at": i.created_at.isoformat()} for i in items]
