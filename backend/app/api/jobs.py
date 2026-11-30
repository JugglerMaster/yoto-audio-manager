from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.auth import require_ui_auth
from app.config import settings
from app.db import get_session
from app.models.job import Job
from app.services.jobs import cancel_job, claim_job, complete_job, enqueue_transcription, fail_job, heartbeat_job, requeue_job, serialize_job, update_job_progress

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class EnqueueTranscriptionRequest(BaseModel):
    take_ids: list[int] = Field(min_length=1)
    profile: str = "draft-int8-cpu"
    force: bool = False


class ClaimRequest(BaseModel):
    worker_id: str
    job_types: list[str] = Field(default_factory=lambda: ["transcribe"])
    lease_seconds: int = Field(default=300, ge=30, le=3600)
    capabilities: dict | None = None


class HeartbeatRequest(BaseModel):
    lease_token: str
    lease_seconds: int = Field(default=300, ge=30, le=3600)


class ProgressRequest(BaseModel):
    lease_token: str
    progress: float = Field(ge=0, le=100, description="Best-effort completion percentage")
    message: str = ""
    level: str = "info"


class CompleteRequest(BaseModel):
    lease_token: str
    result: dict


class FailRequest(BaseModel):
    lease_token: str
    error: str
    retryable: bool = True


def require_helper_auth(authorization: Optional[str] = Header(default=None)):
    token = settings.helper_bearer_token
    if not token or token == "change-me-helper":
        if settings.app_env == "dev":
            return
        raise HTTPException(status_code=401, detail="HELPER_BEARER_TOKEN must be configured outside dev")
    if authorization != f"Bearer {token}":
        raise HTTPException(status_code=401, detail="Invalid helper token")


@router.get("")
def list_jobs(
    status: Optional[str] = None,
    type: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    session: Session = Depends(get_session),
    _ui: None = Depends(require_ui_auth),
):
    stmt = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Job.status == status)
    if type:
        stmt = stmt.where(Job.type == type)
    jobs = session.exec(stmt).all()
    return [serialize_job(j) for j in jobs]


@router.post("/transcribe")
def enqueue_transcriptions(req: EnqueueTranscriptionRequest, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    jobs = [serialize_job(enqueue_transcription(session, take_id, profile=req.profile, force=req.force)) for take_id in req.take_ids]
    return {"jobs": jobs, "count": len(jobs)}


@router.post("/claim")
def claim(req: ClaimRequest, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    job = claim_job(session, worker_id=req.worker_id, job_types=req.job_types, lease_seconds=req.lease_seconds, capabilities=req.capabilities)
    return {"job": job}


@router.post("/{job_id}/heartbeat")
def heartbeat(job_id: int, req: HeartbeatRequest, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    try:
        return heartbeat_job(session, job_id, lease_token=req.lease_token, lease_seconds=req.lease_seconds)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{job_id}/progress")
def progress(job_id: int, req: ProgressRequest, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    try:
        return update_job_progress(
            session,
            job_id,
            lease_token=req.lease_token,
            progress=req.progress,
            message=req.message,
            level=req.level,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{job_id}/complete")
def complete(job_id: int, req: CompleteRequest, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    try:
        return complete_job(session, job_id, lease_token=req.lease_token, result=req.result)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{job_id}/fail")
def fail(job_id: int, req: FailRequest, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    try:
        return fail_job(session, job_id, lease_token=req.lease_token, error=req.error, retryable=req.retryable)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{job_id}/requeue")
def requeue(job_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return requeue_job(session, job_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{job_id}/cancel")
def cancel(job_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return cancel_job(session, job_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

from fastapi.responses import FileResponse
from pathlib import Path


@router.get("/{job_id}/audio")
def job_audio(job_id: int, lease_token: str, session: Session = Depends(get_session), _: None = Depends(require_helper_auth)):
    job = session.get(Job, job_id)
    if not job or job.lease_token != lease_token or job.status not in ["leased", "running"]:
        raise HTTPException(status_code=409, detail="Invalid job lease")
    payload = serialize_job(job).get("payload") or {}
    audio_path = payload.get("audio_path")
    if not audio_path:
        raise HTTPException(status_code=404, detail="Job has no audio_path")
    p = Path(audio_path)
    if not p.is_absolute():
        # resolve relative to app working dir
        p = (Path.cwd() / p).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"Audio not found: {p}")
    return FileResponse(p, filename=p.name)
