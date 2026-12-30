"""Broker discovery: the laptop's announcement (backend/wm/beacon.py) against the firmware's parser
(src/core/wm_beacon.c, run through tests/host/test_beacon.c), and the provisioning/manager changes.
No packet is sent: socket use is replaced where a test would otherwise broadcast."""
from __future__ import annotations

import json
import subprocess
import sys
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from wm import beacon, manage  # noqa: E402

KEY = bytes(range(32))


def test_announcement_matches_the_firmware_byte_for_byte(tmp_path):
    import build_host
    exe = build_host.build_beacon_test()
    r = subprocess.run([str(exe), str(tmp_path)], env=build_host.gcc_env(), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    c_vector = (tmp_path / "beacon_vector.txt").read_text(encoding="ascii").strip()
    assert c_vector == beacon.announcement("192.168.77.23", 1883, 1796134269, KEY)


def test_announcement_format_and_limits():
    a = beacon.announcement("10.1.2.3", 1883, 5, KEY)
    assert a.startswith("WMB1 ip=10.1.2.3 port=1883 t=5 mac=") and len(a.split("mac=")[1]) == 32
    assert len(beacon.announcement("192.168.255.255", 65535, 0xFFFFFFFF, KEY)) <= 96    # WM_BEACON_MAX_LEN
    for ip, port, t in (("8.8.8.8", 1883, 1), ("192.168.1.2", 0, 1), ("192.168.1.2", 1883, -1),
                        ("192.168.1.2", 1883, 2 ** 32), ("not-an-ip", 1883, 1)):
        with pytest.raises(ValueError):
            beacon.announcement(ip, port, t, KEY)
    assert beacon.announcement("192.168.1.2", 1883, 1, KEY) != beacon.announcement("192.168.1.2", 1883, 1, KEY[::-1])


def test_key_must_be_64_lowercase_hex():
    assert beacon.key_bytes(KEY.hex()) == KEY
    for bad in (KEY.hex().upper(), KEY.hex()[:-2], "zz" * 32):
        with pytest.raises(ValueError):
            beacon.key_bytes(bad)


def test_run_sends_from_the_lan_address_to_the_broadcast_port(monkeypatch, tmp_path):
    sent = []

    class FakeSocket:
        def __init__(self, *a): self.bound = None
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def setsockopt(self, *a): pass
        def bind(self, addr): self.bound = addr
        def sendto(self, data, addr): sent.append((self.bound, data.decode(), addr))

    monkeypatch.setattr(beacon.socket, "socket", FakeSocket)
    monkeypatch.setattr(beacon, "STATUS_FILE", tmp_path / "beacon_status.json")
    monkeypatch.setattr(beacon, "is_local_address", lambda ip: True)
    assert beacon.run("192.168.77.23", 1883, KEY, interval=0, count=2) == 0
    assert len(sent) == 2 and sent[0][0] == ("192.168.77.23", 0) and sent[0][2] == ("255.255.255.255", 41883)
    assert sent[0][1].startswith("WMB1 ip=192.168.77.23 port=1883 t=")
    status = json.loads((tmp_path / "beacon_status.json").read_text())
    assert status["sent"] == 2 and status["errors"] == 0 and KEY.hex() not in json.dumps(status)


def test_run_stops_announcing_an_address_the_laptop_lost(monkeypatch, tmp_path):
    monkeypatch.setattr(beacon, "STATUS_FILE", tmp_path / "s.json")
    monkeypatch.setattr(beacon, "is_local_address", lambda ip: False)
    monkeypatch.setattr(beacon.socket, "socket", lambda *a: pytest.fail("must not send"))
    beacon.run("192.168.77.23", 1883, KEY, interval=0, count=1)
    s = json.loads((tmp_path / "s.json").read_text())
    assert s["sent"] == 0 and "no longer this laptop's address" in s["note"]


def test_detect_lan_ip_is_private_or_none():
    ip = beacon.detect_lan_ip()                       # a UDP connect sends no packet
    assert ip is None or beacon.is_private_lan(ip)


def test_broker_auto_header_keeps_the_wifi_lines_and_adds_the_key():
    old = manage.header_text("Lab Net", "password12", "192.168.77.23", "m")
    assert '#define WM_MQTT_HOST "192.168.77.23"' in old and "WM_BEACON_KEY" not in old
    new = manage.broker_header(manage.wifi_lines_of(old), "auto", "m", KEY.hex())
    assert '#define WM_MQTT_HOST "auto"' in new and f'#define WM_BEACON_KEY "{KEY.hex()}"' in new
    keep = [ln for ln in old.splitlines() if ln.startswith("#define WM_WIFI_")]
    assert len(keep) == 2 and all(ln in new.splitlines() for ln in keep)
    with pytest.raises(SystemExit):
        manage.broker_header(manage.wifi_lines_of(old), "auto", "m", None)   # auto needs a key
    with pytest.raises(SystemExit):
        manage.wifi_lines_of("#define WM_MQTT_HOST \"auto\"\n")
    with pytest.raises(SystemExit):
        manage.broker_header(manage.wifi_lines_of(old), "8.8.8.8", "m", None)


def test_secrets_get_a_beacon_key_once(monkeypatch, tmp_path):
    f = tmp_path / "backend.local.json"
    f.write_text(json.dumps({"mqtt": {}, "influx_admin_password": "x"}))
    monkeypatch.setattr(manage, "SECRETS_FILE", f)
    monkeypatch.setattr(manage, "load_secrets", lambda: json.loads(f.read_text()))
    k1 = manage.make_secrets()["beacon_key"]
    assert len(bytes.fromhex(k1)) == 32
    assert manage.make_secrets()["beacon_key"] == k1 and json.loads(f.read_text())["influx_admin_password"] == "x"


def test_lan_address_prefers_the_current_address(monkeypatch):
    monkeypatch.setattr(beacon, "detect_lan_ip", lambda: "192.168.77.40")
    assert manage.lan_address({"lan_ip": "192.168.77.23"}) == "192.168.77.40"
    monkeypatch.setattr(beacon, "detect_lan_ip", lambda: None)
    assert manage.lan_address({"lan_ip": "192.168.77.23"}) == "192.168.77.23"
    with pytest.raises(SystemExit):
        manage.lan_address({})


def test_probe_messages_are_refusable():
    good = beacon.announcement("192.168.77.23", 1883, 1796134269, KEY)
    wrong = beacon.probe_message("wrong-key", "192.168.77.23", 1883, KEY, 1796134269)
    stale = beacon.probe_message("stale", "192.168.77.23", 1883, KEY, 1796134269)
    assert wrong.split(" mac=")[0] == good.split(" mac=")[0] and wrong != good      # same text, other MAC
    assert stale == beacon.announcement("192.168.77.23", 1883, 1796134269 - 3600, KEY)     # valid MAC, older time
    with pytest.raises(ValueError):
        beacon.probe_message("other", "192.168.77.23", 1883, KEY, 1796134269)
