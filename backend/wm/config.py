"""Shared paths, topics and local secrets.

Real data and synthetic data never share a topic root or an InfluxDB bucket:
    bca182/wbmon/<device>/...       src=device     bucket workbench
    bca182-test/wbmon/<device>/...  src=synthetic  bucket workbench_test
"""
from __future__ import annotations

import json
import os
import pathlib
from dataclasses import dataclass

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOLS = ROOT / ".tools"
RUNTIME = ROOT / ".runtime"
SECRETS = ROOT / "secrets"
SECRETS_FILE = SECRETS / "backend.local.json"

MQTT_HOST, MQTT_PORT = "127.0.0.1", 1883
INFLUX_URL = "http://127.0.0.1:8086"
GRAFANA_URL = "http://127.0.0.1:3000"
INFLUX_ORG = "bca182"
TELEMETRY_PERIOD_S = 5.0


@dataclass(frozen=True)
class Namespace:
    root: str
    src: str
    bucket: str
    device_id: str
    operator_user: str

    def topic(self, leaf: str, device: str | None = None) -> str:
        return f"{self.root}/{device or self.device_id}/{leaf}"


REAL = Namespace("bca182/wbmon", "device", "workbench", "rtspark-wb01", "wm-operator")
TEST = Namespace("bca182-test/wbmon", "synthetic", "workbench_test", "sim-wb01", "wm-test-operator")
NAMESPACES = (REAL, TEST)
CHANNELS = ("telemetry", "status", "ack")

# user -> (readable topics, writable topics); the Mosquitto ACL is generated from this table.
ACL: dict[str, tuple[list[str], list[str]]] = {
    "wm-device": ([REAL.topic("cmd/indicator")], [REAL.topic(c) for c in CHANNELS]),
    "wm-operator": ([REAL.topic(c) for c in CHANNELS], [REAL.topic("cmd/indicator")]),
    "wm-ingest": ([ns.topic(c, "+") for ns in NAMESPACES for c in CHANNELS], []),
    "wm-sim": ([TEST.topic("cmd/indicator")], [TEST.topic(c) for c in CHANNELS]),
    "wm-test-operator": ([TEST.topic(c) for c in CHANNELS], [TEST.topic("cmd/indicator")]),
}


def parse_topic(topic: str) -> tuple[Namespace, str, str] | None:
    """(namespace, device id, channel), or None for a topic this project does not use."""
    for ns in NAMESPACES:
        if topic.startswith(ns.root + "/"):
            parts = topic[len(ns.root) + 1:].split("/")
            if len(parts) == 2 and parts[0] and parts[1] in CHANNELS:
                return ns, parts[0], parts[1]
    return None


def load_secrets() -> dict:
    if not SECRETS_FILE.exists():
        raise SystemExit("Local credentials are missing. Run:  .\\workbench.ps1 setup")
    return json.loads(SECRETS_FILE.read_text(encoding="utf-8"))


def write_private(path: pathlib.Path, text: str) -> None:
    """Write atomically, so an interrupted run cannot leave half a credential file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def redact(text: str) -> str:
    """Evidence may be published: hide the Windows profile path (it contains a personal name)."""
    home = str(pathlib.Path.home())
    for form in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = text.replace(form, "%USERPROFILE%")
    return text
