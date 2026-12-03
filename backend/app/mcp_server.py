
import json

from fastmcp import FastMCP
from sqlmodel import Session, select

from app.config import settings
from app.db import engine
from app.models.job import Job
from app.models.take import Take
from app.models.transcript import TranscriptSegment
from app.services.jobs import enqueue_transcription, serialize_job
from app.services.story import (
    add_story_segment,
    create_episode,
    create_saga,
    delete_episode,
    list_canon_facts,
    list_episodes,
    list_sagas,
    list_story_segments,
    propose_canon_fact,
    serialize_canon_fact,
    update_episode,
)
from app.services.suggestions import create_suggestion, list_suggestions
from app.services.workers import list_workers
from app.services.scheduler import Scheduler, catalog, explain_action, normalize_schedule
from app.services.yoto import auth_status as yoto_auth_status_service
from app.services.yoto import get_access_token
from app.services.yoto import create_publication_plan, list_publications, serialize_publication
from app.models.schedule import Schedule, ScheduleRun
from app.services.yoto_client import YotoClient, YotoError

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


@mcp.tool
def create_saga_tool(title: str, description: str = "") -> dict:
    """Create a saga container. Non-destructive."""
    with Session(engine) as session:
        s = create_saga(session, title, description)
        return {"id": s.id, "title": s.title}


@mcp.tool
def list_sagas_tool() -> list[dict]:
    with Session(engine) as session:
        return [{"id": s.id, "title": s.title, "description": s.description, "status": s.status} for s in list_sagas(session)]


@mcp.tool
def create_episode_tool(saga_id: int, title: str, order_index: int = 0, summary: str = "") -> dict:
    with Session(engine) as session:
        e = create_episode(session, saga_id, title, order_index, summary)
        return {"id": e.id, "saga_id": e.saga_id, "title": e.title, "order_index": e.order_index}


@mcp.tool
def list_episodes_tool(saga_id: int) -> list[dict]:
    with Session(engine) as session:
        return [{"id": e.id, "saga_id": e.saga_id, "title": e.title, "order_index": e.order_index, "status": e.status} for e in list_episodes(session, saga_id)]


@mcp.tool
def update_episode_tool(episode_id: int, title: str | None = None, summary: str | None = None, status: str | None = None, order_index: int | None = None, saga_id: int | None = None) -> dict:
    """Rename/edit an episode (title, summary, status, order_index) or move it to another saga. Non-destructive."""
    with Session(engine) as session:
        e = update_episode(session, episode_id, title=title, summary=summary, status=status, order_index=order_index, saga_id=saga_id)
        return {"id": e.id, "saga_id": e.saga_id, "title": e.title, "order_index": e.order_index, "status": e.status, "summary": e.summary}


@mcp.tool
def delete_episode_tool(episode_id: int) -> dict:
    """Delete an episode and its segments. Saga-level canon facts are kept. Destructive — human should confirm first."""
    with Session(engine) as session:
        return delete_episode(session, episode_id)


@mcp.tool
def add_story_segment_tool(episode_id: int, text: str, take_id: int | None = None, transcript_segment_idx: int | None = None, order_index: int = 0, source: str = "ai_suggested", notes: str = "") -> dict:
    """Add a story segment; defaults to ai_suggested source for agent-created content."""
    with Session(engine) as session:
        seg = add_story_segment(session, episode_id, text, take_id, transcript_segment_idx, order_index, source, notes)
        return {"id": seg.id, "episode_id": seg.episode_id, "order_index": seg.order_index}


@mcp.tool
def list_story_segments_tool(episode_id: int) -> list[dict]:
    with Session(engine) as session:
        return [{"id": s.id, "episode_id": s.episode_id, "take_id": s.take_id, "transcript_segment_idx": s.transcript_segment_idx, "order_index": s.order_index, "text": s.text, "source": s.source} for s in list_story_segments(session, episode_id)]


@mcp.tool
def propose_canon_fact_tool(saga_id: int, title: str, fact: str, source: str = "mcp") -> dict:
    """Stage a canon fact as proposed; never silently accept."""
    with Session(engine) as session:
        c = propose_canon_fact(session, saga_id, title, fact, source=source)
        return {"id": c.id, "saga_id": c.saga_id, "status": c.status, "title": c.title}


@mcp.tool
def list_canon_facts_tool(saga_id: int, status: str = "") -> list[dict]:
    with Session(engine) as session:
        return [serialize_canon_fact(session, c) for c in list_canon_facts(session, saga_id, status=status or None)]


@mcp.tool
def yoto_auth_status() -> dict:
    """Read Yoto auth status. Never returns tokens."""
    with Session(engine) as session:
        return yoto_auth_status_service(session)


@mcp.tool
def stage_yoto_publication(title: str, take_ids: list[int], description: str = "") -> dict:
    """Stage a MYO card plan for human review. Does not approve or publish."""
    try:
        with Session(engine) as session:
            pub = create_publication_plan(session, title=title, take_ids=take_ids, description=description)
            return serialize_publication(pub)
    except YotoError as exc:
        return {"error": str(exc)}


@mcp.tool
def list_yoto_publications(limit: int = 50) -> list[dict]:
    with Session(engine) as session:
        return [serialize_publication(p) for p in list_publications(session, limit=min(limit, 200))]

@mcp.tool
def list_schedules(limit: int = 50) -> list[dict]:
    """List scheduled Yoto player control plans (read-only)."""
    with Session(engine) as session:
        rows = session.exec(select(Schedule).order_by(Schedule.updated_at.desc()).limit(min(limit, 200))).all()
        return [normalize_schedule(r) for r in rows]


@mcp.tool
def get_schedule(schedule_id: int) -> dict:
    with Session(engine) as session:
        row = session.get(Schedule, schedule_id)
        if not row:
            return {"error": "not_found"}
        return normalize_schedule(row)


@mcp.tool
def list_schedule_runs(schedule_id: int, limit: int = 20) -> list[dict]:
    """Recent run history for a schedule (read-only)."""
    with Session(engine) as session:
        rows = session.exec(
            select(ScheduleRun).where(ScheduleRun.schedule_id == schedule_id).order_by(ScheduleRun.ran_at.desc()).limit(min(limit, 100))
        ).all()
        return [
            {
                "id": r.id,
                "status": r.status,
                "ran_at": r.ran_at.isoformat(),
                "details": json.loads(r.details_json or "{}"),
            }
            for r in rows
        ]


@mcp.tool
def run_schedule_now(schedule_id: int) -> dict:
    """Run a schedule's actions immediately against its devices. Returns the run audit."""
    with Session(engine) as session:
        row = session.get(Schedule, schedule_id)
        if not row:
            return {"error": "not_found"}
        try:
            run = Scheduler(session).run_schedule(row)
            return {
                "id": run.id,
                "status": run.status,
                "ran_at": run.ran_at.isoformat(),
                "details": json.loads(run.details_json or "{}"),
            }
        except YotoError as exc:
            return {"error": str(exc)}


@mcp.tool
def schedule_devices() -> list[dict]:
    """Enumerate the Yoto devices in the user's family (requires family:devices:view)."""
    with Session(engine) as session:
        try:
            token = get_access_token(session, YotoClient())
            devices = YotoClient().list_devices(token)
        except YotoError as exc:
            return {"error": str(exc)}
        return [{"device_id": d.get("deviceId"), "name": d.get("name") or "", "online": d.get("online")} for d in devices]


@mcp.tool
def schedule_action_catalog() -> list[dict]:
    """List the unified action catalog (command + config actions) for schedules."""
    return list(catalog())
