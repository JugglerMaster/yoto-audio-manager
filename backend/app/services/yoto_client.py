"""Small Yoto API client.

Only the endpoints needed by this project are implemented:
- OAuth device-code initiation/token exchange and refresh-token exchange
- MYO audio upload, transcode polling, and content creation

All network calls are injectable via ``httpx.Client`` so tests use ``httpx.MockTransport``
and never contact the live Yoto API.
"""

from __future__ import annotations

import mimetypes
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

import httpx


class YotoError(RuntimeError):
    pass


class YotoAuthError(YotoError):
    pass


class YotoAPIError(YotoError):
    pass


class YotoTranscodeTimeout(YotoError):
    pass


@dataclass
class TokenResult:
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    scope: Optional[str] = None
    expires_at: Optional[datetime] = None


def _expires_at(expires_in: object) -> Optional[datetime]:
    try:
        seconds = int(expires_in)
    except (TypeError, ValueError):
        return None
    return datetime.now(timezone.utc) + timedelta(seconds=seconds)


def _json_or_error(response: httpx.Response, context: str) -> dict:
    if response.status_code >= 400:
        try:
            body = response.json()
        except Exception:
            body = {"error": response.text[:500]}
        raise YotoAPIError(f"{context}: {response.status_code} {body}")
    try:
        return response.json()
    except Exception as exc:  # pragma: no cover - defensive
        raise YotoAPIError(f"{context}: invalid JSON response") from exc


class YotoClient:
    def __init__(
        self,
        *,
        login_base: str = "https://login.yotoplay.com",
        api_base: str = "https://api.yotoplay.com",
        client: Optional[httpx.Client] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.login_base = login_base.rstrip("/")
        self.api_base = api_base.rstrip("/")
        self._client = client or httpx.Client(timeout=30.0)
        self._sleep = sleep_fn

    def start_device_auth(self, client_id: str, scope: str, audience: str) -> dict:
        data = {
            "client_id": client_id,
            "scope": scope,
            "audience": audience,
        }
        response = self._client.post(f"{self.login_base}/oauth/device/code", data=data)
        body = _json_or_error(response, "Yoto device auth")
        if not body.get("device_code") or not body.get("user_code"):
            raise YotoAuthError("Yoto device auth response missing device_code/user_code")
        return body

    def exchange_device_code(self, client_id: str, device_code: str, client_secret: str = "") -> TokenResult:
        data = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": device_code,
            "client_id": client_id,
        }
        if client_secret:
            data["client_secret"] = client_secret
        response = self._client.post(f"{self.login_base}/oauth/token", data=data)
        return self._token_from_response(response, "Yoto device token")

    def refresh_access_token(self, client_id: str, refresh_token: str, client_secret: str = "") -> TokenResult:
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }
        if client_secret:
            data["client_secret"] = client_secret
        response = self._client.post(f"{self.login_base}/oauth/token", data=data)
        return self._token_from_response(response, "Yoto token refresh", fallback_refresh_token=refresh_token)

    @staticmethod
    def _token_from_response(response: httpx.Response, context: str, fallback_refresh_token: str = "") -> TokenResult:
        if response.status_code >= 400:
            try:
                body = response.json()
            except Exception:
                body = {"error": response.text[:500]}
            error = body.get("error", "request_failed") if isinstance(body, dict) else "request_failed"
            raise YotoAuthError(f"{context}: {error}")
        body = _json_or_error(response, context)
        access = body.get("access_token")
        refresh = body.get("refresh_token") or fallback_refresh_token
        if not access or not refresh:
            raise YotoAuthError(f"{context}: response missing tokens")
        return TokenResult(
            access_token=access,
            refresh_token=refresh,
            token_type=body.get("token_type") or "Bearer",
            scope=body.get("scope"),
            expires_at=_expires_at(body.get("expires_in")),
        )

    def request_upload_url(self, access_token: str) -> dict:
        response = self._client.get(
            f"{self.api_base}/media/transcode/audio/uploadUrl",
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        body = _json_or_error(response, "Yoto upload URL")
        upload = body.get("upload") or {}
        if not upload.get("uploadUrl") or not upload.get("uploadId"):
            raise YotoAPIError("Yoto upload URL response missing uploadUrl/uploadId")
        return upload

    def upload_audio(self, upload_url: str, path: Path) -> None:
        if not path.exists():
            raise YotoError(f"Audio file not found: {path}")
        content_type = mimetypes.guess_type(path.name)[0] or "audio/mpeg"
        with path.open("rb") as fh:
            response = self._client.put(
                upload_url,
                content=fh,
                headers={
                    "Content-Type": content_type,
                    "Content-Disposition": f'attachment; filename="{path.name}"',
                },
            )
        if response.status_code >= 400:
            raise YotoAPIError(f"Yoto audio upload: {response.status_code} {response.text[:500]}")

    def wait_for_transcode(
        self,
        access_token: str,
        upload_id: str,
        *,
        timeout_seconds: float = 120,
        poll_seconds: float = 1.0,
    ) -> dict:
        deadline = time.monotonic() + timeout_seconds
        last_body: dict = {}
        while time.monotonic() < deadline:
            response = self._client.get(
                f"{self.api_base}/media/upload/{upload_id}/transcoded?loudnorm=false",
                headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            )
            body = _json_or_error(response, "Yoto transcode status")
            last_body = body
            transcode = body.get("transcode") or {}
            if transcode.get("transcodedSha256"):
                return transcode
            self._sleep(poll_seconds)
        raise YotoTranscodeTimeout(f"Yoto transcode timed out for {upload_id}: {last_body}")

    def create_content(self, access_token: str, content: dict) -> dict:
        response = self._client.post(
            f"{self.api_base}/content",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=content,
        )
        body = _json_or_error(response, "Yoto create content")
        card = body.get("card") or {}
        if not card.get("cardId"):
            raise YotoAPIError(f"Yoto create content response missing cardId: {body}")
        return card
