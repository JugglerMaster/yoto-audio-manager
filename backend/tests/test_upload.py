from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from app import config
from app.db import get_session
from app.main import app
from app.models.take import Take  # noqa: F401


def test_upload_keeps_distinct_files_and_only_dedupes_identical_bytes(tmp_path: Path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(config.settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(config.settings, "audio_dir", tmp_path / "data" / "audio")
    app.dependency_overrides[get_session] = override_get_session
    try:
        with TestClient(app) as client:
            response = client.post("/api/takes/upload", files=[
                ("files", ("alpha.m4a", b"unique-alpha", "audio/mp4")),
                ("files", ("beta.m4a", b"unique-beta", "audio/mp4")),
                ("files", ("gamma.m4a", b"unique-gamma", "audio/mp4")),
            ])
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["imported_count"] == 3, body
            assert body["duplicate_count"] == 0, body
            assert body["error_count"] == 0, body

            duplicate = client.post("/api/takes/upload", files=[
                ("files", ("alpha-copy.m4a", b"unique-alpha", "audio/mp4")),
            ])
            assert duplicate.json()["duplicate_count"] == 1
            assert duplicate.json()["imported_count"] == 1
            assert duplicate.json()["error_count"] == 0
            same_name = client.post("/api/takes/upload", files=[
                ("files", ("clip.m4a", b"first-story")),
                ("files", ("clip.m4a", b"second-story")),
                ("files", ("clip.m4a", b"first-story")),
            ])
            same_body = same_name.json()
            assert same_body["imported_count"] == 3, same_body
            assert same_body["duplicate_count"] == 1, same_body
            assert same_body["error_count"] == 0, same_body
    finally:
        app.dependency_overrides.clear()
