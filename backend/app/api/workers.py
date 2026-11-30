from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.db import get_session
from app.services.workers import list_workers

router = APIRouter(prefix="/api/workers", tags=["workers"])


@router.get("")
def workers(session: Session = Depends(get_session)):
    return list_workers(session)
