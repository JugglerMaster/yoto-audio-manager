"""Scheduled Yoto player control (the "Night Plan" feature).

A schedule runs a list of Yoto actions at a fixed local time. The catalog covers
device-v2 commands (player control) and config updates (day/night ambience, volume
caps, brightness, times). `card/start` is intentionally not implemented; `stop`
(and the other commands) is the core use case.

Missed runs are skipped silently: a run is recorded and `last_run_date` marks the
local day, so a schedule never fires twice per day.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from typing import Any, Optional

from sqlmodel import Session, select

from app.config import settings
from app.models.schedule import Schedule, ScheduleRun, utcnow
from app.services.yoto import get_access_token
from app.services.yoto_client import YotoClient, YotoError

TIME_RE = re.compile(r"^(?:([01]\d|2[0-3]):([0-5]\d))$")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _now_in(tz_name: str) -> datetime:
    if tz_name:
        try:
            return datetime.now(ZoneInfo(tz_name))
        except Exception:
            pass
    return datetime.now().astimezone()


def _parse_time(value: str) -> tuple[int, int]:
    if not TIME_RE.match(value or ""):
        raise ValueError(f"Invalid time {value!r} (expected HH:MM)")
    h, m = value.split(":")
    return int(h), int(m)


def is_due(schedule: Schedule, now: Optional[datetime] = None) -> bool:
    """True when the scheduled time for `now` has passed and the schedule is enabled."""
    if not schedule.enabled:
        return False
    tz = _now_in(schedule.timezone).tzinfo
    if now is None:
        now = datetime.now(tz)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    h, m = _parse_time(schedule.time)
    then = datetime.combine(now.date(), time(h, m), tzinfo=tz)
    return now >= then


def _today_local(schedule: Schedule, now: Optional[datetime] = None) -> str:
    now = now or _now_in(schedule.timezone)
    return now.strftime("%Y-%m-%d")


def _validate_params(spec: dict, action: dict) -> dict:
    params = action.get("params") or {}
    values: dict[str, Any] = {}
    for field in spec["fields"]:
        raw = params.get(field["key"])
        if raw is None:
            if field.get("required") and field.get("default") is None:
                raise ValueError(f"Missing required field {field['key']!r}")
            raw = field.get("default")
        typ = field["type"]
        if typ == "number":
            v = float(raw)
            if field.get("min") is not None:
                v = max(field["min"], v)
            if field.get("max") is not None:
                v = min(field["max"], v)
            values[field["key"]] = int(v) if field.get("integer") else v
        elif typ == "text":
            if field.get("required") and not str(raw).strip():
                raise ValueError(f"Missing required field {field['key']!r}")
            values[field["key"]] = str(raw).strip()
        elif typ == "color":
            if not _HEX_RE.match(raw):
                raise ValueError(f"Invalid color {raw!r} (expected #rrggbb)")
            values[field["key"]] = raw.lower()
        elif typ == "time":
            if not TIME_RE.match(raw):
                raise ValueError(f"Invalid time {raw!r} (expected HH:MM)")
            values[field["key"]] = raw
        elif typ == "choice":
            if raw not in field["options"]:
                raise ValueError(f"Invalid choice {raw!r} for {field['key']}")
            values[field["key"]] = raw
        elif typ == "boolean":
            values[field["key"]] = bool(raw)
        else:  # pragma: no cover - defensive
            raise ValueError(f"Unknown field type {typ!r}")
    # Auto-brightness: when auto is true, ignore the numeric value
    if spec["key"].startswith("config_brightness") and values.get("auto"):
        values["value"] = 0
    return values


def _validate_action(action: dict) -> dict:
    spec = next((a for a in ACTION_CATALOG if a["key"] == action.get("type")), None)
    if spec is None:
        raise ValueError(f"Unknown action type {action.get('type')!r}")
    return {"type": spec["key"], "params": _validate_params(spec, action)}


def _linearize(actions: Any) -> list[dict]:
    raw = actions if isinstance(actions, list) else (json.loads(actions) if isinstance(actions, str) else [])
    out = []
    for a in raw:
        try:
            out.append(_validate_action(a))
        except Exception:
            continue
    return out


def _action_body(action: dict) -> Optional[dict]:
    """Build the REST body for a command action."""
    params = action["params"]
    if action["type"] == "volume_set":
        return {"volume": params["volume"]}
    if action["type"] == "sleep_timer_set":
        return {"seconds": params["seconds"]}
    if action["type"] == "ambients_set":
        return {"r": params["r"], "g": params["g"], "b": params["b"]}
    if action["type"] == "display_preview":
        body: dict[str, Any] = {"timeout": params["timeout"], "animated": 1 if params.get("animated") else 0}
        if params.get("uri"):
            body["uri"] = params["uri"]
        return body
    if action["type"] == "bluetooth_on" and params.get("name"):
        return {"name": params["name"]}
    if action["type"] == "bluetooth_connect" and params.get("name"):
        return {"name": params["name"]}
    return None


_CONFIG_KEY = {
    "config_hour_format": "hourFormat",
    "config_day_time": "dayTime",
    "config_night_time": "nightTime",
    "config_ambient_day": "ambientColour",
    "config_ambient_night": "nightAmbientColour",
    "config_brightness_day": "dayDisplayBrightness",
    "config_brightness_night": "nightDisplayBrightness",
    "config_max_volume_day": "maxVolumeLimit",
    "config_max_volume_night": "nightMaxVolumeLimit",
    "config_shutdown_timeout": "shutdownTimeout",
    "config_headphones_limited": "headphonesVolumeLimited",
    "config_repeat_all": "repeatAll",
}


def _config_body(action: dict) -> dict:
    params = action["params"]
    key = _CONFIG_KEY[action["type"]]
    if action["type"] in ("config_day_time", "config_night_time"):
        return {key: params["time"]}
    if action["type"] in ("config_ambient_day", "config_ambient_night"):
        return {key: params["color"]}
    if action["type"] in ("config_brightness_day", "config_brightness_night"):
        if params.get("auto"):
            return {key: "auto"}
        return {key: str(params["value"])}
    if action["type"] in ("config_max_volume_day", "config_max_volume_night"):
        return {key: str(params["volume"])}
    if action["type"] == "config_hour_format":
        return {key: str(params["format"])}
    if action["type"] == "config_shutdown_timeout":
        return {key: str(params["seconds"])}
    if action["type"] == "config_headphones_limited":
        return {key: bool(params["enabled"])}
    if action["type"] == "config_repeat_all":
        return {key: bool(params["enabled"])}
    raise ValueError(f"Unknown config action {action['type']!r}")


def normalize_schedule(schedule: Schedule) -> dict:
    try:
        devices = json.loads(schedule.devices_json or "[]")
    except Exception:
        devices = []
    return {
        "id": schedule.id,
        "name": schedule.name,
        "time": schedule.time,
        "timezone": schedule.timezone,
        "enabled": schedule.enabled,
        "devices": devices,
        "actions": _linearize(schedule.actions_json),
        "last_run_date": schedule.last_run_date,
        "created_at": schedule.created_at.isoformat() if schedule.created_at else None,
        "updated_at": schedule.updated_at.isoformat() if schedule.updated_at else None,
    }


class Scheduler:
    """Executes schedules against the Yoto device-v2 API."""

    def __init__(self, session: Session, client: Optional[YotoClient] = None) -> None:
        self.session = session
        self.client = client or YotoClient(
            login_base=settings.yoto_login_base,
            api_base=settings.yoto_api_base,
        )

    def run_schedule(self, schedule: Schedule, now: Optional[datetime] = None) -> ScheduleRun:
        token = get_access_token(self.session, self.client)
        try:
            devices = json.loads(schedule.devices_json or "[]")
        except Exception:
            devices = []
        actions = _linearize(schedule.actions_json)
        details: dict[str, dict] = {}
        status = "success"
        for device_id in devices:
            device_status = "ok"
            error: Optional[str] = None
            try:
                for action in actions:
                    spec = next(a for a in ACTION_CATALOG if a["key"] == action["type"])
                    if spec["kind"] == "command":
                        self.client.send_device_command(token, device_id, spec["path"], _action_body(action))
                    else:
                        self.client.update_device_config(token, device_id, _config_body(action))
            except Exception as exc:
                device_status = "failed"
                error = str(exc)[:500]
            details[device_id] = {"status": device_status, "error": error}
        statuses = [d["status"] for d in details.values()]
        if len(statuses) and all(s == "ok" for s in statuses):
            status = "success"
        elif statuses and all(s == "failed" for s in statuses):
            status = "failed"
        else:
            status = "partial"
        run = ScheduleRun(
            schedule_id=schedule.id or 0,
            ran_at=utcnow(),
            status=status,
            details_json=json.dumps(details, separators=(",", ":")),
        )
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)
        # Mark the day as fired even if some devices failed: failed runs are audited, not re-run.
        if schedule.id:
            schedule.last_run_date = _today_local(schedule, now)
            schedule.updated_at = utcnow()
            self.session.add(schedule)
            self.session.commit()
        return run

    def fire_due_schedules(self, now: Optional[datetime] = None) -> list[ScheduleRun]:
        runs = []
        rows = self.session.exec(select(Schedule).where(Schedule.enabled == True)).all()
        for schedule in rows:
            if not is_due(schedule, now):
                continue
            today = _today_local(schedule, now)
            if schedule.last_run_date == today:
                continue
            try:
                runs.append(self.run_schedule(schedule, now))
            except Exception:
                continue  # failing one schedule must not block the others
        return runs


# --- Action catalog ---

def _cmd_action(key, label, path, fields=None, notes=""):
    return {"key": key, "label": label, "kind": "command", "path": path, "fields": fields or [], "notes": notes}


def _config_action(key, label, config_key, fields):
    return {"key": key, "label": label, "kind": "config", "config_key": config_key, "fields": fields}


def _number(key, label, min, max, step=1, integer=True, default=None, required=False):
    return {"key": key, "label": label, "type": "number", "min": min, "max": max, "step": step, "integer": integer, "default": default, "required": required}


def _text(key, label, required=False, default=""):
    return {"key": key, "label": label, "type": "text", "required": required, "default": default}


def _color(key, label, default="#ff0000"):
    return {"key": key, "label": label, "type": "color", "required": True, "default": default}


def _time(key, label, required=True, default="07:00"):
    return {"key": key, "label": label, "type": "time", "required": required, "default": default}


def _choice(key, label, options, required=True, default=None):
    return {"key": key, "label": label, "type": "choice", "options": options, "required": required, "default": default or options[0]}


def _bool(key, label, default=False):
    return {"key": key, "label": label, "type": "boolean", "default": default}


def _brightness(key, label):
    return [
        {"key": "auto", "label": "Auto brightness", "type": "boolean", "default": False},
        _number("value", "Brightness level (0–100)", 0, 100, default=30),
    ]


ACTION_CATALOG: list[dict] = [
    _cmd_action("volume_set", "Set volume", "volume/set", [_number("volume", "Volume", 0, 100, default=50, required=True)]),
    _cmd_action("sleep_timer_set", "Set sleep timer", "sleep-timer/set", [_number("seconds", "Seconds (0 disables)", 0, 3600, default=600, required=True)]),
    _cmd_action("ambients_set", "Set ambient light color", "ambients/set", [
        _number("r", "Red", 0, 255, default=255, required=True),
        _number("g", "Green", 0, 255, default=0, required=True),
        _number("b", "Blue", 0, 255, default=0, required=True),
    ]),
    _cmd_action("card_stop", "Stop card playback", "card/stop"),
    _cmd_action("card_pause", "Pause playback", "card/pause"),
    _cmd_action("card_resume", "Resume playback", "card/resume"),
    _cmd_action("reboot", "Reboot player", "reboot"),
    _cmd_action("display_preview", "Preview display icon", "display/preview", [
        _text("uri", "Icon URI"),
        _number("timeout", "Timeout (seconds)", 1, 120, default=10, required=True),
        {"key": "animated", "label": "Animated", "type": "boolean", "default": False},
    ]),
    _cmd_action("events_request", "Request events report", "events/request"),
    _cmd_action("status_request", "Request status report", "status/request"),
    _cmd_action("bluetooth_on", "Bluetooth on", "bluetooth/on", [_text("name", "Target device name (optional)")]),
    _cmd_action("bluetooth_off", "Bluetooth off", "bluetooth/off"),
    _cmd_action("bluetooth_connect", "Bluetooth connect", "bluetooth/connect", [_text("name", "Target device name")]),
    _cmd_action("bluetooth_disconnect", "Bluetooth disconnect", "bluetooth/disconnect"),
    _cmd_action("bluetooth_delete_bond", "Bluetooth delete bond", "bluetooth/delete-bond"),
    _cmd_action("bluetooth_state", "Bluetooth state", "bluetooth/state"),
    _config_action("config_hour_format", "Hour format", "hourFormat", [_choice("format", "Format", ["12", "24"], default="24")]),
    _config_action("config_day_time", "Day mode start time", "dayTime", [_time("time", "Time", default="07:30")]),
    _config_action("config_night_time", "Night mode start time", "nightTime", [_time("time", "Time", default="22:00")]),
    _config_action("config_ambient_day", "Day ambient color", "ambientColour", [_color("color", "Color", default="#ffffff")]),
    _config_action("config_ambient_night", "Night ambient color", "nightAmbientColour", [_color("color", "Color", default="#ff0000")]),
    _config_action("config_brightness_day", "Day display brightness", "dayDisplayBrightness", _brightness("value", "Brightness")),
    _config_action("config_brightness_night", "Night display brightness", "nightDisplayBrightness", _brightness("value", "Brightness")),
    _config_action("config_max_volume_day", "Day max volume limit", "maxVolumeLimit", [_number("volume", "Volume (0–100)", 0, 100, default=60, required=True)]),
    _config_action("config_max_volume_night", "Night max volume limit", "nightMaxVolumeLimit", [_number("volume", "Volume (0–100)", 0, 100, default=10, required=True)]),
    _config_action("config_shutdown_timeout", "Shutdown timeout", "shutdownTimeout", [_number("seconds", "Seconds", 0, 3600, default=3600, required=True)]),
    _config_action("config_headphones_limited", "Headphones volume limited", "headphonesVolumeLimited", [_bool("enabled", "Limited", default=True)]),
    _config_action("config_repeat_all", "Repeat all tracks", "repeatAll", [_bool("enabled", "Enabled", default=False)]),
]


def catalog() -> list[dict]:
    """Flat list of actions for the UI dropdown."""
    return [
        {
            "key": spec["key"],
            "label": spec["label"],
            "kind": spec["kind"],
            "fields": [{k: v for k, v in f.items() if k in ("key", "label", "type", "min", "max", "options", "default", "required")} for f in spec["fields"]],
        }
        for spec in ACTION_CATALOG
    ]


def explain_action(key: str) -> Optional[dict]:
    spec = next((a for a in ACTION_CATALOG if a["key"] == key), None)
    if not spec:
        return None
    return {
        "key": spec["key"],
        "label": spec["label"],
        "kind": spec["kind"],
        "fields": [{k: v for k, v in f.items() if k in ("key", "label", "type", "min", "max", "options", "default", "required")} for f in spec["fields"]],
    }
