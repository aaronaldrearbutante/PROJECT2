"""Strict validation of device messages. Anything unexpected raises SchemaError(reason).

Must match src/core/wm_json.c; tests/python/test_schema.py checks messages produced by the C encoder.
"""
from __future__ import annotations

import json
import math
import re

from .config import Namespace

MAX_PAYLOAD = 2048
U32 = 0xFFFFFFFF
CONDITIONS = ("temp_high", "temp_low", "humidity_high", "humidity_low", "light_low", "object_near")
FAULTS = ("aht", "ap3216c", "icm20608", "microphone", "lcd", "matrix", "indicator")
REASONS = ("too_large", "bad_json", "unknown_field", "missing_field", "bad_version", "bad_cmd_id",
           "unsupported_action", "stale_session", "expired", "bad_expiry", "stale_queue", "duplicate",
           "output_fault", "busy")
HEALTH = ("heap_free", "heap_min", "stack_min_words", "sensor_late_max_us", "queue_drops", "log_drops",
          "i2c_errors", "mqtt_reconnects", "wifi_disconnects", "telemetry_unsent", "rejected_msgs")
COUNTERS = ("accepted", "rejected", "duplicates", "local_toggles")
HEAD = {"v", "type", "device_id", "src", "boot_id", "session"}
_BOOT = re.compile(r"[0-9a-f]{8}\Z")
_CMD_ID = re.compile(r"[A-Za-z0-9_-]{1,36}\Z")


class SchemaError(ValueError):
    """The message is not stored; str(error) is the reason."""


def _need(cond: bool, reason: str) -> None:
    if not cond:
        raise SchemaError(reason)


def _keys(obj, want: set[str], where: str) -> None:
    _need(isinstance(obj, dict), f"{where}: not an object")
    missing, extra = want - obj.keys(), obj.keys() - want
    _need(not missing, f"{where}: missing {sorted(missing)}")
    _need(not extra, f"{where}: unexpected {sorted(extra)}")


def _num(v, lo: float, hi: float, name: str) -> float:
    _need(isinstance(v, (int, float)) and not isinstance(v, bool), f"{name}: not a number")
    _need(math.isfinite(v) and lo <= v <= hi, f"{name}: out of range")
    return float(v)


def _uint(v, name: str, hi: int = U32) -> int:
    _need(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi, f"{name}: not an integer in 0..{hi}")
    return v


def _text(v, name: str, limit: int = 100) -> str:
    _need(isinstance(v, str) and len(v) <= limit and v.isprintable(), f"{name}: bad text")
    return v


def _choice(v, allowed: tuple, name: str):
    _need(any(v is a or (isinstance(v, str) and v == a) for a in allowed), f"{name}: not one of {allowed}")
    return v


def _flags(v, allowed: tuple[str, ...], name: str) -> list[str]:
    _need(isinstance(v, list) and all(isinstance(x, str) and x in allowed for x in v) and len(set(v)) == len(v),
          f"{name}: bad list")
    return v


def _measured(msg: dict, name: str, valid: bool, lo: float, hi: float) -> None:
    """A valid measurement must be a number in range; an invalid one must be null."""
    if valid:
        _num(msg[name], lo, hi, name)
    else:
        _need(msg[name] is None, f"{name}: must be null when its sensor is not valid")


def _vector(msg: dict, name: str, valid: bool, limit: float) -> None:
    v = msg[name]
    if not valid:
        _need(v is None, f"{name}: must be null when its sensor is not valid")
        return
    _need(isinstance(v, list) and len(v) == 3, f"{name}: not 3 axes")
    for x in v:
        _num(x, -limit, limit, name)


def _indicator(v) -> None:
    _keys(v, {"commanded", "requested", "actual", "source"}, "indicator")
    _choice(v["commanded"], ("ON", "OFF", None), "commanded")
    _choice(v["requested"], ("ON", "OFF"), "requested")
    _choice(v["actual"], ("ON", "OFF"), "actual")
    _choice(v["source"], ("boot", "local", "remote"), "source")


