from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.auth import require_ui_auth
from app.db import get_session
from app.services.suggestions import create_suggestion, list_suggestions, set_suggestion_status

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])


class CreateSuggestion(BaseModel):
    kind: str = "transcript_note"
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    take_id: Optional[int] = None
    source: str = "ui"


@router.get("")
def get_suggestions(status: Optional[str] = None, limit: int = Query(default=100, le=500), session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_suggestions(session, status=status, limit=limit)


@router.post("")
def post_suggestion(req: CreateSuggestion, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return create_suggestion(session, kind=req.kind, title=req.title, body=req.body, take_id=req.take_id, source=req.source)


@router.post("/{suggestion_id}/status")
def update_status(suggestion_id: int, status: str, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        return set_suggestion_status(session, suggestion_id, status)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
