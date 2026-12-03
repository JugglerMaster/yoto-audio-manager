import json
from pathlib import Path
import urllib.parse
from urllib.parse import parse_qs
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from app import config
from app.models.take import Take  # noqa: F401
from app.models.yoto import YotoPkceAuth, YotoPublication, YotoToken  # noqa: F401
from app.services.yoto import (
    approve_publication,
    auth_status,
    complete_pkce_auth,
    create_publication_plan,
    get_access_token,
    publish_publication,
    set_refresh_token,
    start_pkce_auth,
)
from app.db import get_session
from app.services.yoto_client import YotoClient, YotoError, YotoTranscodeTimeout


def make_session(tmp_path: Path) -> Session:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def seed_take(session: Session, tmp_path: Path) -> Take:
    audio = tmp_path / "story.m4a"
    audio.write_bytes(b"fake-audio")
    take = Take(
        title="Baby Bear",
        original_filename="story.m4a",
        source_path=str(audio),
        sha256="deadbeef",
        size_bytes=len(audio.read_bytes()),
        transcript_status="done",
        transcript_text="Once upon a time",
    )
    session.add(take)
    session.commit()
    session.refresh(take)
    return take


def mock_publish_transport() -> httpx.MockTransport:
    calls: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/oauth/token":
            body = parse_qs(request.content.decode())
            assert body["grant_type"] == ["refresh_token"]
            assert body["refresh_token"] == ["refresh-1"]
            return httpx.Response(
                200,
                json={
                    "access_token": "access-1",
                    "refresh_token": "refresh-2",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "user:content:manage offline_access",
                },
            )
        if path == "/media/transcode/audio/uploadUrl":
            assert request.headers["authorization"] == "Bearer access-1"
            return httpx.Response(200, json={"upload": {"uploadUrl": "https://upload.test/audio", "uploadId": "up-1"}})
        if path == "/audio":
            calls["uploaded"] = request.content
            return httpx.Response(200)
        if path == "/media/upload/up-1/transcoded":
            return httpx.Response(
                200,
                json={
                    "transcode": {
                        "transcodedSha256": "sha-transcoded",
                        "transcodedInfo": {"duration": 42, "fileSize": 123, "format": "mp3"},
                    }
                },
            )
        if path == "/content":
            calls["content"] = json.loads(request.content)
            return httpx.Response(200, json={"card": {"cardId": "CARD1"}})
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)
    transport.calls = calls  # type: ignore[attr-defined]
    return transport


def configure_settings(monkeypatch) -> None:
    monkeypatch.setattr(config.settings, "yoto_client_id", "client-1")
    monkeypatch.setattr(config.settings, "yoto_client_secret", "secret-1")
    monkeypatch.setattr(config.settings, "yoto_login_base", "https://login.test")
    monkeypatch.setattr(config.settings, "yoto_api_base", "https://api.test")
    monkeypatch.setattr(config.settings, "yoto_transcode_timeout_seconds", 5)
    monkeypatch.setattr(config.settings, "yoto_transcode_poll_seconds", 0)


