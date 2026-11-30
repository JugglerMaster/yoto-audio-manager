from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Suggestion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True)  # transcript_note|canon_fact|story_edit|publish_plan
    status: str = Field(default="pending", index=True)  # pending|accepted|rejected|applied
    take_id: Optional[int] = Field(default=None, index=True, foreign_key="take.id")
    title: str
    body: str
    source: str = Field(default="mcp")  # mcp|ui|helper
    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow, index=True)
