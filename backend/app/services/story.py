
from sqlmodel import Session, delete, select

from app.models.story import CanonFact, CanonFactEvent, Episode, EpisodeRecording, Saga, StorySegment, utcnow
from app.models.suggestion import Suggestion
from app.models.take import Take


def create_saga(session: Session, title: str, description: str = "") -> Saga:
    s = Saga(title=title, description=description)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def list_sagas(session: Session) -> list[Saga]:
    return session.exec(select(Saga).order_by(Saga.created_at.desc())).all()


def create_episode(
    session: Session,
    saga_id: int,
    title: str,
    order_index: int = 0,
    summary: str = "",
) -> Episode:
    if not session.get(Saga, saga_id):
        raise ValueError("Saga not found")
    e = Episode(saga_id=saga_id, title=title, order_index=order_index, summary=summary)
    session.add(e)
    session.commit()
    session.refresh(e)
    return e


def list_episodes(session: Session, saga_id: int) -> list[Episode]:
    return session.exec(
        select(Episode)
        .where(Episode.saga_id == saga_id)
        .order_by(Episode.order_index.asc(), Episode.id.asc())
    ).all()


EPISODE_STATUSES = {"draft", "planned", "recorded", "published"}


def update_episode(
    session: Session,
    episode_id: int,
    title: str | None = None,
    summary: str | None = None,
    status: str | None = None,
    order_index: int | None = None,
    saga_id: int | None = None,
) -> Episode:
    """Rename/edit an episode (title, summary, status, order_index) or move it.

    Only the fields passed are changed. Moving to another saga is allowed;
    segments belong to the episode and follow it. Canon facts are saga-level
    and intentionally stay in their own saga.
    """
    ep = session.get(Episode, episode_id)
    if not ep:
        raise ValueError("Episode not found")

    moving = saga_id is not None and saga_id != ep.saga_id
    if moving and not session.get(Saga, saga_id):
        raise ValueError("Saga not found")

    if not moving and order_index is None and title is None and summary is None and status is None:
        return ep  # nothing actually changed

    if title is not None:
        if not title.strip():
            raise ValueError("Episode title cannot be empty")
        ep.title = title.strip()
    if summary is not None:
        ep.summary = summary
    if status is not None:
        if status not in EPISODE_STATUSES:
            raise ValueError(f"Invalid episode status: {status}")
        ep.status = status
    if moving:
        if order_index is None:
            siblings = session.exec(
                select(Episode).where(Episode.saga_id == saga_id)
            ).all()
            order_index = max((e.order_index for e in siblings), default=-1) + 1
        ep.saga_id = saga_id
        ep.order_index = order_index
    elif order_index is not None:
        ep.order_index = order_index

    ep.updated_at = utcnow()
    session.add(ep)
    session.commit()
    session.refresh(ep)
    return ep


def move_episode_to_saga(
    session: Session,
    episode_id: int,
    target_saga_id: int,
    order_index: int | None = None,
) -> Episode:
    if not session.get(Saga, target_saga_id):
        raise ValueError("Saga not found")
    return update_episode(session, episode_id, saga_id=target_saga_id, order_index=order_index)


def delete_episode(session: Session, episode_id: int) -> dict:
    """Delete an episode and its segments. Saga-level canon facts are kept."""
    ep = session.get(Episode, episode_id)
    if not ep:
        raise ValueError("Episode not found")
    segments = session.exec(
        select(StorySegment).where(StorySegment.episode_id == episode_id)
    ).all()
    session.exec(delete(StorySegment).where(StorySegment.episode_id == episode_id))
    session.delete(ep)
    session.commit()
    return {"episode_id": episode_id, "segments_deleted": len(segments)}


def add_story_segment(
    session: Session,
    episode_id: int,
    text: str,
    take_id: int | None = None,
    transcript_segment_idx: int | None = None,
    order_index: int = 0,
    source: str = "manual",
    notes: str = "",
) -> StorySegment:
    if not session.get(Episode, episode_id):
        raise ValueError("Episode not found")
    seg = StorySegment(
        episode_id=episode_id,
        take_id=take_id,
        transcript_segment_idx=transcript_segment_idx,
        order_index=order_index,
        text=text,
        source=source,
        notes=notes,
    )
    session.add(seg)
    session.commit()
    session.refresh(seg)
    return seg


def list_story_segments(session: Session, episode_id: int) -> list[StorySegment]:
    return session.exec(
        select(StorySegment)
        .where(StorySegment.episode_id == episode_id)
        .order_by(StorySegment.order_index.asc(), StorySegment.id.asc())
    ).all()


