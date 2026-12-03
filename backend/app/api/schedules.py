import json
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.auth import require_ui_auth
from app.db import get_session
from app.models.schedule import Schedule, ScheduleRun, utcnow
from app.services.scheduler import Scheduler, catalog, explain_action, normalize_schedule
from app.services.yoto import get_access_token
from app.services.yoto_client import YotoClient, YotoError

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


class ScheduleAction(BaseModel):
    type: str = Field(min_length=1)
    params: dict = Field(default_factory=dict)


class ScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    time: str = Field(min_length=1, max_length=5, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    timezone: str = ""
    devices: list[str] = Field(default_factory=list)
    enabled: bool = True
    actions: list[ScheduleAction] = Field(default_factory=list)


class ScheduleUpdateRequest(BaseModel):
    name: str | None = None
    time: str | None = None
    timezone: str | None = None
    devices: list[str] | None = None
    enabled: bool | None = None
    actions: list[ScheduleAction] | None = None


def _validate(req: ScheduleCreateRequest | ScheduleUpdateRequest) -> None:
    if req.timezone:
        try:
            ZoneInfo(req.timezone)
        except Exception:
            raise ValueError(f"Unknown timezone {req.timezone!r}")
    if req.actions is not None:
        known = {spec["key"] for spec in catalog()}
        for a in req.actions:
            if a.type not in known:
                raise ValueError(f"Unknown action type {a.type!r}")


def _parse_actions(actions: list[ScheduleAction] | None) -> list[dict] | None:
    if actions is None:
        return None
    return [{"type": a.type, "params": a.params} for a in actions]


# --- Static routes (must be declared BEFORE /{schedule_id}) ---

@router.get("/catalog")
def schedule_catalog(_ui: None = Depends(require_ui_auth)):
    return list(catalog())


@router.get("/actions/{key}")
def action_info(key: str, _ui: None = Depends(require_ui_auth)):
    spec = explain_action(key)
    if spec is None:
        raise HTTPException(404, "Action not found")
    return spec


@router.get("/devices")
def list_devices(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    from app.config import settings

    client = YotoClient(login_base=settings.yoto_login_base, api_base=settings.yoto_api_base)
    try:
        token = get_access_token(session, client)
        devices = client.list_devices(token)
    except YotoError as exc:
        raise HTTPException(502, str(exc))
    return [
        {
            "device_id": d.get("deviceId"),
            "name": d.get("name") or "",
            "online": d.get("online"),
        }
        for d in devices
    ]


# --- Collection routes ---

@router.get("/")
def list_schedules(session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    rows = session.exec(select(Schedule).order_by(Schedule.updated_at.desc())).all()
    return [normalize_schedule(r) for r in rows]


@router.post("/", status_code=201)
def create_schedule(req: ScheduleCreateRequest, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    try:
        _validate(req)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    row = Schedule(
        name=req.name.strip(),
        time=req.time,
        timezone=req.timezone,
        enabled=req.enabled,
        devices_json=json.dumps(req.devices),
        actions_json=json.dumps(_parse_actions(req.actions) or []),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return normalize_schedule(row)


# --- Per-schedule routes ---

@router.get("/{schedule_id}")
def get_schedule(schedule_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    row = session.get(Schedule, schedule_id)
    if not row:
        raise HTTPException(404, "Schedule not found")
    return normalize_schedule(row)


@router.patch("/{schedule_id}")
def update_schedule(schedule_id: int, req: ScheduleUpdateRequest, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    row = session.get(Schedule, schedule_id)
    if not row:
        raise HTTPException(404, "Schedule not found")
    try:
        _validate(req)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if req.name is not None:
        row.name = req.name.strip()
    if req.time is not None:
        row.time = req.time
    if req.timezone is not None:
        row.timezone = req.timezone
    if req.enabled is not None:
        row.enabled = req.enabled
    if req.devices is not None:
        row.devices_json = json.dumps(req.devices)
    if req.actions is not None:
        row.actions_json = json.dumps(_parse_actions(req.actions) or [])
    row.updated_at = utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return normalize_schedule(row)


@router.delete("/{schedule_id}")
def delete_schedule(schedule_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    row = session.get(Schedule, schedule_id)
    if not row:
        raise HTTPException(404, "Schedule not found")
    runs = session.exec(select(ScheduleRun).where(ScheduleRun.schedule_id == schedule_id)).all()
    for r in runs:
        session.delete(r)
    session.delete(row)
    session.commit()
    return {"id": schedule_id, "deleted": True}


@router.post("/{schedule_id}/run-now")
def run_now(schedule_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    row = session.get(Schedule, schedule_id)
    if not row:
        raise HTTPException(404, "Schedule not found")
    try:
        run = Scheduler(session).run_schedule(row)
    except YotoError as exc:
        raise HTTPException(502, str(exc))
    return {"id": run.id, "schedule_id": row.id, "status": run.status, "ran_at": run.ran_at.isoformat(), "details": json.loads(run.details_json or "{}")}


@router.get("/{schedule_id}/runs")
def list_runs(schedule_id: int, session: Session = Depends(get_session), _ui: None = Depends(require_ui_auth)):
    row = session.get(Schedule, schedule_id)
    if not row:
        raise HTTPException(404, "Schedule not found")
    runs = session.exec(
        select(ScheduleRun).where(ScheduleRun.schedule_id == schedule_id).order_by(ScheduleRun.ran_at.desc()).limit(50)
    ).all()
    return [
        {"id": r.id, "status": r.status, "ran_at": r.ran_at.isoformat(), "details": json.loads(r.details_json or "{}")}
        for r in runs
    ]
