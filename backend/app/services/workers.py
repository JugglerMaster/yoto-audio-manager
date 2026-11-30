import json
from datetime import timedelta
from typing import Any, Optional

from sqlmodel import Session, select

from app.models.job import utcnow
from app.models.worker import Worker


def _dumps(v: Any) -> str:
    return json.dumps(v, separators=(",", ":"), sort_keys=True)


def _loads(v: Optional[str]) -> Any:
    if not v:
        return {}
    return json.loads(v)


def register_worker(session: Session, worker_id: str, capabilities: Optional[dict] = None, job_id: Optional[int] = None, commit: bool = True) -> Worker:
    now = utcnow()
    worker = session.get(Worker, worker_id)
    if not worker:
        worker = Worker(id=worker_id, created_at=now)
    worker.status = "online"
    worker.last_seen_at = now
    worker.updated_at = now
    if capabilities is not None:
        worker.capabilities_json = _dumps(capabilities)
    if job_id is not None:
        worker.last_job_id = job_id
    session.add(worker)
    if commit:
        session.commit()
        session.refresh(worker)
    return worker


def mark_stale_offline(session: Session, stale_after_seconds: int = 120) -> int:
    cutoff = utcnow() - timedelta(seconds=stale_after_seconds)
    workers = session.exec(select(Worker).where(Worker.status == "online", Worker.last_seen_at < cutoff)).all()
    for w in workers:
        w.status = "offline"
        w.updated_at = utcnow()
        session.add(w)
    if workers:
        session.commit()
    return len(workers)


def list_workers(session: Session) -> list[dict]:
    mark_stale_offline(session)
    workers = session.exec(select(Worker).order_by(Worker.last_seen_at.desc())).all()
    return [
        {
            "id": w.id,
            "status": w.status,
            "capabilities": _loads(w.capabilities_json),
            "last_seen_at": w.last_seen_at.isoformat() if w.last_seen_at else None,
            "last_job_id": w.last_job_id,
        }
        for w in workers
    ]
