"""Schema validation, including messages produced by the firmware's own C encoder."""
import copy
import json
import pathlib

import pytest

from wm.config import REAL, TEST
from wm.schema import SchemaError, parse

SAMPLES = pathlib.Path(__file__).resolve().parents[2] / ".pio" / "host" / "samples"
DEV = "rtspark-wb01"


def sample(name):
    f = SAMPLES / f"{name}.json"
    if not f.exists():
        pytest.fail("run tools/run_checks.py first: it builds and runs the C tests that write these samples")
    return json.loads(f.read_text(encoding="utf-8"))


def check(m, channel="telemetry", ns=REAL, device=DEV):
    return parse(json.dumps(m).encode(), ns, device, channel)


@pytest.mark.parametrize("name,channel", [
    ("telemetry_valid", "telemetry"), ("telemetry_invalid_sensors", "telemetry"), ("status_online", "status"),
    ("status_offline_will", "status"), ("ack_accepted", "ack"), ("ack_rejected", "ack")])
def test_messages_from_the_c_encoder_are_valid(name, channel):
    assert parse((SAMPLES / f"{name}.json").read_bytes(), REAL, DEV, channel)["type"] == channel


def test_synthetic_and_real_data_cannot_be_mixed():
    m = sample("telemetry_valid")
    with pytest.raises(SchemaError, match="src must be"):
        check(m, ns=TEST)
    m["src"] = "synthetic"
    with pytest.raises(SchemaError, match="src must be"):
        check(m)
    check(m, ns=TEST)


@pytest.mark.parametrize("path,value", [
    (("temperature_c",), 85.1), (("temperature_c",), "27"), (("temperature_c",), True), (("temperature_c",), None),
    (("humidity_pct",), -0.1), (("humidity_pct",), 100.5), (("light_lux",), -1), (("proximity_raw",), 1024),
    (("proximity_raw",), 4.5), (("accel_g",), [0, 1]), (("accel_g",), [0, 0, 9]), (("accel_g",), None),
    (("gyro_dps",), [0, 0, 1001]), (("sound_dbfs",), 20), (("seq",), 0), (("seq",), -1), (("seq",), 1.0),
    (("seq",), True), (("seq",), 2 ** 32), (("uptime_ms",), None), (("v",), 2), (("v",), True),
    (("type",), "status"), (("device_id",), "other"), (("boot_id",), "XYZ"), (("boot_id",), None),
    (("session",), "ffffffff-1"), (("session",), 5), (("valid",), {"env": True}), (("valid", "env"), 1),
    (("valid", "env"), False), (("motion", "active"), 1), (("motion", "dyn_g"), None), (("motion", "tilt_deg"), 200),
    (("conditions",), ["fire"]), (("conditions",), ["temp_high", "temp_high"]), (("faults",), "aht"),
    (("indicator", "actual"), "on"), (("indicator", "actual"), None), (("indicator", "commanded"), 0),
    (("indicator", "source"), "grafana"), (("health", "heap_free"), -5), (("health",), {}), (("motion",), [])])
def test_bad_telemetry_is_rejected(path, value):
    m = copy.deepcopy(sample("telemetry_valid"))
    target = m
    for k in path[:-1]:
        target = target[k]
    assert target[path[-1]] != value or type(target[path[-1]]) is not type(value)   # the case really changes something
    target[path[-1]] = value
    with pytest.raises(SchemaError):
        check(m)


def test_missing_and_unknown_keys_are_rejected():
    m = sample("telemetry_valid")
    for key in list(m):
        broken = {k: v for k, v in m.items() if k != key}
        with pytest.raises(SchemaError):
            check(broken)
    with pytest.raises(SchemaError, match="unexpected"):
        check({**m, "extra": 1})


@pytest.mark.parametrize("raw", [
    b"", b"not json", b"[]", b"null", b"5", b"{}", b"\xff\xfe", b"{" * 1500, b"[" * 2000, b" " * 3000,
    b'{"v":1,"v":1}', b'{"v":NaN}', b'{"v":Infinity}', b'{"v":1'])
def test_malformed_payloads_are_rejected(raw):
    with pytest.raises(SchemaError):
        parse(raw, REAL, DEV, "telemetry")


def test_nan_values_are_rejected():
    raw = json.dumps(sample("telemetry_valid")).replace("27.32", "NaN").encode()
    assert b"NaN" in raw
    with pytest.raises(SchemaError):
        parse(raw, REAL, DEV, "telemetry")
    raw = json.dumps(sample("telemetry_valid")).replace("27.32", "1e999").encode()   # parses as infinity
    with pytest.raises(SchemaError):
        parse(raw, REAL, DEV, "telemetry")


def test_ack_must_be_consistent():
    m = sample("ack_accepted")
    for change in ({"actual": "OFF"}, {"reason": "expired"}, {"cmd_id": None}, {"cmd_id": "a b"}, {"cmd_id": ""},
                   {"cmd_id": "x" * 37}, {"cmd_id": "abc\n"}, {"result": "ok"}, {"action": "BLINK"}):
        with pytest.raises(SchemaError):
            check({**m, **change}, "ack")
    r = sample("ack_rejected")
    for change in ({"reason": None}, {"reason": "because"}):
        with pytest.raises(SchemaError):
            check({**r, **change}, "ack")


def test_offline_status_has_no_extra_fields():
    m = sample("status_offline_will")
    with pytest.raises(SchemaError):
        check({**m, "indicator": {}}, "status")
    with pytest.raises(SchemaError):
        check({**m, "state": "sleeping"}, "status")
    with pytest.raises(SchemaError):
        check({k: v for k, v in m.items() if k != "state"}, "status")
