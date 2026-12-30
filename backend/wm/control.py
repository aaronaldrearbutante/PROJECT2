"""Authenticated MQTT command client (library and CLI).

    python -m wm.control on            send ON and wait for the acknowledgment
    python -m wm.control off
    python -m wm.control latency       at least 10 trials: min / median / max
    python -m wm.control malformed     send invalid commands; all must be rejected with no state change
    python -m wm.control watch         print live messages
Add --test to talk to the mock device (synthetic namespace) instead of the board.

A command needs the device's session token and uptime. Both are taken from a LIVE message (not
a retained one), so the client may wait up to one telemetry period before the first command.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import queue
import statistics
import sys
import threading
import time
import uuid

import paho.mqtt.client as mqtt

from . import schema
from .config import MQTT_HOST, MQTT_PORT, REAL, TEST, TELEMETRY_PERIOD_S, Namespace, load_secrets, parse_topic

VALID_FOR_MS = 8000
U32 = 0x100000000


class ControlClient:
    """Connected operator. Never publishes retained messages."""

    def __init__(self, ns: Namespace, password: str | None = None, on_message=None):
        self.ns, self._user_cb = ns, on_message
        self._ready, self._live = threading.Event(), threading.Event()
        self._lock = threading.Lock()
        self._waiting: dict[str | None, queue.Queue] = {}
        self._session = ""
        self._uptime = (0, 0.0)                         # (device ms, local monotonic time)
        self.indicator: dict | None = None
        self.error = ""
        self.disconnects = 0                            # unexpected losses of THIS client's connection
        c = self._c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"{ns.operator_user}-{uuid.uuid4().hex[:8]}", clean_session=True)
        c.username_pw_set(ns.operator_user, password or load_secrets()["mqtt"][ns.operator_user])
        c.on_connect, c.on_subscribe, c.on_message = self._on_connect, self._on_subscribe, self._on_message
        c.on_disconnect = self._on_disconnect
        c.reconnect_delay_set(1, 10)

    # ---- connection
    def _on_disconnect(self, _c, _u, _f, rc, _p):
        if rc.is_failure:
            self.disconnects += 1
            self._live.clear()                          # session and uptime may be outdated now

    def __enter__(self) -> "ControlClient":
        try:
            self._c.connect(MQTT_HOST, MQTT_PORT, keepalive=20)
        except OSError as e:
            raise SystemExit(f"Cannot reach the broker ({type(e).__name__}). Run:  .\\workbench.ps1 start") from None
        self._c.loop_start()
        if not self._ready.wait(5) or self.error:
            self.__exit__()
            raise SystemExit(f"Broker connection failed: {self.error or 'timeout'}")
        return self

    def __exit__(self, *_):
        self._c.disconnect()
        self._c.loop_stop()

    def _on_connect(self, c, _u, _f, rc, _p):
        if rc.is_failure:
            self.error = str(rc)
            self._ready.set()
            return
        c.subscribe([(self.ns.topic(x), 1) for x in ("ack", "status", "telemetry")])

    def _on_subscribe(self, _c, _u, _mid, codes, _p):
        if any(x.is_failure for x in codes):
            self.error = f"subscription refused: {codes}"
        self._ready.set()

    def _on_message(self, _c, _u, msg):
        t = time.perf_counter()                         # receive time for the latency measurement
        where = parse_topic(msg.topic)
        if where is None:
            return
        try:
            m = schema.parse(msg.payload, *where)
        except schema.SchemaError as e:
            if self._user_cb:
                self._user_cb(where[2], {"invalid": str(e)}, msg.retain)
            return
        if where[2] == "ack":
            with self._lock:
                q = self._waiting.get(m["cmd_id"])
            if q:
                q.put((t, m))
        elif m.get("state") == "offline":
            self._live.clear()
        elif not msg.retain:
            with self._lock:
                self._session, self._uptime = m["session"], (m["uptime_ms"], time.monotonic())
                self.indicator = m["indicator"]
            self._live.set()
        if self._user_cb:
            self._user_cb(where[2], m, msg.retain)

    # ---- commands
    def wait_live(self, timeout: float = 3 * TELEMETRY_PERIOD_S) -> bool:
        """True once the device has published something since this client connected."""
        return self._live.wait(timeout)

    def build(self, action: str, cmd_id: str | None = None, valid_for_ms: int = VALID_FOR_MS, **override) -> dict:
        with self._lock:
            session, (up, at) = self._session, self._uptime
        now = up + int((time.monotonic() - at) * 1000)
        return {"v": 1, "cmd_id": cmd_id or uuid.uuid4().hex, "action": action, "session": session,
                "expires_uptime_ms": (now + valid_for_ms) % U32, **override}

    def send(self, cmd: dict | bytes, cmd_id: str | None, timeout: float = 5.0) -> tuple[dict | None, float]:
        """Publish and wait for the correlated ack. Returns (ack or None, latency in ms).

        Latency = from just before the publish call to the arrival of the ack in this client.
        None means UNKNOWN, not failed: the device may have acted. Check its status, or retry
        with the SAME cmd_id (the device answers "duplicate" if it was already applied)."""
        payload = cmd if isinstance(cmd, bytes) else json.dumps(cmd, separators=(",", ":")).encode()
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._waiting[cmd_id] = q
        try:
            t0 = time.perf_counter()
            self._c.publish(self.ns.topic("cmd/indicator"), payload, qos=1, retain=False)
            t1, ack = q.get(timeout=timeout)
            return ack, (t1 - t0) * 1000.0
        except queue.Empty:
            return None, float("nan")
        finally:
            with self._lock:
                self._waiting.pop(cmd_id, None)

    def command(self, action: str, timeout: float = 5.0, **kw) -> tuple[dict | None, float]:
        cmd = self.build(action, **kw)
        return self.send(cmd, cmd["cmd_id"], timeout)


# ---- procedures used by the CLI, the integration test and the hardware session -------------
def run_unauthorized(c: ControlClient) -> list[dict]:
    """Exercise broker authentication and publish ACLs using valid, unretained ON payloads.

    MQTT 5 returns an explicit rejection reason. A timeout is a failed test, never proof
    of rejection. Credentials stay in process memory and are never returned in evidence.
    """
    rows = []
    off, _ = c.command("OFF")
    rows.append({"case": "security precondition OFF", "pass": bool(
        off and off["result"] == "accepted" and off["actual"] == "OFF")})
    if not rows[-1]["pass"]:
        return rows
    for label, user, password in (("anonymous login denied", None, None),
                                  ("wrong password denied", c.ns.operator_user, "invalid-review-password")):
        replies = queue.Queue()
        probe = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
        if user:
            probe.username_pw_set(user, password)
        probe.on_connect = lambda _c, _u, _f, rc, _p: replies.put(rc)
        ok = False
        try:
            probe.connect(MQTT_HOST, MQTT_PORT)
            probe.loop_start()
            reason = replies.get(timeout=5)
            ok = reason.value in (0x86, 0x87)
        except (OSError, queue.Empty):
            pass
        finally:
            probe.disconnect()
            probe.loop_stop()
        rows.append({"case": label, "pass": ok})

    connected, published = queue.Queue(), queue.Queue()
    probe = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    probe.username_pw_set("wm-ingest", load_secrets()["mqtt"]["wm-ingest"])
    probe.on_connect = lambda _c, _u, _f, rc, _p: connected.put(rc)
    probe.on_publish = lambda _c, _u, _mid, rc, _p: published.put(rc)
    denied = False
    try:
        probe.connect(MQTT_HOST, MQTT_PORT)
        probe.loop_start()
        if not connected.get(timeout=5).is_failure:
            payload = json.dumps(c.build("ON")).encode()
            probe.publish(c.ns.topic("cmd/indicator"), payload, qos=1, retain=False)
            denied = published.get(timeout=5).value == 0x87
    except (OSError, queue.Empty):
        pass
    finally:
        probe.disconnect()
        probe.loop_stop()
    rows.append({"case": "read-only user cannot publish a valid ON command", "pass": denied})
    # Positive control: proves the board still receives authorized commands after the probes.
    for action in ("ON", "OFF"):
        ack, _ = c.command(action)
        rows.append({"case": f"authorized {action} after security probes", "pass": bool(
            ack and ack["result"] == "accepted" and ack["actual"] == action)})
    return rows


def malformed_cases(c: ControlClient) -> list[tuple[str, dict | bytes, str | None, str]]:
    """(name, payload, cmd_id expected in the ack, expected reason)."""
    i = [f"bad-{n}-{uuid.uuid4().hex[:8]}" for n in range(8)]
    missing = c.build("ON", i[2])
    del missing["expires_uptime_ms"]
    return [
        ("not JSON", b"ON", None, "bad_json"),
        ("empty payload", b"", None, "bad_json"),
        ("300 bytes", b"x" * 300, None, "too_large"),
        ("unsupported action", c.build("BLINK", i[0]), i[0], "unsupported_action"),
        ("lower-case action", c.build("on", i[1]), i[1], "unsupported_action"),
        ("missing field", missing, i[2], "missing_field"),
        ("unknown field", {**c.build("ON", i[3]), "gpio": 12}, i[3], "unknown_field"),
        ("wrong version", c.build("ON", i[4], v=2), i[4], "bad_version"),
        ("old session", c.build("ON", i[5], session="00000000-1"), i[5], "stale_session"),
        ("expired", c.build("ON", i[6], valid_for_ms=-1000), i[6], "expired"),
        ("validity too long", c.build("ON", i[7], valid_for_ms=120000), i[7], "bad_expiry"),
        ("invalid id", c.build("ON", "bad id!"), None, "bad_cmd_id"),
    ]


def run_malformed(c: ControlClient) -> list[dict]:
    """Start from OFF; every case asks for ON (or is garbage), must be rejected, and must leave OFF."""
    first, _ = c.command("OFF")
    rows = [{"case": "precondition OFF", "pass": bool(first and first["result"] == "accepted")}]
    for name, payload, ack_id, reason in malformed_cases(c):
        ack, _ = c.send(payload, ack_id)
        ok = bool(ack and ack["result"] == "rejected" and ack["reason"] == reason and ack["actual"] == "OFF")
        rows.append({"case": name, "expected": reason, "got": ack["reason"] if ack else "no ack",
                     "actual": ack["actual"] if ack else None, "pass": ok})
    cmd = c.build("ON")
    a1, _ = c.send(cmd, cmd["cmd_id"])
    a2, _ = c.send(cmd, cmd["cmd_id"])
    rows.append({"case": "duplicate id", "expected": "duplicate", "got": a2["reason"] if a2 else "no ack",
                 "actual": a2["actual"] if a2 else None,
                 "pass": bool(a1 and a2 and a1["result"] == "accepted" and a2["reason"] == "duplicate"
                              and a2["actual"] == "ON")})
    c.command("OFF")
    return rows


def run_latency(c: ControlClient, trials: int, pause_s: float = 0.5) -> dict:
    """Alternating ON/OFF. A trial succeeds only if its own ack reports the requested ACTUAL state.
    Failed trials are listed and never replaced."""
    if trials < 10:
        raise SystemExit("The assignment requires at least 10 trials.")
    rows = []
    for n in range(trials):
        action = "ON" if n % 2 == 0 else "OFF"
        ack, ms = c.command(action)
        ok = bool(ack and ack["result"] == "accepted" and ack["actual"] == action)
        rows.append({"trial": n + 1, "action": action, "ok": ok, "latency_ms": round(ms, 2) if ok else None,
                     "actual": ack["actual"] if ack else None, "reason": ack["reason"] if ack else "no ack"})
        time.sleep(pause_s)
    good = [r["latency_ms"] for r in rows if r["ok"]]
    return {"definition": "client publish call -> correlated acknowledgment of the actual state received by the client",
            "source": c.ns.src, "trials": trials, "successful": len(good),
            "min_ms": min(good) if good else None,
            "median_ms": round(statistics.median(good), 2) if good else None,
            "max_ms": max(good) if good else None, "rows": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="workbench.ps1 command", description="MQTT command client")
    ap.add_argument("what", choices=["on", "off", "latency", "malformed", "watch"])
    ap.add_argument("--test", action="store_true", help="use the mock device (synthetic namespace)")
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--seconds", type=float, default=30, help="watch duration")
    ap.add_argument("--out", help="also write the result as JSON")
    a = ap.parse_args(argv)
    ns = TEST if a.test else REAL
    print(f"target: {ns.topic('cmd/indicator')} ({'SYNTHETIC mock device' if a.test else 'real board'})")

    if a.what == "watch":
        def show(channel, m, retained):
            print(f"{dt.datetime.now():%H:%M:%S} {channel}{' (retained)' if retained else ''} {json.dumps(m)}", flush=True)
        with ControlClient(ns, on_message=show):
            time.sleep(a.seconds)
        return 0

    with ControlClient(ns) as c:
        if not c.wait_live():
            print("No live message from the device within 15 s: it is offline. Nothing was sent.")
            return 3
        if a.what in ("on", "off"):
            ack, ms = c.command(a.what.upper())
            if ack is None:
                print("NO ACKNOWLEDGMENT within 5 s: the result is unknown. Check the indicator and the status.")
                return 4
            print(f"{ack['result']}  actual={ack['actual']}  reason={ack['reason']}  cmd_id={ack['cmd_id']}  {ms:.1f} ms")
            return 0 if ack["result"] == "accepted" else 5
        if a.what == "latency":
            res = run_latency(c, a.trials)
            for r in res["rows"]:
                print(r)
            print(f"{res['successful']}/{res['trials']} ok   min {res['min_ms']}  median {res['median_ms']}  "
                  f"max {res['max_ms']} ms")
            ok = res["successful"] == res["trials"]
        else:
            rows = run_malformed(c)
            for r in rows:
                print(r)
            ok = all(r["pass"] for r in rows)
            res = {"source": ns.src, "pass": ok, "rows": rows}
    if a.out:
        res["utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
