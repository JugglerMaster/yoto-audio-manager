from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from app.db import get_session
from app.main import app
from app.models.schedule import Schedule, ScheduleRun
from app.models.yoto import YotoToken  # noqa: F401


def make_app_session(tmp_path: Path) -> Session:
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_schedule_api_lifecycle(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}")
    SQLModel.metadata.create_all(engine)

    def get_session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_session_override

    # UI auth is bypassed in dev/test via ui token unset; check helper handles it
    client = TestClient(app)
    if True:
        # catalog is available
        catalog = client.get("/api/schedules/catalog").json()
        assert any(a["key"] == "card_stop" for a in catalog)

        # create a schedule
        created = client.post(
            "/api/schedules/",
            json={
                "name": "Night plan",
                "time": "23:00",
                "timezone": "Europe/Madrid",
                "enabled": True,
                "devices": ["dev-1"],
                "actions": [
                    {"type": "card_stop", "params": {}},
                    {"type": "volume_set", "params": {"volume": 0}},
                ],
            },
        )
        assert created.status_code == 201, created.text
        schedule = created.json()
        assert schedule["name"] == "Night plan"
        assert schedule["devices"] == ["dev-1"]
        assert len(schedule["actions"]) == 2

        # list
        listed = client.get("/api/schedules/").json()
        assert any(s["name"] == "Night plan" for s in listed)

        # patch enable
        patched = client.patch(f"/api/schedules/{schedule['id']}", json={"enabled": False})
        assert patched.status_code == 200
        assert patched.json()["enabled"] is False

        # runs list (empty)
        runs = client.get(f"/api/schedules/{schedule['id']}/runs")
        assert runs.status_code == 200
        assert runs.json() == []

        # delete
        deleted = client.delete(f"/api/schedules/{schedule['id']}")
        assert deleted.status_code == 200
        assert client.get("/api/schedules/").json() == []

        # invalid device/action rejected
        bad = client.post(
            "/api/schedules/",
            json={"name": "bad", "time": "23:00", "actions": [{"type": "card_start", "params": {}}]},
        )
        assert bad.status_code == 400

    app.dependency_overrides.clear()
