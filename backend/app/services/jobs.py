import json
import secrets
from datetime import timedelta
from typing import Any, Optional

from sqlmodel import Session, select

from app.models.job import Job, utcnow
from app.models.take import Take
from app.services.transcripts import apply_transcript_result
from app.services.workers import register_worker


def _dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def _loads(value: Optional[str]) -> Any:
    if not value:
        return None
    return json.loads(value)


def _append_log(job: Job, message: str, level: str = "info", progress: Optional[float] = None) -> None:
    logs = _loads(job.logs_json)
    if not isinstance(logs, list):
        logs = []
    logs.append({
        "at": utcnow().isoformat(),
        "level": level,
        "message": message,
        "progress": job.progress if progress is None else progress,
    })
    job.logs_json = _dumps(logs[-200:])


def enqueue_transcription(session: Session, take_id: int, profile: str = "draft-int8-cpu", force: bool = False) -> Job:
    take = session.get(Take, take_id)
    if not take:
        raise ValueError(f"Take {take_id} not found")

    if not force:
        existing = session.exec(
            select(Job)
            .where(Job.type == "transcribe", Job.take_id == take_id, Job.status.in_(["pending", "leased", "running"]))
            .order_by(Job.id.desc())
        ).first()
        if existing:
            return existing

    job = Job(
        type="transcribe",
        status="pending",
        take_id=take_id,
        payload_json=_dumps({"profile": profile, "audio_path": take.source_path, "sha256": take.sha256}),
    )
    take.transcript_status = "queued"
    take.transcript_error = None
    session.add(job)
    session.add(take)
    session.commit()
    session.refresh(job)
    return job


def requeue_expired_leases(session: Session) -> int:
    now = utcnow()
    jobs = session.exec(
        select(Job).where(Job.status.in_(["leased", "running"]), Job.lease_expires_at < now)
    ).all()
    count = 0
    for job in jobs:
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.error = job.error or "Lease expired and max attempts reached"
            job.finished_at = now
            if job.take_id:
                take = session.get(Take, job.take_id)
                if take:
                    take.transcript_status = "failed"
                    take.transcript_error = job.error
                    session.add(take)
        else:
            job.status = "pending"
            job.worker_id = None
            job.lease_token = None
            job.lease_expires_at = None
            job.heartbeat_at = None
            if job.take_id:
                take = session.get(Take, job.take_id)
                if take:
                    take.transcript_status = "queued"
                    session.add(take)
        job.updated_at = now
        session.add(job)
        count += 1
    if count:
        session.commit()
    return count


def claim_job(session: Session, worker_id: str, job_types: list[str], lease_seconds: int = 300, capabilities: Optional[dict] = None) -> Optional[dict]:
    requeue_expired_leases(session)
    register_worker(session, worker_id, capabilities=capabilities)
    now = utcnow()
    stmt = (
        select(Job)
        .where(Job.status == "pending", Job.type.in_(job_types))
        .order_by(Job.created_at.asc(), Job.id.asc())
    )
    job = session.exec(stmt).first()
    if not job:
        return None
    if job.attempts >= job.max_attempts:
        job.status = "failed"
        job.error = job.error or "Max attempts reached"
        job.finished_at = now
        session.add(job)
        session.commit()
        return None

    job.status = "leased"
    job.worker_id = worker_id
    job.lease_token = secrets.token_urlsafe(24)
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.heartbeat_at = now
    job.attempts += 1
    job.started_at = job.started_at or now
    job.progress = 0.0
    _append_log(job, f"leased to {worker_id}")
    job.updated_at = now
    if job.take_id:
        take = session.get(Take, job.take_id)
        if take:
            take.transcript_status = "running"
            take.transcript_error = None
            session.add(take)
    register_worker(session, worker_id, capabilities=capabilities, job_id=job.id, commit=False)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job, include_token=True)


def heartbeat_job(session: Session, job_id: int, lease_token: str, lease_seconds: int = 300) -> dict:
    job = session.get(Job, job_id)
    if not job or job.lease_token != lease_token or job.status not in ["leased", "running"]:
        raise ValueError("Invalid job lease")
    now = utcnow()
    job.status = "running"
    job.heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.updated_at = now
    if job.worker_id:
        register_worker(session, job.worker_id, job_id=job.id, commit=False)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job, include_token=True)


