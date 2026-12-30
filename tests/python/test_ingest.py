"""Timestamps, de-duplication, field mapping and the writer's failure behaviour (no services needed)."""
import json
import time

import pytest

from test_schema import sample
from wm import influx
from wm.config import ACL, REAL, TEST, parse_topic
from wm.ingest import Processor

T0 = 1_790_000_000_000_000_000


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def rig():
    points, clock = [], Clock()
    return Processor(lambda b, t: points.append((b, t)), clock), points, clock


def feed(p, m, channel="telemetry", ns=REAL, retained=False, device="rtspark-wb01"):
    return p.handle(ns.topic(channel, device), json.dumps(m).encode(), retained)


def fields(text):
    """Field part of a line-protocol point. Quoted strings may contain spaces (but no commas here)."""
    return dict(kv.split("=", 1) for kv in text.split(" ", 1)[1].rsplit(" ", 1)[0].split(","))


def stamp(text):
    return int(text.rsplit(" ", 1)[1])


def test_arrival_time_is_utc_now_and_device_metadata_is_kept():
    points = []
    p = Processor(lambda b, t: points.append((b, t)))
    before = time.time_ns()
    assert feed(p, sample("telemetry_valid"))
    bucket, text = points[0]
    assert before <= stamp(text) <= time.time_ns()
    f = fields(text)
    assert bucket == "workbench" and f["seq"] == "7i" and f["uptime_ms"] == "35000i" and f["boot_id"] == '"0a1b2c3d"'
    assert text.startswith("workbench_telemetry,data_source=device,device_id=rtspark-wb01 ")


def test_equal_timestamps_do_not_overwrite_each_other(rig):
    p, points, clock = rig
    m = sample("telemetry_valid")
    for seq in (1, 2, 3):
        assert feed(p, {**m, "seq": seq})
    clock.t = T0 - 500_000_000                        # small clock correction
    assert feed(p, {**m, "seq": 4})
    ts = [stamp(t) for _, t in points]
    assert ts == [T0, T0 + 1, T0 + 2, T0 + 3]
    clock.t = T0 - 3_600_000_000_000                  # a large correction is followed, not fought
    assert feed(p, {**m, "seq": 5})
    assert stamp(points[-1][1]) == clock.t


def test_duplicates_gaps_and_reboots(rig):
    p, points, clock = rig
    m = sample("telemetry_valid")

    def send(seq, boot="0a1b2c3d"):
        clock.t += 10
        return feed(p, {**m, "seq": seq, "boot_id": boot, "session": f"{boot}-1"})

    assert send(10) and send(11) and not send(11) and not send(10)
    assert send(15)
    assert fields(points[-1][1])["seq_gap"] == "3i"
    assert send(13)                                   # late but new: stored, not counted as a gap
    assert fields(points[-1][1])["seq_gap"] == "0i"
    assert send(1, "ffffffff")                        # reboot: sequence restarts
    assert fields(points[-1][1])["seq_gap"] == "0i"
    assert p.counts["duplicate"] == 2 and p.counts["seq_gaps"] == 3 and p.counts["telemetry"] == 5
    for i in range(50):
        assert send(1, f"{i:08x}")
    assert len(p._seen) < 8                           # memory stays bounded over many reboots


def test_numbers_keep_one_type_and_missing_values_are_absent(rig):
    p, points, _ = rig
    m = sample("telemetry_valid")
    m["temperature_c"], m["light_lux"] = 25, 0        # JSON integers
    feed(p, m)
    f = fields(points[0][1])
    assert f["temperature_c"] == "25.0" and f["light_lux"] == "0.0" and f["proximity_raw"] == "45i"
    assert f["accel_z_g"] == "1.0" and f["cond_temp_high"] == "1i" and f["cond_light_low"] == "0i"
    assert (f["indicator_commanded"], f["indicator_actual"]) == ("1i", "0i")
    feed(p, {**sample("telemetry_invalid_sensors"), "seq": 8})
    g = fields(points[1][1])
    for k in ("temperature_c", "humidity_pct", "light_lux", "proximity_raw", "accel_x_g", "gyro_x_dps", "sound_dbfs",
              "motion_peak_g", "tilt_deg"):
        assert k in f or k == "tilt_deg"
        assert k not in g
    assert g["valid_env"] == "0i" and g["fault_count"] == "3i" and g["indicator_commanded"] == "-1i"


def test_synthetic_data_goes_to_its_own_bucket_and_tag(rig):
    p, points, _ = rig
    m = {**sample("telemetry_valid"), "src": "synthetic", "device_id": "sim-wb01"}
    assert feed(p, m, ns=TEST, device="sim-wb01")
    assert points[0][0] == "workbench_test" and "data_source=synthetic" in points[0][1]
    assert not feed(p, m, ns=REAL, device="sim-wb01")
    assert len(points) == 1 and p.counts["rejected"] == 1