def _record_event(
    session: Session,
    fact_id: int,
    action: str,
    *,
    old_status: str | None = None,
    new_status: str | None = None,
    actor: str = "human",
    note: str = "",
) -> CanonFactEvent:
    event = CanonFactEvent(
        fact_id=fact_id,
        action=action,
        old_status=old_status,
        new_status=new_status,
        actor=actor,
        note=note,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def propose_canon_fact(
    session: Session,
    saga_id: int,
    title: str,
    fact: str,
    source: str = "mcp",
    suggestion_id: int | None = None,
    source_take_id: int | None = None,
    source_segment_id: int | None = None,
    rationale: str = "",
    actor: str = "human",
) -> CanonFact:
    if not session.get(Saga, saga_id):
        raise ValueError("Saga not found")
    c = CanonFact(
        saga_id=saga_id,
        title=title,
        fact=fact,
        source=source,
        suggestion_id=suggestion_id,
        source_take_id=source_take_id,
        source_segment_id=source_segment_id,
        rationale=rationale,
        status="proposed",
    )
    session.add(c)
    session.commit()
    session.refresh(c)
    _record_event(
        session,
        c.id,
        "proposed",
        new_status="proposed",
        actor=actor,
        note=rationale,
    )
    return c


def list_canon_facts(
    session: Session,
    saga_id: int,
    status: str | None = None,
) -> list[CanonFact]:
    stmt = select(CanonFact).where(CanonFact.saga_id == saga_id).order_by(CanonFact.created_at.desc())
    if status:
        stmt = stmt.where(CanonFact.status == status)
    return session.exec(stmt).all()


def list_canon_fact_events(session: Session, fact_id: int) -> list[CanonFactEvent]:
    return session.exec(
        select(CanonFactEvent)
        .where(CanonFactEvent.fact_id == fact_id)
        .order_by(CanonFactEvent.created_at.asc(), CanonFactEvent.id.asc())
    ).all()


def serialize_canon_fact(session: Session, fact: CanonFact) -> dict:
    return {
        "id": fact.id,
        "saga_id": fact.saga_id,
        "title": fact.title,
        "fact": fact.fact,
        "status": fact.status,
        "source": fact.source,
        "suggestion_id": fact.suggestion_id,
        "source_take_id": fact.source_take_id,
        "source_segment_id": fact.source_segment_id,
        "rationale": fact.rationale,
        "created_at": fact.created_at.isoformat() if fact.created_at else None,
        "updated_at": fact.updated_at.isoformat() if fact.updated_at else None,
        "history": [
            {
                "id": e.id,
                "action": e.action,
                "old_status": e.old_status,
                "new_status": e.new_status,
                "actor": e.actor,
                "note": e.note,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in list_canon_fact_events(session, fact.id)
        ],
    }


def set_canon_fact_status(
    session: Session,
    fact_id: int,
    status: str,
    actor: str = "human",
    note: str = "",
) -> CanonFact:
    c = session.get(CanonFact, fact_id)
    if not c:
        raise ValueError("Canon fact not found")
    old_status = c.status
    c.status = status
    c.updated_at = utcnow()
    session.add(c)
    session.commit()
    _record_event(
        session,
        fact_id,
        "status_changed",
        old_status=old_status,
        new_status=status,
        actor=actor,
        note=note,
    )
    session.refresh(c)
    return c


def accept_suggestion_as_canon(
    session: Session,
    suggestion_id: int,
    saga_id: int,
    actor: str = "human",
) -> CanonFact:
    s = session.get(Suggestion, suggestion_id)
    if not s:
        raise ValueError("Suggestion not found")
    fact = propose_canon_fact(
        session,
        saga_id=saga_id,
        title=s.title,
        fact=s.body,
        source=s.source,
        suggestion_id=s.id,
        actor=actor,
    )
    old_status = fact.status
    fact.status = "accepted"
    fact.updated_at = utcnow()
    s.status = "applied"
    s.updated_at = utcnow()
    session.add(fact)
    session.add(s)
    session.commit()
    _record_event(
        session,
        fact.id,
        "accepted_from_suggestion",
        old_status=old_status,
        new_status="accepted",
        actor=actor,
        note=f"suggestion #{suggestion_id}",
    )
    session.refresh(fact)
    return fact


def list_episode_recordings(session: Session, episode_id: int) -> list:
    if not session.get(Episode, episode_id):
        raise ValueError("Episode not found")
    return session.exec(
        select(EpisodeRecording)
        .where(EpisodeRecording.episode_id == episode_id)
        .order_by(EpisodeRecording.order_index.asc(), EpisodeRecording.id.asc())
    ).all()


def add_episode_recording(
    session: Session,
    episode_id: int,
    take_id: int,
    order_index: int | None = None,
) -> EpisodeRecording:
    if not session.get(Episode, episode_id):
        raise ValueError("Episode not found")
    if not session.get(Take, take_id):
        raise ValueError("Recording not found")
    existing = session.exec(
        select(EpisodeRecording).where(
            EpisodeRecording.episode_id == episode_id,
            EpisodeRecording.take_id == take_id,
        )
    ).all()
    if existing:
        raise ValueError("Recording already linked to this story")
    link = EpisodeRecording(episode_id=episode_id, take_id=take_id)
    if order_index is None:
        link.order_index = len(list_episode_recordings(session, episode_id))
    else:
        link.order_index = order_index
    session.add(link)
    session.commit()
    session.refresh(link)
    return link


def remove_episode_recording(session: Session, episode_id: int, take_id: int) -> None:
    link = session.exec(
        select(EpisodeRecording).where(
            EpisodeRecording.episode_id == episode_id,
            EpisodeRecording.take_id == take_id,
        )
    ).all()
    if not link:
        raise ValueError("Recording not linked to this story")
    session.delete(link[0])
    session.commit()
