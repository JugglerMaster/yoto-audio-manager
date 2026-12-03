from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Schedule(SQLModel, table=True):
    """A daily, time-of-day plan to run Yoto player actions unattended.

    `timezone` is stored as an IANA name ("Europe/Madrid"); empty string means the
    system/NAS timezone. `actions_json` is an ordered list of
    {"type": <catalog-key>, "params": {...}}. `enabled` gates the scheduler loop.
    `last_run_date` is a local YYYY-MM-DD date; when it equals today's date the
    schedule is considered already fired (missed runs are skipped silently).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="", index=True)
    time: str = Field(default="23:00")  # HH:MM local
    timezone: str = Field(default="")  # IANA; "" = system
    enabled: bool = Field(default=True, index=True)
    devices_json: str = Field(default="[]")  # list[str] of deviceId
    actions_json: str = Field(default="[]")  # list of action dicts
    last_run_date: Optional[str] = Field(default=None)  # YYYY-MM-DD local
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class ScheduleRun(SQLModel, table=True):
    """Audit row written after a schedule run (manual or scheduled)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    schedule_id: int = Field(index=True, foreign_key="schedule.id")
    ran_at: datetime = Field(default_factory=utcnow, index=True)
    status: str = Field(default="success", index=True)  # success|partial|failed
    details_json: str = Field(default="{}")  # {device_id: {"status": ..., "error": ...}}
