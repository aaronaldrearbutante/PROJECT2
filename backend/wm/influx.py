"""InfluxDB 2.x line protocol, message mapping, buffered writer and CSV query helper (stdlib only)."""
from __future__ import annotations

import collections
import csv
import http.client
import io
import json
import logging
import threading
import urllib.error
import urllib.parse
import urllib.request

from .config import INFLUX_ORG, INFLUX_URL, Namespace
from .schema import CONDITIONS, COUNTERS, HEALTH

log = logging.getLogger("influx")
ONOFF = {"OFF": 0, "ON": 1, None: -1}          # commanded: -1 = no remote command since boot


def _tag(s: str) -> str:
    return s.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")


def _field(v) -> str:
    if isinstance(v, bool):
        raise TypeError("store flags as 0/1 integers")
    if isinstance(v, int):
        return f"{v}i"
    if isinstance(v, float):
        return repr(v)
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def line(measurement: str, tags: dict, fields: dict, ts_ns: int) -> str:
    """One point. None fields are left out, so a missing reading is a gap and never a zero."""
    t = ",".join(f"{k}={_tag(v)}" for k, v in sorted(tags.items()))
    f = ",".join(f"{k}={_field(v)}" for k, v in fields.items() if v is not None)
    return f"{measurement},{t} {f} {ts_ns}"


def _common(m: dict) -> dict:
    return {"boot_id": m["boot_id"], "session": m["session"]}


def _indicator(i: dict) -> dict:
    return {"indicator_commanded": ONOFF[i["commanded"]], "indicator_requested": ONOFF[i["requested"]],
            "indicator_actual": ONOFF[i["actual"]], "indicator_source": i["source"]}


def _f(v) -> float | None:
    return None if v is None else float(v)       # 25 and 25.0 must have the same InfluxDB type


def telemetry_fields(m: dict, seq_gap: int) -> dict:
    out = {**_common(m), "seq": m["seq"], "uptime_ms": m["uptime_ms"], "seq_gap": seq_gap}
    for k in ("temperature_c", "humidity_pct", "light_lux", "sound_dbfs"):
        out[k] = _f(m[k])
    out["proximity_raw"] = m["proximity_raw"]
    for key, prefix, unit in (("accel_g", "accel", "g"), ("gyro_dps", "gyro", "dps")):
        for axis, v in zip("xyz", m[key] or (None, None, None)):
            out[f"{prefix}_{axis}_{unit}"] = _f(v)
    mo = m["motion"]
    for k in ("dyn_g", "peak_g", "peak_dps"):
        out[f"motion_{k}"] = _f(mo[k])
    out["tilt_deg"] = _f(mo["tilt_deg"])
    out.update(motion_active=int(mo["active"]), motion_event=int(mo["event"]), motion_events=mo["events"])
    out.update({f"valid_{k}": int(v) for k, v in m["valid"].items()})
    out.update({f"cond_{k}": int(k in m["conditions"]) for k in CONDITIONS})
    out.update(fault_count=len(m["faults"]), faults=" ".join(m["faults"]) or "none")
    out.update(_indicator(m["indicator"]))
    out.update({f"health_{k}": m["health"][k] for k in HEALTH})
    return out


def status_fields(m: dict, retained: bool) -> dict:
    out = {**_common(m), "online": int(m["state"] == "online"), "retained": int(retained)}
    if m["state"] == "offline":
        return {**out, "reason": m["reason"]}
    out.update({k: m[k] for k in ("uptime_ms", "fw", "build", "reset", "modules", "motion_events")})
    out.update(moving=int(m["moving"]), fault_count=len(m["faults"]), faults=" ".join(m["faults"]) or "none")
    out.update(_indicator(m["indicator"]))
    out.update({f"cmd_{k}": m["commands"][k] for k in COUNTERS})
    return out


def ack_fields(m: dict) -> dict:
    return {**_common(m), "cmd_id": m["cmd_id"] or "none", "action": m["action"] or "none", "result": m["result"],
            "reason": m["reason"] or "none", "accepted": int(m["result"] == "accepted"),
            "actual": ONOFF[m["actual"]], "source": m["source"], "uptime_ms": m["uptime_ms"]}


def point(ns: Namespace, channel: str, fields: dict, device: str, ts_ns: int) -> str:
    return line(f"workbench_{channel}", {"device_id": device, "data_source": ns.src}, fields, ts_ns)


