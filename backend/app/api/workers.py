from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.auth import require_ui_auth
from app.db import get_session
from app.services.workers import list_workers

router = APIRouter(prefix="/api/workers", tags=["workers"])


@router.get("")
def workers(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    return list_workers(session)
