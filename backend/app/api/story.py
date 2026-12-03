
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.auth import require_ui_auth
from app.db import get_session
from app.services.story import (
    accept_suggestion_as_canon,
    add_episode_recording,
    add_story_segment,
    create_episode,
    create_saga,
    list_canon_fact_events,
    list_canon_facts,
    list_episodes,
    list_sagas,
    list_episode_recordings,
    list_story_segments,
    propose_canon_fact,
    serialize_canon_fact,
    set_canon_fact_status,
    remove_episode_recording,
)
from app.services.story import (
    delete_episode as delete_episode_service,
)
from app.services.story import (
    update_episode as update_episode_service,
)

router = APIRouter(prefix="/api/story", tags=["story"])


class SagaCreate(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""


class EpisodeCreate(BaseModel):
    title: str = Field(min_length=1)
    order_index: int = 0
    summary: str = ""


class EpisodeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1)
    summary: str | None = None
    status: str | None = None
    order_index: int | None = None
    saga_id: int | None = None


class SegmentCreate(BaseModel):
    text: str = Field(min_length=1)
    take_id: int | None = None
    transcript_segment_idx: int | None = None
    order_index: int = 0
    source: str = "manual"
    notes: str = ""


class CanonFactCreate(BaseModel):
    title: str = Field(min_length=1)
    fact: str = Field(min_length=1)
    source: str = "manual"
    source_take_id: int | None = None
    source_segment_id: int | None = None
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
def patch_episode(episode_id: int, req: EpisodeUpdate, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return update_episode_service(
            session, episode_id,
            title=req.title, summary=req.summary, status=req.status,
            order_index=req.order_index, saga_id=req.saga_id,
        )
    except ValueError as e:
        detail = str(e)
        status_code = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=status_code, detail=detail)


@router.delete("/episodes/{episode_id}")
def delete_episode(episode_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return delete_episode_service(session, episode_id)
    except ValueError as e:
        detail = str(e)
        status_code = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=status_code, detail=detail)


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
def canon(saga_id: int, status: str | None = Query(default=None), session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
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


class RecordingAdd(BaseModel):
    take_id: int = Field(ge=1)
    order_index: int | None = None


@router.get("/episodes/{episode_id}/recordings")
def recordings(episode_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return list_episode_recordings(session, episode_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/episodes/{episode_id}/recordings")
def add_recording(episode_id: int, req: RecordingAdd, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return add_episode_recording(session, episode_id, req.take_id, req.order_index)
    except ValueError as e:
        raise HTTPException(status_code=409 if "already linked" in str(e) else 404, detail=str(e))


@router.delete("/episodes/{episode_id}/recordings/{take_id}")
def remove_recording(episode_id: int, take_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        remove_episode_recording(session, episode_id, take_id)
        return {"episode_id": episode_id, "take_id": take_id, "removed": True}
    except ValueError as e:
        status_code = 404 if "not" in str(e).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(e))
