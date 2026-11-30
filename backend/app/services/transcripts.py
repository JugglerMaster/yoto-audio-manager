import json
from typing import Optional

from sqlalchemy import text
from sqlmodel import Session, select

from app.models.take import Take
from app.models.transcript import TranscriptSegment


def _fts_available(session: Session) -> bool:
    try:
        session.exec(text("SELECT 1 FROM take_transcript_fts LIMIT 1"))
        return True
    except Exception:
        return False


def upsert_take_fts(session: Session, take: Take) -> None:
    if not take.id or not _fts_available(session):
        return
    session.exec(text("DELETE FROM take_transcript_fts WHERE take_id = :id"), params={"id": str(take.id)})
    text_value = (take.transcript_text or "").strip()
    if text_value:
        session.exec(
            text("INSERT INTO take_transcript_fts(take_id, title, transcript_text) VALUES (:id, :title, :txt)"),
            params={"id": str(take.id), "title": take.title, "txt": text_value},
        )


def replace_segments(session: Session, take_id: int, job_id: Optional[int], segments: list[dict]) -> None:
    existing = session.exec(select(TranscriptSegment).where(TranscriptSegment.take_id == take_id)).all()
    for seg in existing:
        session.delete(seg)
    for i, seg in enumerate(segments):
        text_value = (seg.get("text") or "").strip()
        if not text_value:
            continue
        session.add(TranscriptSegment(
            take_id=take_id,
            job_id=job_id,
            idx=i,
            start_seconds=seg.get("start"),
            end_seconds=seg.get("end"),
            text=text_value,
        ))


def apply_transcript_result(session: Session, take: Take, job_id: int, result: dict) -> None:
    segments = result.get("segments") or []
    take.transcript_text = (result.get("text") or "").strip() or None
    take.transcript_segments_json = json.dumps(segments, ensure_ascii=False)
    take.transcript_language = result.get("language")
    take.transcript_model = result.get("model")
    take.transcript_status = "done"
    take.transcript_error = None
    replace_segments(session, take.id, job_id, segments)
    session.add(take)
    session.flush()
    upsert_take_fts(session, take)
