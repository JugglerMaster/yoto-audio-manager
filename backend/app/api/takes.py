from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlmodel import Session, select

from sqlalchemy import text
from app.config import settings
from app.db import get_session
from app.models.take import Take
from app.models.transcript import TranscriptSegment
from app.services.importer import import_file, import_path
from app.services.jobs import enqueue_transcription, serialize_job
from app.models.job import Job

router = APIRouter(prefix="/api/takes", tags=["takes"])


@router.get("")
def list_takes(
    q: Optional[str] = Query(default=None, description="Search title/filename/transcript"),
    transcript_status: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    offset: int = 0,
    session: Session = Depends(get_session),
):
    stmt = select(Take)
    if q:
        like = f"%{q}%"
        fts_ids = []
        try:
            rows = session.exec(text("SELECT take_id FROM take_transcript_fts WHERE take_transcript_fts MATCH :q LIMIT 500"), params={"q": q}).all()
            fts_ids = [int(r[0]) for r in rows]
        except Exception:
            fts_ids = []
        cond = (Take.title.ilike(like)) | (Take.original_filename.ilike(like)) | (Take.transcript_text.ilike(like))
        if fts_ids:
            cond = cond | Take.id.in_(fts_ids)
        stmt = stmt.where(cond)
    if transcript_status:
        stmt = stmt.where(Take.transcript_status == transcript_status)
    stmt = stmt.order_by(Take.recorded_at.desc().nullslast(), Take.imported_at.desc()).offset(offset).limit(limit)
    return session.exec(stmt).all()


@router.get("/{take_id}")
def get_take(take_id: int, session: Session = Depends(get_session)):
    take = session.get(Take, take_id)
    if not take:
        raise HTTPException(status_code=404, detail="Take not found")
    return take


@router.post("/upload")
async def upload_take(file: UploadFile = File(...), session: Session = Depends(get_session)):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    tmp = settings.data_dir / "tmp" / file.filename
    tmp.parent.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    tmp.write_bytes(content)
    try:
        take, created = import_file(session, tmp, copy=True)
    finally:
        tmp.unlink(missing_ok=True)
    return {"take": take, "created": created}


@router.post("/import-path")
def import_local_path(
    path: str,
    recursive: bool = True,
    copy: bool = True,
    session: Session = Depends(get_session),
):
    p = Path(path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"Path not found: {path}")
    return import_path(session, p, recursive=recursive, copy=copy)


@router.get("/{take_id}/transcript")
def get_transcript(take_id: int, session: Session = Depends(get_session)):
    take = session.get(Take, take_id)
    if not take:
        raise HTTPException(status_code=404, detail="Take not found")
    segments = session.exec(select(TranscriptSegment).where(TranscriptSegment.take_id == take_id).order_by(TranscriptSegment.idx.asc())).all()
    return {
        "take_id": take.id,
        "status": take.transcript_status,
        "text": take.transcript_text,
        "language": take.transcript_language,
        "model": take.transcript_model,
        "error": take.transcript_error,
        "segments": [
            {"idx": s.idx, "start": s.start_seconds, "end": s.end_seconds, "text": s.text}
            for s in segments
        ],
    }


@router.post("/{take_id}/transcribe")
def transcribe_take(take_id: int, profile: str = "draft-int8-cpu", force: bool = False, session: Session = Depends(get_session)):
    job = enqueue_transcription(session, take_id, profile=profile, force=force)
    return {"job": serialize_job(job)}


@router.get("/{take_id}/jobs")
def take_jobs(take_id: int, session: Session = Depends(get_session)):
    jobs = session.exec(select(Job).where(Job.take_id == take_id).order_by(Job.created_at.desc())).all()
    return [serialize_job(j) for j in jobs]
