from typing import Optional

from sqlmodel import Session, select

from app.models.suggestion import Suggestion, utcnow


def create_suggestion(session: Session, *, kind: str, title: str, body: str, take_id: Optional[int] = None, source: str = "mcp") -> Suggestion:
    s = Suggestion(kind=kind, title=title, body=body, take_id=take_id, source=source)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def list_suggestions(session: Session, status: Optional[str] = None, limit: int = 100) -> list[Suggestion]:
    stmt = select(Suggestion).order_by(Suggestion.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Suggestion.status == status)
    return session.exec(stmt).all()


def set_suggestion_status(session: Session, suggestion_id: int, status: str) -> Suggestion:
    s = session.get(Suggestion, suggestion_id)
    if not s:
        raise ValueError("Suggestion not found")
    s.status = status
    s.updated_at = utcnow()
    session.add(s)
    session.commit()
    session.refresh(s)
    return s
