from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.auth import require_ui_auth
from app.db import get_session
from app.services.yoto import (
    approve_publication,
    auth_status,
    complete_device_auth,
    create_publication_plan,
    list_publications,
    publish_publication,
    serialize_publication,
    set_refresh_token,
    start_device_auth,
)
from app.services.yoto_client import YotoError

router = APIRouter(prefix="/api/yoto", tags=["yoto"])


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class PublicationPlanRequest(BaseModel):
    title: str = Field(min_length=1)
    take_ids: list[int] = Field(min_length=1)
    description: str = ""


class PublishRequest(BaseModel):
    confirm: bool = False


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/auth/status")
def yoto_auth_status(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return auth_status(session)


@router.post("/auth/device/start")
def yoto_device_start(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return start_device_auth(session)
    except YotoError as exc:
        raise _bad_request(exc)


@router.post("/auth/device/complete")
def yoto_device_complete(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return complete_device_auth(session)
    except YotoError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/auth/refresh-token")
def yoto_set_refresh_token(
    req: RefreshTokenRequest,
    session: Session = Depends(get_session),
    _ui: None = Depends(require_ui_auth),
):
    try:
        return set_refresh_token(session, req.refresh_token)
    except YotoError as exc:
        raise _bad_request(exc)


@router.post("/publications/plan")
def yoto_plan(
    req: PublicationPlanRequest,
    session: Session = Depends(get_session),
    _ui: None = Depends(require_ui_auth),
):
    try:
        pub = create_publication_plan(
            session,
            title=req.title,
            take_ids=req.take_ids,
            description=req.description,
        )
        return serialize_publication(pub)
    except YotoError as exc:
        raise _bad_request(exc)


@router.get("/publications")
def yoto_publications(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return [serialize_publication(p) for p in list_publications(session)]


@router.post("/publications/{publication_id}/approve")
def yoto_approve(
    publication_id: int,
    session: Session = Depends(get_session),
    _ui: None = Depends(require_ui_auth),
):
    try:
        return serialize_publication(approve_publication(session, publication_id))
    except YotoError as exc:
        raise _bad_request(exc)


@router.post("/publications/{publication_id}/publish")
def yoto_publish(
    publication_id: int,
    req: PublishRequest,
    session: Session = Depends(get_session),
    _ui: None = Depends(require_ui_auth),
):
    try:
        return serialize_publication(publish_publication(session, publication_id, confirm=req.confirm))
    except YotoError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