def test_status_ack_and_retained_rules(rig):
    p, points, _ = rig
    assert feed(p, sample("status_online"), "status", retained=True)
    assert "online=1i,retained=1i" in points[-1][1]
    assert feed(p, sample("status_offline_will"), "status")
    assert "online=0i,retained=0i" in points[-1][1]
    assert feed(p, sample("ack_rejected"), "ack")
    assert 'result="rejected"' in points[-1][1] and 'reason="bad_json"' in points[-1][1]
    n = len(points)
    assert not feed(p, sample("ack_accepted"), "ack", retained=True)
    assert not feed(p, sample("telemetry_valid"), "telemetry", retained=True)
    assert not p.handle("bca182/other/x/telemetry", b"{}", False)
    assert not feed(p, sample("ack_accepted"), "telemetry")
    assert len(points) == n and p.counts["foreign_topic"] == 1 and p.counts["rejected"] == 3


def test_topic_parsing():
    assert parse_topic("bca182/wbmon/d1/telemetry") == (REAL, "d1", "telemetry")
    assert parse_topic("bca182-test/wbmon/d1/ack") == (TEST, "d1", "ack")
    for t in ("", "bca182/wbmon/d1", "bca182/wbmon//telemetry", "bca182/wbmon/d1/cmd/indicator",
              "bca182/wbmon/d1/telemetry/x", "bca182/wbmonx/d1/telemetry"):
        assert parse_topic(t) is None


def test_acl_is_narrow():
    cmd = REAL.topic("cmd/indicator")
    assert [u for u, (_, w) in ACL.items() if cmd in w] == ["wm-operator"]
    assert ACL["wm-ingest"][1] == []                                   # ingestion can never publish
    for user in ("wm-sim", "wm-test-operator"):
        assert all(t.startswith("bca182-test/") for side in ACL[user] for t in side)
    for user, (r, w) in ACL.items():
        assert "#" not in "".join(r + w)
        assert user == "wm-ingest" or "+" not in "".join(r + w)
        assert not set(r) & set(w)


def test_line_protocol_escaping():
    t = influx.line("m", {"a b": "x,y=z"}, {"s": 'q"\\', "i": 1, "f": 0.5, "none": None}, 5)
    assert t == 'm,a b=x\\,y\\=z s="q\\"\\\\",i=1i,f=0.5 5'
    with pytest.raises(TypeError):
        influx.line("m", {"a": "b"}, {"flag": True}, 1)


# ---- writer ---------------------------------------------------------------------------------
def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def make(send, **kw):
    return influx.Writer("t", send=send, max_delay=0.05, **kw)


def test_writer_retries_outages_and_keeps_order():
    got, calls = [], []

    def send(bucket, data):
        calls.append(bucket)
        if len(calls) == 1:
            raise ConnectionRefusedError()
        if len(calls) == 2:
            return 503
        got.extend((bucket, x) for x in data.decode().split("\n"))
        return 204

    w = make(send)
    want = [("a", f"p{i}") for i in range(5)] + [("b", "q")] + [("a", "r")]
    for item in want:
        w.put(*item)
    w.start()
    assert wait_for(lambda: w.written == 7)
    w.close()
    assert got == want and w.retries == 2 and w.dropped_full == w.dropped_bad == 0 and not w.is_alive()


def test_writer_drops_only_the_bad_point_even_if_the_database_fails_in_between():
    got, n = [], [0]

    def send(_bucket, data):
        rows = data.decode().split("\n")
        if "bad" in rows:
            return 400
        n[0] += 1
        if n[0] == 2:
            return 500                                # outage while points are sent one by one
        got.extend(rows)
        return 204

    w = make(send)
    for x in ("p0", "p1", "bad", "p2", "p3"):
        w.put("a", x)
    w.start()
    assert wait_for(lambda: w.written == 4 and w.dropped_bad == 1)
    w.close()
    assert got == ["p0", "p1", "p2", "p3"]


def test_writer_buffer_is_bounded_and_drops_the_oldest():
    def down(_b, _d):
        raise OSError()

    w = make(down, limit=10)
    for i in range(25):
        w.put("a", f"p{i}")
    assert w.pending() == 10 and w.dropped_full == 15 and w._buf[0] == ("a", "p15")
    w.start()
    assert wait_for(lambda: w.retries >= 2)
    for i in range(25, 30):
        w.put("a", f"p{i}")
    t = time.monotonic()
    w.close(timeout=0.3)
    assert time.monotonic() - t < 2.0                 # shutdown is bounded during an outage
    w.join(2)
    assert not w.is_alive()
    assert w.written == 0 and w.pending() <= 10


@pytest.mark.parametrize("code", [401, 403, 404, 429, 500])
def test_writer_keeps_data_on_configuration_and_server_errors(code):
    state = {"code": code}
    w = make(lambda _b, _d: state["code"])
    w.put("a", "p")
    w.start()
    assert wait_for(lambda: w.retries >= 1)
    state["code"] = 204
    assert wait_for(lambda: w.written == 1)
    w.close()
    assert w.dropped_bad == 0
