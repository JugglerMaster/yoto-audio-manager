from typing import Optional

from sqlmodel import Session, select

from app.models.story import CanonFact, Episode, Saga, StorySegment, utcnow
from app.models.suggestion import Suggestion


def create_saga(session: Session, title: str, description: str = "") -> Saga:
    s = Saga(title=title, description=description)
    session.add(s); session.commit(); session.refresh(s); return s


def list_sagas(session: Session) -> list[Saga]:
    return session.exec(select(Saga).order_by(Saga.created_at.desc())).all()


def create_episode(session: Session, saga_id: int, title: str, order_index: int = 0, summary: str = "") -> Episode:
    if not session.get(Saga, saga_id):
        raise ValueError("Saga not found")
    e = Episode(saga_id=saga_id, title=title, order_index=order_index, summary=summary)
    session.add(e); session.commit(); session.refresh(e); return e


def list_episodes(session: Session, saga_id: int) -> list[Episode]:
    return session.exec(select(Episode).where(Episode.saga_id == saga_id).order_by(Episode.order_index.asc(), Episode.id.asc())).all()


def add_story_segment(session: Session, episode_id: int, text: str, take_id: Optional[int] = None, transcript_segment_idx: Optional[int] = None, order_index: int = 0, source: str = "manual", notes: str = "") -> StorySegment:
    if not session.get(Episode, episode_id):
        raise ValueError("Episode not found")
    seg = StorySegment(episode_id=episode_id, take_id=take_id, transcript_segment_idx=transcript_segment_idx, order_index=order_index, text=text, source=source, notes=notes)
    session.add(seg); session.commit(); session.refresh(seg); return seg


def list_story_segments(session: Session, episode_id: int) -> list[StorySegment]:
    return session.exec(select(StorySegment).where(StorySegment.episode_id == episode_id).order_by(StorySegment.order_index.asc(), StorySegment.id.asc())).all()


def propose_canon_fact(session: Session, saga_id: int, title: str, fact: str, source: str = "mcp", suggestion_id: Optional[int] = None) -> CanonFact:
    if not session.get(Saga, saga_id):
        raise ValueError("Saga not found")
    c = CanonFact(saga_id=saga_id, title=title, fact=fact, source=source, suggestion_id=suggestion_id, status="proposed")
    session.add(c); session.commit(); session.refresh(c); return c


def list_canon_facts(session: Session, saga_id: int, status: Optional[str] = None) -> list[CanonFact]:
    stmt = select(CanonFact).where(CanonFact.saga_id == saga_id).order_by(CanonFact.created_at.desc())
    if status:
        stmt = stmt.where(CanonFact.status == status)
    return session.exec(stmt).all()


def set_canon_fact_status(session: Session, fact_id: int, status: str) -> CanonFact:
    c = session.get(CanonFact, fact_id)
    if not c:
        raise ValueError("Canon fact not found")
    c.status = status
    c.updated_at = utcnow()
    session.add(c); session.commit(); session.refresh(c); return c


def accept_suggestion_as_canon(session: Session, suggestion_id: int, saga_id: int) -> CanonFact:
    s = session.get(Suggestion, suggestion_id)
    if not s:
        raise ValueError("Suggestion not found")
    fact = propose_canon_fact(session, saga_id=saga_id, title=s.title, fact=s.body, source=s.source, suggestion_id=s.id)
    fact.status = "accepted"
    fact.updated_at = utcnow()
    s.status = "applied"
    s.updated_at = utcnow()
    session.add(fact); session.add(s); session.commit(); session.refresh(fact)
    return fact