def _telemetry(m: dict) -> None:
    _keys(m, HEAD | {"seq", "uptime_ms", "temperature_c", "humidity_pct", "light_lux", "proximity_raw", "accel_g",
                     "gyro_dps", "motion", "sound_dbfs", "valid", "conditions", "faults", "indicator", "health"},
          "telemetry")
    _uint(m["seq"], "seq")
    _need(m["seq"] > 0, "seq: must start at 1")
    _uint(m["uptime_ms"], "uptime_ms")
    valid = m["valid"]
    _keys(valid, {"env", "light", "prox", "imu", "sound"}, "valid")
    _need(all(isinstance(x, bool) for x in valid.values()), "valid: not booleans")
    _measured(m, "temperature_c", valid["env"], -40, 85)
    _measured(m, "humidity_pct", valid["env"], 0, 100)
    _measured(m, "light_lux", valid["light"], 0, 25000)
    _measured(m, "proximity_raw", valid["prox"], 0, 1023)
    _need(m["proximity_raw"] is None or isinstance(m["proximity_raw"], int), "proximity_raw: not an integer")
    _vector(m, "accel_g", valid["imu"], 8.01)
    _vector(m, "gyro_dps", valid["imu"], 1000.1)
    _measured(m, "sound_dbfs", valid["sound"], -96, 6)
    mo = m["motion"]
    _keys(mo, {"active", "event", "events", "dyn_g", "peak_g", "peak_dps", "tilt_deg"}, "motion")
    _need(isinstance(mo["active"], bool) and isinstance(mo["event"], bool), "motion: flags not booleans")
    _uint(mo["events"], "motion.events")
    for name, hi in (("dyn_g", 32), ("peak_g", 32), ("peak_dps", 1800)):
        _measured(mo, name, valid["imu"], 0, hi)
    if mo["tilt_deg"] is not None:                      # null until the reference orientation is known
        _need(valid["imu"], "tilt_deg: must be null when its sensor is not valid")
        _num(mo["tilt_deg"], 0, 180.1, "tilt_deg")
    _flags(m["conditions"], CONDITIONS, "conditions")
    _flags(m["faults"], FAULTS, "faults")
    _indicator(m["indicator"])
    _keys(m["health"], set(HEALTH), "health")
    for k in HEALTH:
        _uint(m["health"][k], k)


def _status(m: dict) -> None:
    _choice(m.get("state"), ("online", "offline"), "state")
    if m["state"] == "offline":
        _keys(m, HEAD | {"state", "reason"}, "status")
        _text(m["reason"], "reason")
        return
    _keys(m, HEAD | {"state", "uptime_ms", "fw", "build", "reset", "modules", "moving", "motion_events", "faults",
                     "indicator", "commands"}, "status")
    _uint(m["uptime_ms"], "uptime_ms")
    for k in ("fw", "build", "reset", "modules"):
        _text(m[k], k)
    _need(isinstance(m["moving"], bool), "moving: not a boolean")
    _uint(m["motion_events"], "motion_events")
    _flags(m["faults"], FAULTS, "faults")
    _indicator(m["indicator"])
    _keys(m["commands"], set(COUNTERS), "commands")
    for k in COUNTERS:
        _uint(m["commands"][k], k)


def _ack(m: dict) -> None:
    _keys(m, HEAD | {"cmd_id", "action", "result", "reason", "actual", "source", "uptime_ms"}, "ack")
    _need(m["cmd_id"] is None or (isinstance(m["cmd_id"], str) and bool(_CMD_ID.match(m["cmd_id"]))), "cmd_id: invalid")
    _choice(m["action"], ("ON", "OFF", None), "action")
    _choice(m["result"], ("accepted", "rejected"), "result")
    _choice(m["actual"], ("ON", "OFF"), "actual")
    _choice(m["source"], ("boot", "local", "remote"), "source")
    _uint(m["uptime_ms"], "uptime_ms")
    if m["result"] == "accepted":
        _need(m["reason"] is None and m["cmd_id"] is not None and m["action"] == m["actual"],
              "ack: an accepted command must have an id and reach its state")
    else:
        _choice(m["reason"], REASONS, "reason")


_CHECKS = {"telemetry": _telemetry, "status": _status, "ack": _ack}


def _no_duplicates(pairs):
    out = dict(pairs)
    _need(len(out) == len(pairs), "duplicate key")
    return out


def _no_constant(name):
    raise SchemaError(f"{name} is not valid JSON")


def parse(payload: bytes, ns: Namespace, device: str, channel: str) -> dict:
    """Validate one message received on <ns.root>/<device>/<channel> and return it."""
    _need(0 < len(payload) <= MAX_PAYLOAD, "payload size")
    try:
        m = json.loads(payload.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except SchemaError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise SchemaError(f"not JSON ({type(e).__name__})") from None
    _need(isinstance(m, dict), "not an object")
    _need(HEAD <= m.keys(), "missing header fields")
    _need(isinstance(m["v"], int) and not isinstance(m["v"], bool) and m["v"] == 1, "unsupported version")
    _need(m["type"] == channel, "type does not match the topic")
    _need(m["device_id"] == device, "device_id does not match the topic")
    _need(m["src"] == ns.src, f"src must be '{ns.src}' in {ns.root}")   # keeps synthetic data out of the real bucket
    _need(isinstance(m["boot_id"], str) and bool(_BOOT.match(m["boot_id"])), "bad boot_id")
    _need(isinstance(m["session"], str) and len(m["session"]) <= 20 and
          bool(re.match(re.escape(m["boot_id"]) + r"-[0-9]{1,10}\Z", m["session"])), "bad session")
    _CHECKS[channel](m)
    return m
