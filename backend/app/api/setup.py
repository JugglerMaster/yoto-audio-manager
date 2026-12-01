"""Env-file setup endpoint.

Point the user at the correct `.env` location, collect the Yoto credentials and
safely create or update the file:

- Missing file -> render from the app's `.env.example` template (or a minimal
  skeleton) with the Yoto keys filled in.
- Existing file -> only YOTO_CLIENT_ID / YOTO_CLIENT_SECRET are updated in place;
  every other line is preserved byte-for-byte.

Secrets are never echoed back in responses; existence is reported as booleans.
The server keeps its configuration at import time, so the UI is told to restart.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.auth import require_ui_auth


def resolve_env_path() -> Path:
    """`.env` relative to the app's working directory (the directory the server runs from)."""
    return Path.cwd() / ".env"


def resolve_env_example_path() -> Path:
    return Path.cwd() / ".env.example"


ENV_KEYS = ("YOTO_CLIENT_ID", "YOTO_CLIENT_SECRET")

router = APIRouter(prefix="/api/setup", tags=["setup"])


class EnvFileRequest(BaseModel):
    client_id: str = Field(min_length=1)
    client_secret: str = ""

    @field_validator("client_id", "client_secret")
    @classmethod
    def _no_newlines(cls, value: str) -> str:
        if "\n" in value or "\r" in value:
            raise ValueError("value must not contain line breaks")
        return value


def _configured(text: str, key: str) -> bool:
    return bool(re.search(rf"^\s*{re.escape(key)}\s*=\s*(\S)", text, re.MULTILINE))


def _format_value(value: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9._-]{1,1024}", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _update_lines(text: str, key: str, value: str) -> str:
    out: list[str] = []
    seen = False
    replacement = f"{key}={_format_value(value)}"
    for line in text.splitlines():
        if re.match(rf"^\s*{re.escape(key)}\s*=", line):
            out.append(replacement)
            seen = True
        else:
            out.append(line)
    if not seen:
        out.append(replacement)
    return "\n".join(out) + "\n"


def _write_env_file(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Cannot write .env: {exc}") from exc


@router.get("/env-file")
def env_file_status(_ui: None = Depends(require_ui_auth)):
    path = resolve_env_path()
    absolute = str(path.resolve())
    exists = path.exists()
    text = ""
    if exists:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            exists = False
            text = ""
    return {
        "path": ".env",
        "absolute_path": absolute,
        "exists": exists,
        "yoto_client_id_set": _configured(text, "YOTO_CLIENT_ID"),
        "yoto_client_secret_set": _configured(text, "YOTO_CLIENT_SECRET"),
    }


@router.post("/env-file")
def write_env_file(req: EnvFileRequest, _ui: None = Depends(require_ui_auth)):
    path = resolve_env_path()
    absolute = str(path.resolve())

    if path.exists():
        action = "updated"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise HTTPException(status_code=400, detail=f"Cannot read .env: {exc}") from exc
    else:
        action = "created"
        try:
            text = resolve_env_example_path().read_text(encoding="utf-8")
        except OSError:
            text = "# Yoto Audio Manager configuration\n"

    text = _update_lines(text, "YOTO_CLIENT_ID", req.client_id)
    if req.client_secret:
        text = _update_lines(text, "YOTO_CLIENT_SECRET", req.client_secret)
    _write_env_file(path, text)

    return {
        "path": ".env",
        "absolute_path": absolute,
        "exists": True,
        "action": action,
        "yoto_client_id_set": True,
        "yoto_client_secret_set": bool(req.client_secret),
        "restart_required": True,
        "message": (
            ".env written with YOTO_CLIENT_ID"
            + (" and YOTO_CLIENT_SECRET. " if req.client_secret else ". ")
            + "Restart the server for changes to take effect."
        ),
    }
