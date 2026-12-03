from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class YotoToken(SQLModel, table=True):
    """Single-row token store for the NAS server.

    This is intentionally simple for the scaffold phase. Treat the database as a secret:
    keep it inside the trusted NAS data volume and do not expose it publicly.
    """

    id: int = Field(default=1, primary_key=True)
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    scope: Optional[str] = None
    expires_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=utcnow)


class YotoPkceAuth(SQLModel, table=True):
    """Single-row pending browser-based PKCE authorization."""

    id: int = Field(default=1, primary_key=True)
    code_verifier: str
    state: str
    redirect_uri: str
    expires_at: datetime
    updated_at: datetime = Field(default_factory=utcnow)


class YotoPublication(SQLModel, table=True):
    """A human-approved MYO card publication plan and its result.

    Agents may create `staged` plans through MCP. Only the UI can approve and publish.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(index=True)
    description: str = ""
    status: str = Field(default="staged", index=True)  # staged|approved|created|failed
    take_ids_json: str = "[]"
    plan_json: str = "{}"
    content_json: Optional[str] = None
    result_json: Optional[str] = None
    card_id: Optional[str] = Field(default=None, index=True)
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow, index=True)
    published_at: Optional[datetime] = None
