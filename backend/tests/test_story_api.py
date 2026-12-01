from pathlib import Path

from app.db import get_session
from app.main import app
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine


def make_client(tmp_path: Path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    return TestClient(app)


def test_episode_rename_delete_and_move(tmp_path: Path):
    client = make_client(tmp_path)
    try:
        saga = client.post("/api/story/sagas", json={"title": "Saga A"}).json()
        other = client.post("/api/story/sagas", json={"title": "Saga B"}).json()
        ep = client.post(f"/api/story/sagas/{saga['id']}/episodes", json={"title": "Story One"}).json()
        seg = client.post(f"/api/story/episodes/{ep['id']}/segments", json={"text": "intro"})
        assert seg.status_code == 200

        # rename + summary + status
        renamed = client.patch(f"/api/story/episodes/{ep['id']}", json={"title": "Story One Renamed", "summary": "brief", "status": "recorded"})
        assert renamed.status_code == 200, renamed.text
        body = renamed.json()
        assert body["title"] == "Story One Renamed"
        assert body["summary"] == "brief"
        assert body["status"] == "recorded"

        # move to the other saga (segments follow)
        moved = client.patch(f"/api/story/episodes/{ep['id']}", json={"saga_id": other["id"]})
        assert moved.status_code == 200, moved.text
        assert moved.json()["saga_id"] == other["id"]

        segments = client.get(f"/api/story/episodes/{ep['id']}/segments").json()
        assert len(segments) == 1

        # invalid status and blank title are rejected with 400
        bad_status = client.patch(f"/api/story/episodes/{ep['id']}", json={"status": "bogus"})
        assert bad_status.status_code == 400, bad_status.text
        bad_title = client.patch(f"/api/story/episodes/{ep['id']}", json={"title": "   "})
        assert bad_title.status_code == 400, bad_title.text

        # delete cascades segments
        deleted = client.delete(f"/api/story/episodes/{ep['id']}")
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["segments_deleted"] == 1

        again = client.delete(f"/api/story/episodes/{ep['id']}")
        assert again.status_code == 404

        moved_episodes = client.get(f"/api/story/sagas/{other['id']}/episodes").json()
        assert moved_episodes == []
    finally:
        app.dependency_overrides.clear()
