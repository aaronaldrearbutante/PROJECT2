"""MQTT -> InfluxDB ingestion service.

Timestamps: the device has no trusted wall clock, so each message gets the laptop's UTC time
when it arrives. Device uptime, sequence number and boot id are stored next to it.

MQTT uses a clean session: if this service is stopped, the broker does not queue messages for
later. Queued messages would get wrong arrival times; a visible gap is more honest.
A retained status is stored once at start-up with retained=1 ("state known at this time").
"""
from __future__ import annotations

import collections
import json
import logging
import signal
import threading
import time

from . import influx, schema
from .config import MQTT_HOST, MQTT_PORT, NAMESPACES, CHANNELS, RUNTIME, load_secrets, parse_topic, write_private

log = logging.getLogger("ingest")
STATUS_FILE = RUNTIME / "ingest_status.json"


class Processor:
    """Validates, de-duplicates, timestamps and maps messages. No I/O, so it is unit-tested."""

    def __init__(self, put, clock_ns=time.time_ns):
        self._put, self._clock = put, clock_ns
        self._seen: dict[tuple, collections.deque] = {}
        self._last_ts: dict[tuple, int] = {}
        self.counts: collections.Counter = collections.Counter()
        self.last_reject = ""
        self.last_telemetry_ns = 0

    def _timestamp(self, key: tuple) -> int:
        """Arrival time. Two points of one series never share a timestamp (InfluxDB would overwrite)."""
        ts = self._clock()
        last = self._last_ts.get(key, 0)
        if 0 <= last - ts < 1_000_000_000:          # equal, or a small backward clock correction
            ts = last + 1
        self._last_ts[key] = ts
        return ts

    def _sequence(self, m: dict, device: str, src: str) -> int | None:
        """Number of missing messages before this one, or None if it is a duplicate."""
        key = (src, device, m["boot_id"])
        seen = self._seen.get(key)
        if seen is None:
            for old in [k for k in self._seen if k[:2] == key[:2]][:-3]:
                del self._seen[old]                 # keep only the latest boots of a device
            self._seen[key] = collections.deque([m["seq"]], maxlen=512)
            return 0                                # first message of this boot: nothing to compare with
        if m["seq"] in seen:
            return None
        gap = max(m["seq"] - max(seen) - 1, 0)
        seen.append(m["seq"])
        return gap

    def handle(self, topic: str, payload: bytes, retained: bool) -> bool:
        where = parse_topic(topic)
        if where is None:
            self.counts["foreign_topic"] += 1
            return False
        ns, device, channel = where
        try:
            m = schema.parse(payload, ns, device, channel)
            if retained and channel != "status":
                raise schema.SchemaError("retained telemetry/ack is never valid")
        except schema.SchemaError as e:
            self.counts["rejected"] += 1
            self.last_reject = f"{channel}: {e}"
            log.warning("rejected %s: %s", topic, e)
            return False
        if channel == "telemetry":
            gap = self._sequence(m, device, ns.src)
            if gap is None:
                self.counts["duplicate"] += 1
                return False
            self.counts["seq_gaps"] += gap
            fields = influx.telemetry_fields(m, gap)
        elif channel == "status":
            fields = influx.status_fields(m, retained)
        else:
            fields = influx.ack_fields(m)
        ts = self._timestamp((ns.src, device, channel))
        if channel == "telemetry":
            self.last_telemetry_ns = ts
        self._put(ns.bucket, influx.point(ns, channel, fields, device, ts))
        self.counts[channel] += 1
        return True


def _write_health(p: Processor, w: influx.Writer, connected: bool) -> None:
    write_private(STATUS_FILE, json.dumps({
        "utc": time.time(), "mqtt_connected": connected, "counts": dict(p.counts), "last_reject": p.last_reject,
        "last_telemetry_age_s": round((time.time_ns() - p.last_telemetry_ns) / 1e9, 1) if p.last_telemetry_ns else None,
        "influx": {"written": w.written, "pending": w.pending(), "retries": w.retries,
                   "dropped_full": w.dropped_full, "dropped_bad": w.dropped_bad, "last_error": w.last_error},
    }, indent=1))


def main() -> int:
    import paho.mqtt.client as mqtt

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    secrets = load_secrets()
    writer = influx.Writer(secrets["influx_ingest_token"])
    proc = Processor(writer.put)
    stop = threading.Event()
    subs = [(ns.topic(c, "+"), 1) for ns in NAMESPACES for c in CHANNELS]

    def on_connect(c, _u, _f, rc, _p):
        if rc.is_failure:
            log.error("broker refused the connection: %s", rc)
            return
        log.info("connected to the broker; subscribing")
        c.subscribe(subs)                            # again after every reconnect (clean session)

    def on_subscribe(_c, _u, _mid, codes, _p):
        if any(code.is_failure for code in codes):
            log.error("a subscription was refused: %s", codes)

    def on_message(_c, _u, msg):
        try:
            proc.handle(msg.topic, msg.payload, msg.retain)
        except Exception:                            # one bad message must not stop the service
            proc.counts["internal_error"] += 1
            log.exception("internal error for %s", msg.topic)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="wm-ingest", clean_session=True)
    client.username_pw_set("wm-ingest", secrets["mqtt"]["wm-ingest"])
    client.on_connect, client.on_subscribe, client.on_message = on_connect, on_subscribe, on_message
    client.on_disconnect = lambda _c, _u, _f, rc, _p: log.warning("broker connection lost: %s", rc)
    client.reconnect_delay_set(1, 30)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    writer.start()
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=20)
    client.loop_start()                              # reconnects by itself
    while not stop.wait(2.0):
        try:
            _write_health(proc, writer, client.is_connected())
        except OSError as e:                         # e.g. the file is open in another program
            log.warning("health file: %s", e)
    client.disconnect()
    client.loop_stop()
    writer.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
