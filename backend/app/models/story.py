from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Saga(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(index=True)
    description: str = ""
    status: str = Field(default="active", index=True)  # active|archived
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Episode(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    saga_id: int = Field(index=True, foreign_key="saga.id")
    title: str
    order_index: int = Field(default=0, index=True)
    status: str = Field(default="draft", index=True)  # draft|planned|recorded|published
    summary: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class StorySegment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    episode_id: int = Field(index=True, foreign_key="episode.id")
    take_id: Optional[int] = Field(default=None, index=True, foreign_key="take.id")
    transcript_segment_idx: Optional[int] = Field(default=None)
    order_index: int = Field(default=0, index=True)
    text: str = ""
    source: str = Field(default="manual")  # manual|transcript|ai_suggested
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class CanonFact(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    saga_id: int = Field(index=True, foreign_key="saga.id")
    title: str
    fact: str
    status: str = Field(default="proposed", index=True)  # proposed|accepted|rejected
    source: str = Field(default="manual")  # manual|mcp|ai
    suggestion_id: Optional[int] = Field(default=None, foreign_key="suggestion.id")
    source_take_id: Optional[int] = Field(default=None, index=True, foreign_key="take.id")
    source_segment_id: Optional[int] = Field(default=None, index=True, foreign_key="storysegment.id")
    rationale: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class CanonFactEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    fact_id: int = Field(index=True, foreign_key="canonfact.id")
    action: str = Field(index=True)  # proposed|status_changed|accepted_from_suggestion
    old_status: Optional[str] = None
    new_status: Optional[str] = None
    actor: str = Field(default="human")
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class EpisodeRecording(SQLModel, table=True):
    """Recordings linked directly to a story (episode), independent of segments."""

    id: Optional[int] = Field(default=None, primary_key=True)
    episode_id: int = Field(index=True, foreign_key="episode.id")
    take_id: int = Field(index=True, foreign_key="take.id")
    order_index: int = Field(default=0, index=True)
    created_at: datetime = Field(default_factory=utcnow)