def test_publish_requires_explicit_confirm(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    take = seed_take(session, tmp_path)
    pub = create_publication_plan(session, title="Test", take_ids=[take.id])
    approve_publication(session, pub.id)

    transport = mock_publish_transport()
    client = YotoClient(client=httpx.Client(transport=transport), sleep_fn=lambda _: None)
    try:
        publish_publication(session, pub.id, confirm=False, client=client)
    except YotoError as exc:
        assert "confirm=true" in str(exc)
    else:
        raise AssertionError("publish should require confirmation")
    session.refresh(pub)
    assert pub.status == "approved"


def test_publish_staged_plan_with_mocked_yoto_api(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    take = seed_take(session, tmp_path)
    pub = create_publication_plan(session, title="Test", take_ids=[take.id], description="Mocked")
    assert pub.status == "staged"
    approve_publication(session, pub.id)

    transport = mock_publish_transport()
    client = YotoClient(client=httpx.Client(transport=transport), sleep_fn=lambda _: None)
    set_refresh_token(session, "refresh-1", client=client)
    done = publish_publication(session, pub.id, confirm=True, client=client)
    assert done.status == "created"
    assert done.card_id == "CARD1"

    content = transport.calls["content"]  # type: ignore[attr-defined]
    assert content["title"] == "Test"
    track = content["content"]["chapters"][0]["tracks"][0]
    assert track["trackUrl"] == "yoto:#sha-transcoded"
    assert track["duration"] == 42
    assert transport.calls["uploaded"] == b"fake-audio"  # type: ignore[attr-defined]

    status = auth_status(session)
    assert status["authenticated"] is True
    assert status["scope"] == "user:content:manage offline_access"


def test_pkce_auth_flow_with_mocked_yoto_api(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "https://callback.test/auth/callback")
    session = make_session(tmp_path)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            body = parse_qs(request.content.decode())
            assert body["grant_type"] == ["authorization_code"]
            assert body["client_id"] == ["client-1"]
            assert body["code"] == ["code-1"]
            assert body["redirect_uri"] == ["https://callback.test/auth/callback"]
            assert body["code_verifier"] == [session.get(YotoPkceAuth, 1).code_verifier]
            return httpx.Response(
                200,
                json={"access_token": "access-1", "refresh_token": "refresh-1", "expires_in": 3600},
            )
        raise AssertionError(f"unexpected request: {request.url}")

    client = YotoClient(client=httpx.Client(transport=httpx.MockTransport(handler)))
    started = start_pkce_auth(session)
    # authorization URL is built from the configured params
    params = parse_qs(urllib.parse.urlparse(started["authorization_url"]).query)
    assert params["response_type"] == ["code"]
    assert params["client_id"] == ["client-1"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["redirect_uri"] == ["https://callback.test/auth/callback"]
    assert params["state"] == [session.get(YotoPkceAuth, 1).state]
    pending = session.get(YotoPkceAuth, 1)
    assert pending is not None

    completed = complete_pkce_auth(session, code="code-1", state=pending.state, client=client)
    assert completed["authenticated"] is True
    assert session.get(YotoToken, 1).refresh_token == "refresh-1"
    assert session.get(YotoPkceAuth, 1) is None


def seed_token(session: Session, expires_in_seconds: int = 3600) -> YotoToken:
    row = YotoToken(
        id=1,
        access_token="access-1",
        refresh_token="refresh-1",
        scope="user:content:manage offline_access",
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def refresh_token_handler(request: httpx.Request) -> httpx.Response:
    body = parse_qs(request.content.decode())
    assert body["grant_type"] == ["refresh_token"]
    assert body["refresh_token"] == ["refresh-1"]
    return httpx.Response(
        200,
        json={"access_token": "access-2", "refresh_token": "refresh-2", "token_type": "Bearer", "expires_in": 3600},
    )


def test_create_publication_plan_requires_valid_input(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    take = seed_take(session, tmp_path)

    try:
        create_publication_plan(session, title="", take_ids=[take.id])
    except YotoError as exc:
        assert "title" in str(exc)
    else:
        raise AssertionError("empty title should be rejected")

    try:
        create_publication_plan(session, title="Test", take_ids=[])
    except YotoError as exc:
        assert "take_id" in str(exc)
    else:
        raise AssertionError("empty take_ids should be rejected")

    try:
        create_publication_plan(session, title="Test", take_ids=[999999])
    except YotoError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("missing take should be rejected")


def test_approve_publication_guards(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    take = seed_take(session, tmp_path)

    try:
        approve_publication(session, 999999)
    except YotoError as exc:
        assert "not found" in str(exc).lower()
    else:
        raise AssertionError("unknown id should be rejected")

    pub = create_publication_plan(session, title="Test", take_ids=[take.id])
    approve_publication(session, pub.id)

    try:
        approve_publication(session, pub.id)
    except YotoError as exc:
        assert "staged" in str(exc)
    else:
        raise AssertionError("already-approved publication should be rejected")


def test_upload_audio_rejects_missing_file():
    client = YotoClient(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))))
    try:
        client.upload_audio("https://upload.test/audio", Path("/does/not/exist.m4a"))
    except YotoError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("missing audio file should be rejected")


def test_request_upload_url_rejects_incomplete_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"upload": {}})

    client = YotoClient(client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        client.request_upload_url("access-1")
    except YotoError as exc:
        assert "uploadUrl" in str(exc)
    else:
        raise AssertionError("incomplete upload URL response should be rejected")


def test_wait_for_transcode_times_out():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"transcode": {}})

    client = YotoClient(client=httpx.Client(transport=httpx.MockTransport(handler)), sleep_fn=lambda _: None)
    try:
        client.wait_for_transcode("access-1", "up-1", timeout_seconds=0, poll_seconds=0)
    except YotoTranscodeTimeout as exc:
        assert "up-1" in str(exc)
    else:
        raise AssertionError("transcode without completion should time out")


