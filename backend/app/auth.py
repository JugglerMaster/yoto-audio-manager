import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.config import settings

basic = HTTPBasic(auto_error=False)


def ui_auth_configured() -> bool:
    return bool(settings.ui_password) and settings.app_env != "dev"


def require_ui_auth(request: Request, credentials: Optional[HTTPBasicCredentials] = Depends(basic), x_ui_token: Optional[str] = Header(default=None)):
    if not ui_auth_configured():
        return
    token = settings.ui_password
    if x_ui_token and secrets.compare_digest(x_ui_token, token):
        return
    if credentials and secrets.compare_digest(credentials.password, token):
        return
    # allow bearer for programmatic
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        provided = auth.split(" ", 1)[1]
        if secrets.compare_digest(provided, token):
            return
    raise HTTPException(status_code=401, detail="UI authentication required", headers={"WWW-Authenticate": "Basic"})


def require_mcp_auth(authorization: Optional[str] = Header(default=None)):
    token = settings.mcp_bearer_token
    if not token or token == "change-me-mcp":
        if settings.app_env == "dev":
            return
        raise HTTPException(status_code=401, detail="MCP_BEARER_TOKEN must be configured outside dev")
    if authorization != f"Bearer {token}":
        raise HTTPException(status_code=401, detail="Invalid MCP token")