# ---- HTTP --------------------------------------------------------------------------------
def request(method: str, path: str, token: str | None, body: bytes | None = None, ctype: str = "application/json",
            timeout: float = 10.0, base: str = INFLUX_URL, accept: str = "application/json") -> tuple[int, bytes]:
    req = urllib.request.Request(base + path, data=body, method=method,
                                 headers={"Content-Type": ctype, "Accept": accept})
    if token:
        req.add_header("Authorization", f"Token {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def query(flux: str, token: str) -> list[dict]:
    """Run a Flux query; returns the rows as dictionaries of strings."""
    body = json.dumps({"query": flux, "type": "flux"}).encode()
    code, raw = request("POST", "/api/v2/query?" + urllib.parse.urlencode({"org": INFLUX_ORG}), token, body,
                        accept="application/csv", timeout=30)
    if code != 200:
        raise RuntimeError(f"InfluxDB query failed: HTTP {code} {raw[:200]!r}")
    rows: list[dict] = []
    for block in raw.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
        if block.strip():
            rows += list(csv.DictReader(io.StringIO(block.strip("\n"))))
    return rows


class Writer(threading.Thread):
    """Background writer. Failure behaviour:

    * connection error, 429, 5xx, 401/403/404: keep the points and retry after 1, 2, 4 ... 30 s;
    * another 4xx (bad data): resend the batch point by point and drop only the refused points;
    * the buffer holds `limit` points (about 11 h of 5 s telemetry); when full, the OLDEST
      points are dropped and counted. The buffer is in memory, so stopping the service during
      a database outage loses it.
    Timestamps are assigned before buffering, so late writes keep the correct time.
    """

    def __init__(self, token: str, limit: int = 10000, send=None, max_delay: float = 30.0):
        super().__init__(name="influx-writer", daemon=True)
        self.token, self.limit, self.max_delay = token, limit, max_delay
        self._send = send or self._http
        self._buf: collections.deque[tuple[str, str]] = collections.deque()
        self._cv = threading.Condition()
        self._stop_requested = False
        self._abort = threading.Event()
        self.written = self.dropped_full = self.dropped_bad = self.retries = 0
        self.last_error = ""

    def _http(self, bucket: str, data: bytes) -> int:
        q = urllib.parse.urlencode({"org": INFLUX_ORG, "bucket": bucket, "precision": "ns"})
        code, body = request("POST", f"/api/v2/write?{q}", self.token, data, "text/plain; charset=utf-8")
        if code != 204:
            self.last_error = f"HTTP {code} {body[:160].decode('utf-8', 'replace')}"
        return code

    def put(self, bucket: str, text: str) -> None:
        with self._cv:
            if len(self._buf) >= self.limit:
                self._buf.popleft()
                self.dropped_full += 1
            self._buf.append((bucket, text))
            self._cv.notify()

    def pending(self) -> int:
        with self._cv:
            return len(self._buf)

    def _take(self, n: int = 500) -> list[tuple[str, str]]:
        """Remove up to n consecutive points of one bucket; waits for data."""
        with self._cv:
            while not self._buf and not self._stop_requested:
                self._cv.wait(1.0)
            out: list[tuple[str, str]] = []
            while self._buf and len(out) < n and (not out or self._buf[0][0] == out[0][0]):
                out.append(self._buf.popleft())
            return out

    def _put_back(self, batch: list[tuple[str, str]]) -> None:
        with self._cv:
            room = max(self.limit - len(self._buf), 0)
            lost = max(len(batch) - room, 0)
            self.dropped_full += lost
            self._buf.extendleft(reversed(batch[lost:]))

    def _try(self, batch: list[tuple[str, str]]) -> bool:
        """True = handled (written or refused as bad data); False = retry later."""
        data = "\n".join(t for _, t in batch).encode("utf-8")
        try:
            code = self._send(batch[0][0], data)
        except (OSError, http.client.HTTPException) as e:
            self.last_error = type(e).__name__
            return False
        if code == 204:
            self.written += len(batch)
            return True
        if code in (401, 403, 404, 408, 429) or code >= 500:
            return False
        if len(batch) == 1:
            self.dropped_bad += 1
            log.error("point refused: %s", self.last_error)
            return True
        for i, item in enumerate(batch):
            if not self._try([item]):
                self._put_back(batch[i + 1:])          # `item` itself is returned below
                batch[:] = [item]
                return False
        return True

    def run(self) -> None:
        delay = 1.0
        while True:
            batch = self._take()
            if not batch:
                return                                  # stop requested and nothing left
            if self._try(batch):
                delay = 1.0
                continue
            self._put_back(batch)
            self.retries += 1
            log.warning("InfluxDB write failed (%s); %d points kept, retry in %.0f s", self.last_error,
                        self.pending(), delay)
            if self._abort.wait(delay):
                return
            delay = min(delay * 2, self.max_delay)

    def close(self, timeout: float = 5.0) -> None:
        """Flush for at most `timeout` seconds, then give up."""
        with self._cv:
            self._stop_requested = True
            self._cv.notify()
        self.join(timeout)
        self._abort.set()
        if self.pending():
            log.error("stopping with %d unwritten points", self.pending())
