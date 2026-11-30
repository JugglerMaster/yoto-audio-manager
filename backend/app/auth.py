import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.config import settings

basic = HTTPBasic(auto_error=False)


def ui_auth_configured() -> bool:
    return bool(settings.ui_password) and settings.ui_password != "change-me-ui"


def _ui_token_ok(request: Request, credentials: Optional[HTTPBasicCredentials], x_ui_token: Optional[str]) -> bool:
    token = settings.ui_password
    if not token or token == "change-me-ui":
        return settings.app_env == "dev"
    if x_ui_token and secrets.compare_digest(x_ui_token, token):
        return True
    if credentials and secrets.compare_digest(credentials.password, token):
        return True
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        provided = auth.split(" ", 1)[1]
        if secrets.compare_digest(provided, token):
            return True
    return False


def require_ui_auth(request: Request, credentials: Optional[HTTPBasicCredentials] = Depends(basic), x_ui_token: Optional[str] = Header(default=None)):
    if settings.app_env == "dev" and not ui_auth_configured():
        return
    if _ui_token_ok(request, credentials, x_ui_token):
        return
    if not settings.ui_password or settings.ui_password == "change-me-ui":
        if settings.app_env != "dev":
            raise HTTPException(status_code=401, detail="UI_PASSWORD must be configured outside dev")
        return
    # For browser fetch, avoid Basic popup; frontend handles 401.
    accept = request.headers.get("accept", "")
    if "text/html" in accept:
        raise HTTPException(status_code=401, detail="UI authentication required", headers={"WWW-Authenticate": "Basic"})
    raise HTTPException(status_code=401, detail="UI authentication required")


def require_mcp_auth(authorization: Optional[str] = Header(default=None)):
    token = settings.mcp_bearer_token
    if not token or token == "change-me-mcp":
        if settings.app_env == "dev":
            return
        raise HTTPException(status_code=401, detail="MCP_BEARER_TOKEN must be configured outside dev")
    if authorization != f"Bearer {token}":
        raise HTTPException(status_code=401, detail="Invalid MCP token")
