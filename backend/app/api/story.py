from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.auth import require_ui_auth
from app.db import get_session
from app.services.story import (
    accept_suggestion_as_canon,
    add_story_segment,
    create_episode,
    create_saga,
    list_canon_fact_events,
    list_canon_facts,
    list_episodes,
    list_sagas,
    list_story_segments,
    move_episode_to_saga,
    propose_canon_fact,
    serialize_canon_fact,
    set_canon_fact_status,
)

router = APIRouter(prefix="/api/story", tags=["story"])


class SagaCreate(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""


class EpisodeCreate(BaseModel):
    title: str = Field(min_length=1)
    order_index: int = 0
    summary: str = ""


class EpisodeMove(BaseModel):
    saga_id: int
    order_index: Optional[int] = None


class SegmentCreate(BaseModel):
    text: str = Field(min_length=1)
    take_id: Optional[int] = None
    transcript_segment_idx: Optional[int] = None
    order_index: int = 0
    source: str = "manual"
    notes: str = ""


class CanonFactCreate(BaseModel):
    title: str = Field(min_length=1)
    fact: str = Field(min_length=1)
    source: str = "manual"
    source_take_id: Optional[int] = None
    source_segment_id: Optional[int] = None
    rationale: str = ""
    actor: str = "human"


@router.get("/sagas")
def sagas(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_sagas(session)


@router.post("/sagas")
def post_saga(req: SagaCreate, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return create_saga(session, req.title, req.description)


@router.get("/sagas/{saga_id}/episodes")
def episodes(saga_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_episodes(session, saga_id)


@router.post("/sagas/{saga_id}/episodes")
def post_episode(saga_id: int, req: EpisodeCreate, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return create_episode(session, saga_id, req.title, req.order_index, req.summary)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.patch("/episodes/{episode_id}")
def patch_episode(episode_id: int, req: EpisodeMove, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return move_episode_to_saga(session, episode_id, req.saga_id, req.order_index)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/episodes/{episode_id}/segments")
def segments(episode_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_story_segments(session, episode_id)


@router.post("/episodes/{episode_id}/segments")
def post_segment(episode_id: int, req: SegmentCreate, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return add_story_segment(session, episode_id, req.text, req.take_id, req.transcript_segment_idx, req.order_index, req.source, req.notes)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/sagas/{saga_id}/canon")
def canon(saga_id: int, status: Optional[str] = Query(default=None), session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return [serialize_canon_fact(session, c) for c in list_canon_facts(session, saga_id, status=status)]


@router.post("/sagas/{saga_id}/canon")
def post_canon(saga_id: int, req: CanonFactCreate, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        fact = propose_canon_fact(
            session,
            saga_id,
            req.title,
            req.fact,
            source=req.source,
            source_take_id=req.source_take_id,
            source_segment_id=req.source_segment_id,
            rationale=req.rationale,
            actor=req.actor,
        )
        return serialize_canon_fact(session, fact)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/canon/{fact_id}/history")
def canon_history(fact_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_canon_fact_events(session, fact_id)


@router.post("/canon/{fact_id}/status")
def canon_status(fact_id: int, status: str, note: str = "", session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return serialize_canon_fact(session, set_canon_fact_status(session, fact_id, status, note=note))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sagas/{saga_id}/canon/from-suggestion/{suggestion_id}")
def canon_from_suggestion(saga_id: int, suggestion_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return serialize_canon_fact(session, accept_suggestion_as_canon(session, suggestion_id, saga_id))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
