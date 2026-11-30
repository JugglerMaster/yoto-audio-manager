from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlmodel import Session, select

from app.config import settings
from app.db import get_session
from app.models.take import Take
from app.services.importer import import_file, import_path

router = APIRouter(prefix="/api/takes", tags=["takes"])


@router.get("")
def list_takes(
    q: Optional[str] = Query(default=None, description="Search title/filename"),
    transcript_status: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    offset: int = 0,
    session: Session = Depends(get_session),
):
    stmt = select(Take)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Take.title.ilike(like)) | (Take.original_filename.ilike(like)))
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
