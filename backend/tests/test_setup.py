from pathlib import Path

import pytest
from app.api import setup as setup_api
from app.main import app
from fastapi.testclient import TestClient


@pytest.fixture
def paths(tmp_path: Path, monkeypatch):
    env_path = tmp_path / ".env"
    example_path = tmp_path / ".env.example"
    example_path.write_text(
        "APP_ENV=dev\nUI_PASSWORD=\nYOTO_CLIENT_ID=\nYOTO_CLIENT_SECRET=\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(setup_api, "resolve_env_path", lambda: env_path)
    monkeypatch.setattr(setup_api, "resolve_env_example_path", lambda: example_path)
    return env_path, example_path


@pytest.fixture(autouse=True)
def _restore_settings():
    from app.config import settings

    saved_id = settings.yoto_client_id
    saved_secret = settings.yoto_client_secret
    saved_uri = settings.yoto_redirect_uri
    yield
    settings.yoto_client_id = saved_id
    settings.yoto_client_secret = saved_secret
    settings.yoto_redirect_uri = saved_uri


def client():
    return TestClient(app)


def test_get_status_reports_missing_env_file(paths):
    env_path, _ = paths
    with client() as c:
        res = c.get("/api/setup/env-file")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["exists"] is False
    assert body["yoto_client_id_set"] is False
    assert body["yoto_client_secret_set"] is False
    assert body["absolute_path"] == str(env_path.resolve())


def test_post_creates_env_file_from_template(paths):
    env_path, _ = paths
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "my-client-id", "client_secret": "my-secret"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["action"] == "created"
    assert body["exists"] is True
    assert body["restart_required"] is False
    assert "my-client-id" not in body.values()
    assert body["yoto_client_id_set"] is True

    text = env_path.read_text(encoding="utf-8")
    assert "APP_ENV=dev" in text
    assert "YOTO_CLIENT_ID=my-client-id" in text
    assert "YOTO_CLIENT_SECRET=my-secret" in text
    assert "my-client-id" not in body["message"]
    assert (env_path.stat().st_mode & 0o777) == 0o600


def test_post_refreshes_in_process_settings(paths):
    from app.config import settings

    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "live-client-id", "client_secret": "live-secret"})
    assert res.status_code == 200, res.text
    assert settings.yoto_client_id == "live-client-id"
    assert settings.yoto_client_secret == "live-secret"


def test_post_keeps_existing_secret_in_process_settings(paths):
    from app.config import settings

    env_path, _ = paths
    env_path.write_text("APP_ENV=dev\nYOTO_CLIENT_ID=old-client-id\nYOTO_CLIENT_SECRET=keep-secret\n", encoding="utf-8")
    # simulate a server that was already running when the .env was written
    settings.yoto_client_id = "old-client-id"
    settings.yoto_client_secret = "keep-secret"

    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "new-client-id"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["yoto_client_secret_set"] is True
    assert settings.yoto_client_secret == "keep-secret"


def test_post_updates_existing_env_file_preserving_other_keys(paths):
    env_path, _ = paths
    env_path.write_text(
        "APP_ENV=dev\nUI_PASSWORD=hunter2\nYOTO_CLIENT_ID=old-client-id\n",
        encoding="utf-8",
    )
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "new-client-id"})
    assert res.status_code == 200, res.text
    assert res.json()["action"] == "updated"

    text = env_path.read_text(encoding="utf-8")
    assert "UI_PASSWORD=hunter2" in text
    assert "YOTO_CLIENT_ID=new-client-id" in text
    assert "old-client-id" not in text
    assert "YOTO_CLIENT_SECRET" not in text


def test_get_status_after_write_reports_configured_keys(paths):
    _env_path, _ = paths
    with client() as c:
        c.post("/api/setup/env-file", json={"client_id": "my-client-id", "client_secret": "s"})
        res = c.get("/api/setup/env-file")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["exists"] is True
    assert body["yoto_client_id_set"] is True
    assert body["yoto_client_secret_set"] is True
    assert "my-client-id" not in str(body)
    assert "s" != body.get("secret")


def test_post_writes_redirect_uri(paths):
    from app.config import settings

    env_path, _ = paths
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "my-client-id", "redirect_uri": "https://callback.test/auth/callback"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["yoto_redirect_uri_set"] is True

    text = env_path.read_text(encoding="utf-8")
    assert "YOTO_REDIRECT_URI=" in text
    assert "https://callback.test/auth/callback" in text
    assert settings.yoto_redirect_uri == "https://callback.test/auth/callback"


def test_post_rejects_non_https_redirect_uri(paths):
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "my-client-id", "redirect_uri": "http://localhost/callback"})
    assert res.status_code == 422, res.text


def test_post_rejects_newline_in_values(paths):
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "bad\nvalue"})
    assert res.status_code == 422, res.text


def test_template_missing_creates_minimal_env_file(paths, monkeypatch):
    env_path, _ = paths
    monkeypatch.setattr(setup_api, "resolve_env_example_path", lambda: Path("/nonexistent/missing.example"))
    with client() as c:
        res = c.post("/api/setup/env-file", json={"client_id": "my-client-id"})
    assert res.status_code == 200, res.text
    text = env_path.read_text(encoding="utf-8")
    assert "YOTO_CLIENT_ID=my-client-id" in text
