import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
from sqlmodel import Session, SQLModel, create_engine

from app.models.schedule import Schedule, ScheduleRun
from app.models.yoto import YotoToken
from app.services.scheduler import Scheduler, catalog, explain_action, is_due, normalize_schedule, _linearize
from app.services.yoto_client import YotoClient


def make_session(tmp_path: Path) -> Session:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def seed_token(session: Session) -> YotoToken:
    token = YotoToken(
        id=1,
        access_token="access-1",
        refresh_token="refresh-1",
        expires_at=datetime.now(timezone.utc).replace(hour=23, minute=59),
    )
    session.add(token)
    session.commit()
    return token


def make_client(handler) -> YotoClient:
    return YotoClient(
        login_base="https://login.yotoplay.com",
        api_base="https://api.yotoplay.com",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def due_schedule(name="night", time="23:00", devices=("dev1",), actions=None, enabled=True, tz=""):
    return Schedule(
        name=name,
        time=time,
        timezone=tz,
        enabled=enabled,
        devices_json=json.dumps(list(devices)),
        actions_json=json.dumps(actions if actions is not None else [
            {"type": "card_stop", "params": {}},
            {"type": "volume_set", "params": {"volume": 0}},
        ]),
        created_at=datetime.now(timezone.utc),
    )


def test_catalog_has_expected_actions():
    keys = {a["key"] for a in catalog()}
    assert "card_stop" in keys
    assert "volume_set" in keys
    assert "sleep_timer_set" in keys
    # card/start is intentionally NOT implemented
    assert "card_start" not in keys
    # 20-30 actions
    assert 20 <= len(catalog()) <= 30


def test_is_due_when_time_passed():
    schedule = due_schedule()
    now = datetime(2026, 12, 3, 23, 1, tzinfo=timezone.utc)
    assert is_due(schedule, now)


def test_is_not_due_when_time_future():
    schedule = due_schedule()
    now = datetime(2026, 12, 3, 22, 59, tzinfo=timezone.utc)
    assert not is_due(schedule, now)


def test_is_not_due_when_disabled():
    schedule = due_schedule(enabled=False)
    now = datetime(2026, 12, 3, 23, 1, tzinfo=timezone.utc)
    assert not is_due(schedule, now)


def test_linearize_clamps_and_validates():
    actions = [
        {"type": "volume_set", "params": {"volume": 250}},
        {"type": "ambients_set", "params": {"r": 500, "g": -1, "b": 10}},
        {"type": "config_hour_format", "params": {"format": "25"}},
        {"type": "volume_set", "params": {"volume": "not-a-number"}},
        {"type": "nonsense", "params": {}},
    ]
    out = _linearize(actions)
    assert out[0]["params"]["volume"] == 100
    assert out[1]["params"]["r"] == 255
    assert out[1]["params"]["g"] == 0
    assert len(out) == 2  # invalid actions dropped silently


def test_normalize_schedule():
    # use a plain Schedule in-memory
    schedule = due_schedule()
    schedule.id = 1
    schedule.last_run_date = "2026-12-03"
    out = normalize_schedule(schedule)
    assert out["name"] == "night"
    assert out["devices"] == ["dev1"]
    assert out["actions"][0]["type"] == "card_stop"


def test_run_schedule_sends_commands_and_audits(tmp_path):
    calls = []

    def handler(request):
        calls.append((request.url.path, request.content.decode()))
        return httpx.Response(200, json={"status": "ok"})

    session = make_session(tmp_path)
    seed_token(session)
    schedule = due_schedule()
    session.add(schedule)
    session.commit()

    client = make_client(handler)
    scheduler = Scheduler(session, client)
    run = scheduler.run_schedule(schedule)

    assert run.status == "success"
    paths = [p for p, _ in calls]
    assert any("/device-v2/dev1/command/card/stop" in p for p in paths)
    assert any("/device-v2/dev1/command/volume/set" in p for p in paths)
    assert schedule.last_run_date is not None
    runs = session.exec(__import__("sqlmodel", fromlist=["select"]).select(ScheduleRun)).all()
    assert len(runs) == 1


def test_run_schedule_partial_failure_continues_and_audits(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if "dev2" in request.url.path:
            return httpx.Response(400, json={"status": "error"})
        return httpx.Response(200, json={"status": "ok"})

    session = make_session(tmp_path)
    seed_token(session)
    schedule = due_schedule(devices=("dev1", "dev2"), actions=[{"type": "card_stop", "params": {}}])
    session.add(schedule)
    session.commit()

    client = make_client(handler)
    run = Scheduler(session, client).run_schedule(schedule)

    assert run.status == "partial"
    details = json.loads(run.details_json)
    assert details["dev1"]["status"] == "ok"
    assert details["dev2"]["status"] == "failed"


def test_fire_due_schedules_records_once(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"status": "ok"})

    session = make_session(tmp_path)
    seed_token(session)
    schedule = due_schedule(time="23:00")
    session.add(schedule)
    session.commit()

    client = make_client(handler)
    scheduler = Scheduler(session, client)
    now = datetime(2026, 12, 3, 23, 30)  # not tz-aware; local naive works for tests
    runs = scheduler.fire_due_schedules(now=now)
    assert len(runs) == 1

    # second call with same now: already fired today
    runs2 = scheduler.fire_due_schedules(now=now)
    assert runs2 == []


def test_action_info_returns_fields():
    assert explain_action("volume_set")["kind"] == "command"
    assert explain_action("nonsense") is None
