"""Yoto auth and MYO publication orchestration.

The agent-facing surface is staged-only: MCP can create a publication plan, but only
the human UI can approve and publish it.
"""

from __future__ import annotations

import json
import secrets
from base64 import urlsafe_b64encode
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from typing import Any, Optional

from sqlmodel import Session, select

from app.config import refresh_settings, settings
from app.models.take import Take
from app.models.yoto import YotoPkceAuth, YotoPublication, YotoToken, utcnow
from app.services.yoto_client import TokenResult, YotoClient, YotoError


def _dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def _loads(value: Optional[str], default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _new_client(client: Optional[YotoClient]) -> YotoClient:
    return client or YotoClient(
        login_base=settings.yoto_login_base,
        api_base=settings.yoto_api_base,
    )


def store_token(session: Session, token: TokenResult) -> YotoToken:
    row = session.get(YotoToken, 1)
    if not row:
        row = YotoToken(id=1, access_token=token.access_token, refresh_token=token.refresh_token)
    row.access_token = token.access_token
    row.refresh_token = token.refresh_token
    row.token_type = token.token_type or "Bearer"
    row.scope = token.scope
    row.expires_at = token.expires_at
    row.updated_at = utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def auth_status(session: Session) -> dict:
    refresh_settings()
    row = session.get(YotoToken, 1)
    pending = session.get(YotoPkceAuth, 1)
    expires = _utc(row.expires_at) if row else None
    return {
        "client_id_configured": bool(settings.yoto_client_id),
        "redirect_uri_configured": bool(settings.yoto_redirect_uri),
        "authenticated": bool(row and row.refresh_token),
        "access_token_expires_at": expires.isoformat() if expires else None,
        "access_token_expired": bool(expires and expires <= utcnow()),
        "scope": row.scope if row else None,
        "pkce_login_pending": bool(pending),
        "pkce_login_expired": bool(pending and _utc(pending.expires_at) and _utc(pending.expires_at) < utcnow()),
    }


def _pkce_challenge(verifier: str) -> str:
    return urlsafe_b64encode(sha256(verifier.encode("utf-8")).digest()).rstrip(b"=").decode("utf-8")


def start_pkce_auth(session: Session, client: Optional[YotoClient] = None) -> dict:
    """Start a browser-based PKCE authorization for the public client.

    Generates a PKCE verifier/challenge and state, stores them in the single-row
    pending-PKCE record, and returns the authorize URL for the browser to visit.
    The token exchange happens later in the /auth/callback route.
    """
    refresh_settings()
    if not settings.yoto_client_id:
        raise YotoError("YOTO_CLIENT_ID must be configured")
    if not settings.yoto_redirect_uri:
        raise YotoError("YOTO_REDIRECT_URI must be configured")
    if not settings.yoto_redirect_uri.startswith("https://"):
        raise YotoError("YOTO_REDIRECT_URI must use https:// (registered in the Yoto dashboard)")
    verifier = secrets.token_urlsafe(32)
    challenge = _pkce_challenge(verifier)
    state = secrets.token_urlsafe(32)
    expires_in = 600
    existing = session.get(YotoPkceAuth, 1)
    if existing:
        session.delete(existing)
    pending = YotoPkceAuth(
        id=1,
        code_verifier=verifier,
        state=state,
        redirect_uri=settings.yoto_redirect_uri,
        expires_at=utcnow() + timedelta(seconds=expires_in),
        updated_at=utcnow(),
    )
    session.add(pending)
    session.commit()
    session.refresh(pending)
    params = {
        "audience": settings.yoto_audience,
        "scope": settings.yoto_scope,
        "response_type": "code",
        "client_id": settings.yoto_client_id,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "redirect_uri": settings.yoto_redirect_uri,
        "state": state,
    }
    authorization_url = f"{settings.yoto_login_base.rstrip('/')}/authorize?{urlencode(params)}"
    return {
        "authorization_url": authorization_url,
        "redirect_uri": settings.yoto_redirect_uri,
        "expires_at": pending.expires_at.isoformat(),
    }


def complete_pkce_auth(session: Session, code: str, state: str, client: Optional[YotoClient] = None) -> dict:
    pending = session.get(YotoPkceAuth, 1)
    if not pending:
        raise YotoError("No pending Yoto PKCE authorization")
    if not code:
        raise YotoError("code is missing")
    if state != pending.state:
        raise YotoError("state mismatch")
    if _utc(pending.expires_at) and _utc(pending.expires_at) < utcnow():
        session.delete(pending)
        session.commit()
        raise YotoError("Yoto PKCE authorization expired; start again")
    token = _new_client(client).exchange_code(
        client_id=settings.yoto_client_id,
        code=code,
        code_verifier=pending.code_verifier,
        redirect_uri=pending.redirect_uri,
    )
    store_token(session, token)
    session.delete(pending)
    session.commit()
    return auth_status(session)


def set_refresh_token(session: Session, refresh_token: str, client: Optional[YotoClient] = None) -> dict:
    if not refresh_token.strip():
        raise YotoError("refresh_token is required")
    refresh_settings()
    if not settings.yoto_client_id:
        raise YotoError("YOTO_CLIENT_ID must be configured")
    token = _new_client(client).refresh_access_token(
        client_id=settings.yoto_client_id,
        refresh_token=refresh_token.strip(),
        client_secret=settings.yoto_client_secret,
    )
    store_token(session, token)
    return auth_status(session)


def get_access_token(session: Session, client: YotoClient) -> str:
    row = session.get(YotoToken, 1)
    if not row:
        raise YotoError("Yoto is not authenticated")
    expires = _utc(row.expires_at)
    if expires and expires > utcnow() + timedelta(seconds=30):
        return row.access_token
    token = client.refresh_access_token(
        client_id=settings.yoto_client_id,
        refresh_token=row.refresh_token,
        client_secret=settings.yoto_client_secret,
    )
    store_token(session, token)
    return token.access_token


def create_publication_plan(
    session: Session,
    *,
    title: str,
    take_ids: list[int],
    description: str = "",
) -> YotoPublication:
    if not title.strip():
        raise YotoError("title is required")
    if not take_ids:
        raise YotoError("at least one take_id is required")
    items = []
    for take_id in take_ids:
        take = session.get(Take, take_id)
        if not take:
            raise YotoError(f"Take {take_id} not found")
        items.append(
            {
                "take_id": take.id,
                "title": take.title,
                "audio_path": take.source_path,
                "sha256": take.sha256,
                "duration": take.duration_seconds,
            }
        )
    pub = YotoPublication(
        title=title.strip(),
        description=description,
        status="staged",
        take_ids_json=_dumps(take_ids),
        plan_json=_dumps({"items": items}),
    )
    session.add(pub)
    session.commit()
    session.refresh(pub)
    return pub


def list_publications(session: Session, limit: int = 100) -> list[YotoPublication]:
    return session.exec(select(YotoPublication).order_by(YotoPublication.created_at.desc()).limit(limit)).all()


def serialize_publication(pub: YotoPublication) -> dict:
    return {
        "id": pub.id,
        "title": pub.title,
        "description": pub.description,
        "status": pub.status,
        "card_id": pub.card_id,
        "error": pub.error,
        "plan": _loads(pub.plan_json, {}),
        "content": _loads(pub.content_json, None),
        "result": _loads(pub.result_json, None),
        "created_at": pub.created_at.isoformat() if pub.created_at else None,
        "updated_at": pub.updated_at.isoformat() if pub.updated_at else None,
        "published_at": pub.published_at.isoformat() if pub.published_at else None,
    }


def approve_publication(session: Session, publication_id: int) -> YotoPublication:
    pub = session.get(YotoPublication, publication_id)
    if not pub:
        raise YotoError("Publication not found")
    if pub.status != "staged":
        raise YotoError(f"Only staged publications can be approved (status={pub.status})")
    pub.status = "approved"
    pub.updated_at = utcnow()
    session.add(pub)
    session.commit()
    session.refresh(pub)
    return pub


def _resolve_audio_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def _build_content(pub: YotoPublication, plan: dict, transcoded: dict[str, dict]) -> dict:
    chapters = []
    for idx, item in enumerate(plan.get("items") or [], start=1):
        upload = transcoded.get(item.get("sha256") or "")
        if not upload:
            raise YotoError(f"Missing transcode result for take {item.get('take_id')}")
        sha = upload["transcodedSha256"]
        info = upload.get("transcodedInfo") or {}
        title = item.get("title") or pub.title
        key = f"{idx:02d}"
        chapters.append(
            {
                "key": key,
                "title": title,
                "overlayLabel": "1",
                "tracks": [
                    {
                        "key": "01",
                        "title": title,
                        "trackUrl": f"yoto:#{sha}",
                        "duration": info.get("duration") or item.get("duration"),
                        "fileSize": info.get("fileSize"),
                        "channels": info.get("channels"),
                        "format": info.get("format"),
                        "type": "audio",
                        "overlayLabel": "1",
                        "display": {
                            "icon16x16": "yoto:#aUm9i3ex3qqAMYBv-i-O-pYMKuMJGICtR3Vhf289u2Q"
                        },
                    }
                ],
                "display": {"icon16x16": "yoto:#aUm9i3ex3qqAMYBv-i-O-pYMKuMJGICtR3Vhf289u2Q"},
            }
        )
    return {
        "title": pub.title,
        "content": {"chapters": chapters},
        "metadata": {"description": pub.description},
    }


def publish_publication(
    session: Session,
    publication_id: int,
    *,
    confirm: bool,
    client: Optional[YotoClient] = None,
) -> YotoPublication:
    """Publish an approved plan. Explicit human confirmation is required."""
    if not confirm:
        raise YotoError("Explicit confirm=true is required to publish to Yoto")
    pub = session.get(YotoPublication, publication_id)
    if not pub:
        raise YotoError("Publication not found")
    if pub.status != "approved":
        raise YotoError(f"Only approved publications can be published (status={pub.status})")

    api = _new_client(client)
    plan = _loads(pub.plan_json, {})
    transcoded: dict[str, dict] = {}
    try:
        access_token = get_access_token(session, api)
        for item in plan.get("items") or []:
            sha_key = item.get("sha256") or ""
            if sha_key in transcoded:
                continue
            upload = api.request_upload_url(access_token)
            api.upload_audio(upload["uploadUrl"], _resolve_audio_path(item["audio_path"]))
            result = api.wait_for_transcode(
                access_token,
                upload["uploadId"],
                timeout_seconds=settings.yoto_transcode_timeout_seconds,
                poll_seconds=settings.yoto_transcode_poll_seconds,
            )
            result["uploadId"] = upload["uploadId"]
            transcoded[sha_key] = result

        content = _build_content(pub, plan, transcoded)
        card = api.create_content(access_token, content)
        pub.content_json = _dumps(content)
        pub.result_json = _dumps({"card": card, "uploads": transcoded})
        pub.card_id = card.get("cardId")
        pub.status = "created"
        pub.error = None
        pub.published_at = utcnow()
        pub.updated_at = utcnow()
        session.add(pub)
        session.commit()
        session.refresh(pub)
        return pub
    except Exception as exc:
        pub.status = "failed"
        pub.error = str(exc)
        pub.updated_at = utcnow()
        session.add(pub)
        session.commit()
        raise