def test_create_content_rejects_missing_card_id():
    client = YotoClient(
        client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"card": {}})))
    )
    try:
        client.create_content("access-1", {"title": "x", "content": {"chapters": []}})
    except YotoError as exc:
        assert "cardId" in str(exc)
    else:
        raise AssertionError("missing cardId should be rejected")


def test_get_access_token_refreshes_when_stale(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    seed_token(session, expires_in_seconds=-10)  # token already expired

    transport = httpx.MockTransport(refresh_token_handler)
    client = YotoClient(client=httpx.Client(transport=transport), sleep_fn=lambda _: None)
    token = get_access_token(session, client)
    assert token == "access-2"

    stored = session.get(YotoToken, 1)
    assert stored.access_token == "access-2"
    assert stored.refresh_token == "refresh-2"


def test_publish_publication_marks_failed_and_raises_on_timeout(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_transcode_timeout_seconds", 0)
    session = make_session(tmp_path)
    take = seed_take(session, tmp_path)
    seed_token(session)
    pub = create_publication_plan(session, title="Test", take_ids=[take.id])
    approve_publication(session, pub.id)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/media/transcode/audio/uploadUrl":
            return httpx.Response(200, json={"upload": {"uploadUrl": "https://upload.test/audio", "uploadId": "up-1"}})
        if path == "/audio":
            return httpx.Response(200)
        if path == "/media/upload/up-1/transcoded":
            return httpx.Response(200, json={"transcode": {}})
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)
    client = YotoClient(client=httpx.Client(transport=transport), sleep_fn=lambda _: None)

    try:
        publish_publication(session, pub.id, confirm=True, client=client)
    except YotoError as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("publication should fail")

    session.refresh(pub)
    assert pub.status == "failed"
    assert pub.error


def test_set_refresh_token_requires_token(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    try:
        set_refresh_token(session, "  ")
    except YotoError as exc:
        assert "required" in str(exc)
    else:
        raise AssertionError("empty refresh token should be rejected")


def test_start_pkce_auth_requires_client_id(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_client_id", "")
    session = make_session(tmp_path)
    try:
        start_pkce_auth(session)
    except YotoError as exc:
        assert "YOTO_CLIENT_ID" in str(exc)
    else:
        raise AssertionError("missing client id should be rejected")


def test_start_pkce_auth_requires_redirect_uri(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "")
    session = make_session(tmp_path)
    try:
        start_pkce_auth(session)
    except YotoError as exc:
        assert "YOTO_REDIRECT_URI" in str(exc)
    else:
        raise AssertionError("missing redirect uri should be rejected")


def test_start_pkce_auth_rejects_insecure_redirect_uri(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "http://localhost/callback")
    session = make_session(tmp_path)
    try:
        start_pkce_auth(session)
    except YotoError as exc:
        assert "https" in str(exc)
    else:
        raise AssertionError("http redirect uri should be rejected")


def test_pkce_expired_pending_is_cleared(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    session = make_session(tmp_path)
    pending = YotoPkceAuth(
        id=1,
        code_verifier="verifier-1",
        state="state-1",
        redirect_uri="https://callback.test/auth/callback",
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    session.add(pending)
    session.commit()

    try:
        complete_pkce_auth(session, code="code-1", state="state-1")
    except YotoError as exc:
        assert "expired" in str(exc)
    else:
        raise AssertionError("expired pending pkce auth should be rejected")

    assert session.get(YotoPkceAuth, 1) is None


def test_upload_audio_sends_correct_content_type(tmp_path: Path):
    import mimetypes

    audio = tmp_path / "clip.m4a"
    audio.write_bytes(b"fake-audio")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Content-Type"] == mimetypes.guess_type(audio.name)[0]
        assert request.headers["Content-Disposition"] == 'attachment; filename="clip.m4a"'
        return httpx.Response(200)

    client = YotoClient(client=httpx.Client(transport=httpx.MockTransport(handler)))
    client.upload_audio("https://upload.test/audio", audio)


def test_start_pkce_auth_replaces_existing_pending(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "https://callback.test/auth/callback")
    session = make_session(tmp_path)

    first = start_pkce_auth(session)
    first_pending = session.get(YotoPkceAuth, 1)

    started_again = start_pkce_auth(session)

    # only one pending row; it was replaced with a fresh state
    from sqlmodel import select
    rows = session.exec(select(YotoPkceAuth)).all()
    assert len(rows) == 1
    assert rows[0].state != first_pending.state
    params = parse_qs(urllib.parse.urlparse(started_again["authorization_url"]).query)
    assert params["state"] == [rows[0].state]


def test_complete_pkce_auth_rejects_state_mismatch(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "https://callback.test/auth/callback")
    session = make_session(tmp_path)

    started = start_pkce_auth(session)

    try:
        complete_pkce_auth(session, code="code-1", state="wrong-state")
    except YotoError as exc:
        assert "state mismatch" in str(exc)
    else:
        raise AssertionError("state mismatch should be rejected")


def test_auth_callback_routes_to_error_with_missing_code(tmp_path: Path):
    client = _make_callback_client(tmp_path)
    res = client.get("/auth/callback", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/?yoto_login=error&reason=missing-code"


def _make_callback_client(tmp_path: Path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'callback.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    from app.main import app
    app.dependency_overrides[get_session] = override_get_session
    return TestClient(app)


def test_auth_callback_exchanges_code_and_redirects_to_success(tmp_path: Path, monkeypatch):
    configure_settings(monkeypatch)
    monkeypatch.setattr(config.settings, "yoto_redirect_uri", "https://callback.test/auth/callback")
    client = _make_callback_client(tmp_path)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            body = parse_qs(request.content.decode())
            assert body["grant_type"] == ["authorization_code"]
            assert body["redirect_uri"] == ["https://callback.test/auth/callback"]
            return httpx.Response(
                200,
                json={"access_token": "access-1", "refresh_token": "refresh-1", "expires_in": 3600},
            )
        raise AssertionError(f"unexpected request: {request.url}")

    from app.services import yoto as yoto_service
    monkeypatch.setattr(
        yoto_service, "_new_client",
        lambda client=None: YotoClient(client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    # seed a pending row inside the override engine
    engine = create_engine(f"sqlite:///{tmp_path / 'callback.db'}", connect_args={"check_same_thread": False})
    with Session(engine) as session:
        pending = YotoPkceAuth(id=1, code_verifier="verifier-1", state="b64-1", redirect_uri="https://callback.test/auth/callback", expires_at=datetime.now(timezone.utc) + timedelta(seconds=600))
        session.add(pending)
        session.commit()

    res = client.get("/auth/callback?code=code-1&state=b64-1", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/?yoto_login=success"
