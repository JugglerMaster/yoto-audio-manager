from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from app import config
from app.db import get_session
from app.main import app
from app.models.take import Take


def test_audio_serves_take_file_with_audio_content_type(tmp_path: Path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(config.settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(config.settings, "audio_dir", tmp_path / "data" / "audio")
    app.dependency_overrides[get_session] = override_get_session

    audio_file = tmp_path / "data" / "audio" / "story.m4a"
    audio_file.parent.mkdir(parents=True, exist_ok=True)
    audio_file.write_bytes(b"audio-bytes")

    with Session(engine) as session:
        take = Take(
            title="story",
            original_filename="story.m4a",
            source_path=str(audio_file),
            sha256="deadbeef",
            size_bytes=len(b"audio-bytes"),
            imported_at=datetime.now(timezone.utc),
            transcript_status="pending",
        )
        session.add(take)
        session.commit()
        take_id = take.id

    try:
        with TestClient(app) as client:
            response = client.get(f"/api/takes/{take_id}/audio")
            assert response.status_code == 200, response.text
            assert response.headers["content-type"].startswith("audio/"), response.headers
            assert len(response.content) == len(b"audio-bytes")
    finally:
        app.dependency_overrides.clear()


def test_audio_404_for_missing_take_or_file(tmp_path: Path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(config.settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(config.settings, "audio_dir", tmp_path / "data" / "audio")
    app.dependency_overrides[get_session] = override_get_session

    with Session(engine) as session:
        take = Take(
            title="broken",
            original_filename="broken.m4a",
            source_path=str(tmp_path / "data" / "audio" / "broken.m4a"),
            sha256="deadbeef",
            size_bytes=0,
            imported_at=datetime.now(timezone.utc),
            transcript_status="pending",
        )
        session.add(take)
        session.commit()
        take_id = take.id

    try:
        with TestClient(app) as client:
            missing = client.get("/api/takes/99999/audio")
            assert missing.status_code == 404, missing.text

            no_file = client.get(f"/api/takes/{take_id}/audio")
            assert no_file.status_code == 404, no_file.text
            assert "Audio not found" in no_file.json()["detail"]
    finally:
        app.dependency_overrides.clear()
