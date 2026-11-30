from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    type: str = Field(index=True)  # transcribe|export|...
    status: str = Field(default="pending", index=True)  # pending|leased|running|succeeded|failed|cancelled
    take_id: Optional[int] = Field(default=None, index=True, foreign_key="take.id")
    payload_json: str = Field(default="{}")
    result_json: Optional[str] = None
    error: Optional[str] = None

    worker_id: Optional[str] = Field(default=None, index=True)
    lease_token: Optional[str] = Field(default=None, index=True)
    lease_expires_at: Optional[datetime] = Field(default=None, index=True)
    heartbeat_at: Optional[datetime] = None
    attempts: int = Field(default=0)
    max_attempts: int = Field(default=3)

    progress: float = Field(default=0.0)  # 0-100, best-effort from helpers
    logs_json: Optional[str] = None

    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow, index=True)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