def complete_job(session: Session, job_id: int, lease_token: str, result: dict) -> dict:
    job = session.get(Job, job_id)
    if not job or job.lease_token != lease_token or job.status not in ["leased", "running"]:
        raise ValueError("Invalid job lease")
    now = utcnow()
    job.status = "succeeded"
    job.result_json = _dumps(result)
    job.error = None
    job.progress = 100.0
    _append_log(job, "completed", progress=100.0)
    job.finished_at = now
    job.updated_at = now
    job.lease_expires_at = None
    if job.take_id:
        take = session.get(Take, job.take_id)
        if take:
            apply_transcript_result(session, take, job.id, result)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


def fail_job(session: Session, job_id: int, lease_token: str, error: str, retryable: bool = True) -> dict:
    job = session.get(Job, job_id)
    if not job or job.lease_token != lease_token or job.status not in ["leased", "running"]:
        raise ValueError("Invalid job lease")
    now = utcnow()
    job.error = error
    _append_log(job, error, level="error")
    job.updated_at = now
    job.lease_expires_at = None
    job.lease_token = None
    if retryable and job.attempts < job.max_attempts:
        job.status = "pending"
        job.worker_id = None
        if job.take_id:
            take = session.get(Take, job.take_id)
            if take:
                take.transcript_status = "queued"
                take.transcript_error = error
                session.add(take)
    else:
        job.status = "failed"
        job.finished_at = now
        if job.take_id:
            take = session.get(Take, job.take_id)
            if take:
                take.transcript_status = "failed"
                take.transcript_error = error
                session.add(take)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


def requeue_job(session: Session, job_id: int) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise ValueError("Job not found")
    now = utcnow()
    job.status = "pending"
    job.worker_id = None
    job.lease_token = None
    job.lease_expires_at = None
    job.heartbeat_at = None
    job.error = None
    job.progress = 0.0
    _append_log(job, "requeued", progress=0.0)
    job.finished_at = None
    job.updated_at = now
    if job.take_id:
        take = session.get(Take, job.take_id)
        if take:
            take.transcript_status = "queued"
            take.transcript_error = None
            session.add(take)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


def cancel_job(session: Session, job_id: int) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise ValueError("Job not found")
    now = utcnow()
    job.status = "cancelled"
    _append_log(job, "cancelled", level="warning")
    job.finished_at = now
    job.updated_at = now
    job.lease_expires_at = None
    job.lease_token = None
    if job.take_id:
        take = session.get(Take, job.take_id)
        if take and take.transcript_status in ["queued", "running"]:
            take.transcript_status = "pending"
            take.transcript_error = "Cancelled"
            session.add(take)
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


def update_job_progress(
    session: Session,
    job_id: int,
    lease_token: str,
    progress: float,
    message: str = "",
    level: str = "info",
) -> dict:
    job = session.get(Job, job_id)
    if not job or job.lease_token != lease_token or job.status not in ["leased", "running"]:
        raise ValueError("Invalid job lease")
    try:
        value = float(progress)
    except (TypeError, ValueError) as exc:
        raise ValueError("progress must be a number") from exc
    value = max(0.0, min(100.0, value))
    job.progress = value
    _append_log(job, message or f"progress {value:.0f}%", level=level, progress=value)
    job.updated_at = utcnow()
    session.add(job)
    session.commit()
    session.refresh(job)
    return serialize_job(job)


def serialize_job(job: Job, include_token: bool = False) -> dict:
    data = {
        "id": job.id,
        "type": job.type,
        "status": job.status,
        "take_id": job.take_id,
        "payload": _loads(job.payload_json),
        "result": _loads(job.result_json),
        "error": job.error,
        "worker_id": job.worker_id,
        "lease_expires_at": job.lease_expires_at.isoformat() if job.lease_expires_at else None,
        "heartbeat_at": job.heartbeat_at.isoformat() if job.heartbeat_at else None,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "progress": job.progress,
        "logs": _loads(job.logs_json) or [],
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
    if include_token:
        data["lease_token"] = job.lease_token
    return data
