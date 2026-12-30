"""SYNTHETIC end-to-end test on the local services. This is not hardware verification.

mock device (the firmware's MQTT + control code, synthetic sensors) -> Mosquitto -> ingestion
-> InfluxDB -> Grafana, plus commands/acks, security rules, and recovery from a broker, link
and database outage. It uses only the bca182-test topics and the workbench_test bucket.

Usage:  .\\workbench.ps1 smoke        (about 3 minutes; starts the services on 127.0.0.1)
Result: evidence/offline/e2e_synthetic.json
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import pathlib
import queue
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tools")]

import paho.mqtt.client as mqtt  # noqa: E402
from build_host import build_mock  # noqa: E402
from wm import influx, manage  # noqa: E402
from wm.config import GRAFANA_URL, MQTT_HOST, MQTT_PORT, REAL, TEST, load_secrets, redact  # noqa: E402
from wm.control import ControlClient, run_latency, run_malformed, run_unauthorized  # noqa: E402

PERIOD_S = 1.0
OUT = ROOT / "evidence" / "offline" / "e2e_synthetic.json"
STEADY_S = 50             # undisturbed observation; contains at least two simulated movements
results: list[dict] = []
broker_gap = [0.0, 0.0]   # wall-clock start/end of the deliberate broker outage


def check(name: str, ok, detail="") -> bool:
    results.append({"check": name, "pass": bool(ok), "detail": redact(str(detail))[:400]})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {str(detail)[:150]}", flush=True)
    return bool(ok)


def wait_for(cond, seconds: float, step: float = 0.1):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        v = cond()
        if v:
            return v
        time.sleep(step)
    return cond()


class Mock:
    def __init__(self, secrets: dict):
        env = {**os.environ, "WM_SIM_HOST": MQTT_HOST, "WM_SIM_PORT": str(MQTT_PORT), "WM_SIM_USER": "wm-sim",
               "WM_SIM_PASS": secrets["mqtt"]["wm-sim"], "WM_SIM_ROOT": TEST.root, "WM_SIM_DEVICE": TEST.device_id,
               "WM_SIM_PERIOD_MS": str(int(PERIOD_S * 1000))}
        self.p = subprocess.Popen([str(build_mock())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        self.lines: list[str] = []
        threading.Thread(target=lambda: self.lines.extend(x.rstrip() for x in self.p.stdout), daemon=True).start()

    def tell(self, word: str) -> None:
        self.p.stdin.write(word + "\n")
        self.p.stdin.flush()

    def count(self, text: str) -> int:
        return sum(text in x for x in list(self.lines))

    def quit(self) -> str:
        if self.p.poll() is None:
            self.tell("quit")
            self.p.wait(10)
        wait_for(lambda: self.count("STATS"), 2)
        return next((x for x in self.lines if x.startswith("STATS")), "")


class Recorder:
    """Independent observer of the test topics."""

    def __init__(self):
        self.tel: dict[tuple, tuple[dict, float]] = {}
        self.status: list[tuple[dict, bool]] = []

    def __call__(self, channel, m, retained):
        if channel == "telemetry" and "seq" in m:
            self.tel[(m["boot_id"], m["seq"])] = (m, time.time())
        elif channel == "status":
            self.status.append((m, retained))

    def latest(self) -> dict:
        return list(self.tel.values())[-1][0] if self.tel else {}


# ---- security ----------------------------------------------------------------------------------
def connect_code(user: str | None, password: str | None) -> str:
    got: queue.Queue = queue.Queue()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if user:
        c.username_pw_set(user, password)
    c.on_connect = lambda _c, _u, _f, rc, _p: got.put(str(rc))
    c.connect(MQTT_HOST, MQTT_PORT)
    c.loop_start()
    try:
        return got.get(timeout=5)
    finally:
        c.disconnect()
        c.loop_stop()


def delivered(secrets: dict, publisher: str, topic: str, observer: str) -> bool:
    """Does a publish by `publisher` on `topic` reach `observer`?"""
    seen, ready, marker = threading.Event(), threading.Event(), b"acl-probe"
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    sub.username_pw_set(observer, secrets["mqtt"][observer])
    sub.on_connect = lambda c, *_: c.subscribe(topic, 1)
    sub.on_subscribe = lambda *_: ready.set()
    sub.on_message = lambda _c, _u, m: seen.set() if m.payload == marker else None
    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    pub.username_pw_set(publisher, secrets["mqtt"][publisher])
    for c in (sub, pub):
        c.connect(MQTT_HOST, MQTT_PORT)
        c.loop_start()
    try:
        if not ready.wait(5):
            raise RuntimeError("the observer could not subscribe")
        pub.publish(topic, marker, qos=1).wait_for_publish(5)
        return seen.wait(1.5)
    finally:
        for c in (sub, pub):
            c.disconnect()
            c.loop_stop()


def t_security(secrets: dict) -> None:
    listen = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout.splitlines()
    for port in (1883, 8086, 3000):
        addrs = sorted({x.split()[1] for x in listen if "LISTENING" in x and x.split()[1].endswith(f":{port}")})
        check(f"port {port} listens on 127.0.0.1 only", addrs == [f"127.0.0.1:{port}"], addrs)
    check("valid credentials are accepted", connect_code("wm-sim", secrets["mqtt"]["wm-sim"]) == "Success")
    check("anonymous client is refused", connect_code(None, None) != "Success")
    check("wrong password is refused", connect_code("wm-operator", "wrong") != "Success")
    check("another user's password is refused", connect_code("wm-operator", secrets["mqtt"]["wm-sim"]) != "Success")
    check("control: an allowed publish is delivered (proves the probe works)",
          delivered(secrets, "wm-sim", TEST.topic("ack"), "wm-test-operator"))
    for user, topic, observer in (
            ("wm-sim", REAL.topic("telemetry"), "wm-ingest"), ("wm-operator", REAL.topic("telemetry"), "wm-ingest"),
            ("wm-ingest", REAL.topic("cmd/indicator"), "wm-device"),
            ("wm-test-operator", REAL.topic("cmd/indicator"), "wm-device"),
            ("wm-device", REAL.topic("cmd/indicator"), "wm-device"),
            ("wm-operator", TEST.topic("cmd/indicator"), "wm-sim")):
        check(f"ACL: {user} cannot publish {topic}", not delivered(secrets, user, topic, observer))
    check("ACL: wm-sim cannot read real telemetry", not delivered(secrets, "wm-device", REAL.topic("telemetry"), "wm-sim"))


# ---- commands --------------------------------------------------------------------------------------
def t_commands(mock: Mock, c: ControlClient, rec: Recorder) -> dict:
    check("default output state is OFF", rec.latest()["indicator"] ==
          {"commanded": None, "requested": "OFF", "actual": "OFF", "source": "boot"}, rec.latest().get("indicator"))
    for action in ("ON", "OFF", "ON"):
        ack, ms = c.command(action)
        check(f"{action}: accepted with the actual state", ack and ack["result"] == "accepted" and
              ack["actual"] == action and ack["source"] == "remote", f"{ms:.1f} ms")
    mock.tell("button")
    ok = wait_for(lambda: rec.latest()["indicator"] ==
                  {"commanded": "ON", "requested": "OFF", "actual": "OFF", "source": "local"}, 5)
    check("local button overrides the remote command (commanded ON, actual OFF)", ok, rec.latest()["indicator"])
    ack, _ = c.command("ON")
    check("a later remote command wins again (last valid action)", ack and ack["actual"] == "ON")
    mock.tell("stuck")
    time.sleep(0.3)
    ack, _ = c.command("OFF")
    check("stuck output: the ack reports the actual state, not the request",
          ack and ack["reason"] == "output_fault" and ack["actual"] == "ON", ack)
    check("stuck output is reported as a fault", wait_for(lambda: "indicator" in rec.latest()["faults"], 4))
    mock.tell("unstuck")
    time.sleep(0.3)
    ack, _ = c.command("OFF")
    check("output works again", ack and ack["result"] == "accepted" and ack["actual"] == "OFF")
    rows = run_malformed(c)
    for r in rows:
        check(f"malformed/duplicate: {r['case']}", r["pass"], f"got {r.get('got')}, actual {r.get('actual')}")
    lat = run_latency(c, 10, 0.2)
    for row in run_unauthorized(c):
        check(f"hardware security procedure: {row['case']}", row["pass"])
    check("10 command-response trials (SYNTHETIC mock on this PC, not the board)", lat["successful"] == 10,
          f"min {lat['min_ms']} median {lat['median_ms']} max {lat['max_ms']} ms")
    return lat


def operator_publish(secrets: dict, payload: bytes, retain: bool) -> None:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    c.username_pw_set(TEST.operator_user, secrets["mqtt"][TEST.operator_user])
    c.connect(MQTT_HOST, MQTT_PORT)
    c.loop_start()
    c.publish(TEST.topic("cmd/indicator"), payload, qos=1, retain=retain).wait_for_publish(5)
    c.disconnect()
    c.loop_stop()


def t_retained_and_reconnect(mock: Mock, c: ControlClient, rec: Recorder, secrets: dict) -> None:
    ack, _ = c.command("OFF")
    before = rec.latest()["session"]
    cmd = c.build("ON", "retained-attack", valid_for_ms=29000)          # still inside its validity after reconnecting
    mock.tell("netdown")
    check("link loss is noticed", wait_for(lambda: mock.count("MQTT network_down"), 5))
    operator_publish(secrets, json.dumps(cmd).encode(), retain=True)
    mock.tell("netup")
    check("a retained old command is rejected after reconnecting (stale_session)",
          wait_for(lambda: mock.count("id=retained-attack accepted=0 reason=stale_session actual=0"), 15))
    operator_publish(secrets, b"", retain=True)                         # remove the retained message
    ok = wait_for(lambda: rec.latest()["session"] != before, 10)
    check("every connection has a new session token", ok, f"{before} -> {rec.latest()['session']}")
    check("the output stayed OFF", rec.latest()["indicator"]["actual"] == "OFF")
    time.sleep(0.5)
    ack, _ = c.command("ON")
    check("re-subscribed: a new command works", ack and ack["actual"] == "ON")
    c.command("OFF")


# ---- outages -------------------------------------------------------------------------------------------
def t_broker_outage(mock: Mock, c: ControlClient, rec: Recorder) -> None:
    boot, n0, ready0 = rec.latest()["boot_id"], rec.latest()["seq"], mock.count("MQTT ready")
    broker_gap[0] = time.time()
    manage.stop_one("mosquitto")
    check("broker stopped", wait_for(lambda: not manage.port_open(MQTT_PORT), 5))
    time.sleep(3)
    mock.tell("button")
    check("local control works during the outage", wait_for(lambda: mock.lines[-1].startswith("BUTTON") or
                                                            mock.count("BUTTON actual=1") > 0, 3))
    time.sleep(5)
    manage.cmd_start(False, ("mosquitto",))
    broker_gap[1] = time.time()
    t0 = time.monotonic()
    ok = wait_for(lambda: mock.count("MQTT ready") > ready0, 40)
    check("the mock reconnected by itself", ok, f"{time.monotonic() - t0:.1f} s after the broker returned")
    ok = wait_for(lambda: rec.latest()["seq"] > n0 + 8, 40)
    last = rec.latest()
    check("same boot id, sequence continued", ok and last["boot_id"] == boot, f"seq {n0} -> {last['seq']}")
    check("the local change made offline is reported", last["indicator"]["actual"] == "ON" and
          last["indicator"]["source"] == "local", last["indicator"])
    check("unsent telemetry is counted", last["health"]["telemetry_unsent"] > 0 and last["health"]["mqtt_reconnects"] > 0,
          last["health"]["telemetry_unsent"])
    ack, _ = c.command("OFF")
    check("commands work after the outage", ack and ack["actual"] == "OFF")
    check("ingestion reconnected", wait_for(lambda: (manage.ingest_health() or {}).get("mqtt_connected"), 35))


def t_dead_link(mock: Mock, rec: Recorder) -> None:
    n, ready0 = len(rec.status), mock.count("MQTT ready")
    mock.tell("freeze")                                                 # nothing is sent, the socket stays open
    ok = wait_for(lambda: any(m["state"] == "offline" for m, _ in rec.status[n:]), 45)
    check("dead link: the broker publishes the OFFLINE last will", ok)
    mock.tell("unfreeze")
    check("dead link: the mock reconnects", wait_for(lambda: mock.count("MQTT ready") > ready0, 45))
    check("status is ONLINE again", wait_for(lambda: rec.status[-1][0]["state"] == "online", 10))


def t_database_outage(rec: Recorder, secrets: dict) -> None:
    t_up = time.time()                                  # start only when telemetry flows again after the dead link
    check("telemetry flows before the database outage",
          wait_for(lambda: any(t >= t_up for _, t in list(rec.tel.values())), 15))
    manage.stop_one("influxdb")
    check("database stopped", wait_for(lambda: not manage.port_open(8086), 10))
    t_down = time.time()

    def during() -> set:                                # messages that really arrived while the database was down
        return {k for k, (_, t) in list(rec.tel.items()) if t >= t_down}

    wait_for(lambda: len(during()) >= 4, 20)
    keys = during()
    ok = wait_for(lambda: (manage.ingest_health() or {"influx": {"pending": 0}})["influx"]["pending"] >= len(keys), 10)
    check("database stopped: ingestion keeps the points", ok and len(keys) >= 4,
          f"{len(keys)} telemetry messages; {(manage.ingest_health() or {}).get('influx')}")
    manage.cmd_start(False, ("influxdb",))
    ok = wait_for(lambda: (manage.ingest_health() or {"influx": {"pending": 9}})["influx"]["pending"] <= 1, 45)
    h = (manage.ingest_health() or {}).get("influx", {})
    check("database back: the buffer is written, nothing dropped",
          ok and not h.get("dropped_full") and not h.get("dropped_bad"), h)
    ok = wait_for(lambda: keys <= {(r["boot_id"], r["seq"]) for r in stored(secrets)}, 15, 1)
    check("telemetry from the outage is in InfluxDB", ok and keys, f"seq {sorted(k[1] for k in keys)}")


def t_steady(rec: Recorder, secrets: dict) -> None:
    """Nothing is disturbed here, so the data must be complete on every level."""
    t0 = time.time()
    time.sleep(STEADY_S)
    got = [(k, m) for k, (m, t) in list(rec.tel.items()) if t >= t0]
    seqs = [k[1] for k, _ in got]
    check(f"undisturbed {STEADY_S} s: no gap on MQTT", len(seqs) >= STEADY_S / PERIOD_S - 2 and
          seqs == list(range(seqs[0], seqs[0] + len(seqs))), f"{len(seqs)} messages, seq {seqs[0]}..{seqs[-1]}")
    want = {k for k, _ in got}
    rows: dict = {}

    def complete():
        rows.update({(r["boot_id"], r["seq"]): r for r in stored(secrets)})
        return want <= rows.keys()

    check("undisturbed: every message is in InfluxDB", wait_for(complete, 10, 1), f"{len(want & rows.keys())}/{len(want)}")
    inside = {k for k in rows if k[0] == got[0][0][0] and seqs[0] <= k[1] <= seqs[-1]}
    check("undisturbed: InfluxDB has exactly the same messages", inside == want, f"{len(inside)} stored, {len(want)} seen")
    flagged = {k for k, m in got if m["motion"]["event"]}
    in_db = {k for k in want if rows.get(k, {}).get("motion_event") == "1"}
    new = got[-1][1]["motion"]["events"] - got[0][1]["motion"]["events"]
    check("undisturbed: at least two movement events are detected and stored",
          new >= 2 and flagged == in_db and len(flagged) >= 2, f"{new} new events, {len(in_db)} flagged windows stored")


# ---- storage and dashboard ---------------------------------------------------------------------------------
def stored(secrets: dict, bucket: str = TEST.bucket, since: str = "-20m") -> list[dict]:
    rows = influx.query(
        f'from(bucket: "{bucket}") |> range(start: {since}) |> filter(fn: (r) => r._measurement == "workbench_telemetry")'
        ' |> filter(fn: (r) => contains(value: r._field, set: ["seq", "boot_id", "uptime_ms", "temperature_c", '
        '"accel_z_g", "proximity_raw", "motion_event"]))'
        ' |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")', secrets["influx_read_token"])
    return [{**r, "seq": int(r["seq"]), "t": dt.datetime.fromisoformat(r["_time"].replace("Z", "+00:00")[:26] +
             "+00:00" if len(r["_time"]) > 27 else r["_time"].replace("Z", "+00:00")).timestamp()} for r in rows]


def t_storage(rec: Recorder, secrets: dict) -> None:
    time.sleep(3)
    rows = {(r["boot_id"], r["seq"]): r for r in stored(secrets)}
    now = list(rec.tel.items())
    both = [(k, m, t) for k, (m, t) in now if k in rows]
    # After the broker restart, the recorder and the ingestion service reconnect at different
    # moments (back-off), so the recorder may see a few messages that ingestion missed.
    missing = [t for k, (_, t) in now if k not in rows]
    check("telemetry seen on MQTT is stored in InfluxDB", both and all(
        broker_gap[0] <= t <= broker_gap[1] + 35 for t in missing),
        f"{len(both)} matched, {len(missing)} seen only by the recorder (allowed only after the broker restart)")
    bad = [k for k, m, _ in both if abs(float(rows[k]["temperature_c"]) - m["temperature_c"]) > 1e-9 or
           abs(float(rows[k]["accel_z_g"]) - m["accel_g"][2]) > 1e-9 or
           int(rows[k]["proximity_raw"]) != m["proximity_raw"] or int(rows[k]["uptime_ms"]) != m["uptime_ms"]]
    check("stored values equal the published values", not bad, f"{len(both)} messages compared")
    late = max(abs(rows[k]["t"] - t) for k, _, t in both)
    check("stored UTC timestamps match the arrival time (< 1 s)", late < 1.0, f"largest difference {late * 1000:.0f} ms")
    check("all test points are tagged synthetic", all(r["data_source"] == "synthetic" for r in rows.values()))
    synth = influx.query('from(bucket: "workbench") |> range(start: 0) |> filter(fn: (r) => r.data_source != "device") '
                         '|> limit(n: 1)', secrets["influx_read_token"])
    check("the real bucket contains no synthetic data", synth == [], f"{len(synth)} rows")


def grafana(secrets: dict, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(GRAFANA_URL + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Basic " + base64.b64encode(
        f"admin:{secrets['grafana_admin_password']}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read()[:300].decode("utf-8", "replace")}


def panel_rows(secrets: dict, flux: str) -> tuple[bool, int, list]:
    """Run a panel query through Grafana: (ok, number of non-null values, last non-null values)."""
    code, d = grafana(secrets, "POST", "/api/ds/query", {"from": "now-15m", "to": "now", "queries": [
        {"refId": "A", "datasource": {"type": "influxdb", "uid": "wm-influxdb"}, "query": flux,
         "intervalMs": 1000, "maxDataPoints": 900}]})
    res = d.get("results", {}).get("A", {})
    if code != 200 or res.get("error"):
        return False, 0, [code, res.get("error") or d]
    n, last = 0, []
    for fr in res.get("frames", []):
        for col in fr["data"]["values"][1:] or fr["data"]["values"]:
            vals = [v for v in col if v is not None]
            n += len(vals)
            last += vals[-1:]
    return True, n, last


def line_steps(secrets: dict, flux: str) -> list:
    """Values of the first series for the last 40 s, with the step Grafana uses for a 15 min view."""
    _, d = grafana(secrets, "POST", "/api/ds/query", {"from": "now-40s", "to": "now", "queries": [
        {"refId": "A", "datasource": {"type": "influxdb", "uid": "wm-influxdb"}, "query": flux,
         "intervalMs": 1000, "maxDataPoints": 900}]})
    frames = d.get("results", {}).get("A", {}).get("frames", [])
    return frames[0]["data"]["values"][1] if frames and len(frames[0]["data"]["values"]) > 1 else []


def t_grafana(secrets: dict) -> None:
    try:
        urllib.request.urlopen(GRAFANA_URL + "/api/dashboards/uid/wm-real", timeout=10)
        anonymous = True
    except urllib.error.HTTPError as e:
        anonymous = e.code not in (401, 403)
    check("Grafana requires a login", not anonymous)
    code, d = grafana(secrets, "GET", "/api/datasources/uid/wm-influxdb/health")
    check("Grafana data source is healthy", code == 200 and d.get("status") == "OK", d.get("message") or d)
    # A chart draws a line only between neighbouring non-empty time steps. The undisturbed period
    # has just ended, so the steps of the last 40 s must all contain data.
    board = grafana(secrets, "GET", "/api/dashboards/uid/wm-synthetic")[1].get("dashboard", {"panels": []})
    for title in ("Temperature", "Proximity", "Commanded versus actual indicator state"):
        flux = next((p["targets"][0]["query"] for p in board["panels"] if p["title"] == title), "")
        steps = line_steps(secrets, flux)
        check(f"'{title}' has continuous steps, so a line is drawn", len(steps) >= 3 and None not in steps, steps)
    for uid, bucket, expect_data in (("wm-synthetic", "workbench_test", True), ("wm-real", "workbench", False)):
        code, d = grafana(secrets, "GET", f"/api/dashboards/uid/{uid}")
        if not check(f"dashboard {uid} is provisioned", code == 200, d.get("error", "")):
            continue
        dash = d["dashboard"]
        titled = dash["title"].startswith("SYNTHETIC") == expect_data
        check(f"dashboard {uid}: title and bucket are correct", titled and all(
            f'bucket: "{bucket}"' in t["query"] for p in dash["panels"] for t in p.get("targets", [])), dash["title"])
        for p in dash["panels"]:
            for t in p.get("targets", []):
                ok, n, last = panel_rows(secrets, t["query"])
                check(f"{uid}: query '{p['title']}'", ok and (n > 0 or not expect_data),
                      f"{n} values, last {last[:6]}" if ok else last)
        ok, n, last = panel_rows(secrets, dash["annotations"]["list"][-1]["target"]["query"])
        check(f"{uid}: movement annotation query", ok and (n > 0 or not expect_data), f"{n} values" if ok else last)
    rules: dict = {}

    def healthy():
        _, d = grafana(secrets, "GET", "/api/prometheus/grafana/api/v1/rules")
        rules.clear()
        rules.update({r["name"]: (r.get("state"), r.get("health"), r.get("lastError", "")[:60])
                      for g in d.get("data", {}).get("groups", []) for r in g["rules"]})
        return len(rules) == 4 and all(h in ("ok", "nodata") for _, h, _ in rules.values())

    check("4 alert rules evaluate without errors (also after the database outage)", wait_for(healthy, 60, 2), rules)
    check("'No current telemetry' fires while the real board is off",
          rules.get("No current telemetry", ("",))[0] == "firing", rules.get("No current telemetry"))


def main() -> int:
    started = dt.datetime.now(dt.timezone.utc)
    lat: dict = {}
    mock = None
    extra = {}
    try:
        if manage.cmd_start(False) != 0:
            raise RuntimeError("the services did not start")
        secrets = load_secrets()
        check("all services are healthy", manage.health()["all_ok"], manage.health()["services"])
        t_security(secrets)
        rec = Recorder()
        mock = Mock(secrets)
        with ControlClient(TEST, on_message=rec) as c:
            if not check("the mock device is online", c.wait_live(15) and wait_for(rec.latest, 5), mock.lines[-3:]):
                raise RuntimeError("no mock device")
            lat = t_commands(mock, c, rec)
            t_retained_and_reconnect(mock, c, rec, secrets)
            t_broker_outage(mock, c, rec)
            t_dead_link(mock, rec)
            t_database_outage(rec, secrets)
            t_steady(rec, secrets)
            t_storage(rec, secrets)
            t_grafana(secrets)
        extra["mock_statistics"] = mock.quit()
        check("the mock stopped cleanly", mock.p.returncode == 0, extra["mock_statistics"])
        h = manage.ingest_health() or {}
        extra["ingest"] = h
        check("ingestion had no internal error", h and not h["counts"].get("internal_error"), h.get("counts"))
    except (Exception, SystemExit) as e:  # noqa: BLE001 - every problem must appear in the evidence
        traceback.print_exc()
        check("the test ran to the end", False, f"{type(e).__name__}: {e}")
    finally:
        if mock and mock.p.poll() is None:
            mock.p.kill()
    failed = [r["check"] for r in results if not r["pass"]]
    report = {"label": "SYNTHETIC integration test with a mock device. NOT hardware verification.",
              "utc": started.isoformat(timespec="seconds"),
              "duration_s": round((dt.datetime.now(dt.timezone.utc) - started).total_seconds()),
              "passed": len(results) - len(failed), "failed": failed, "latency_synthetic": lat, **extra,
              "checks": results}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(redact(json.dumps(report, indent=1)) + "\n", encoding="utf-8")
    print(f"\n{report['passed']} passed, {len(failed)} failed -> {OUT.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
