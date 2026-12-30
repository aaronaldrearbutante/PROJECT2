"""Broker announcement ("beacon"): tells the board where the MQTT broker listens.

Started by `workbench.ps1 start -Lan` next to the broker's LAN listener. Every 2 s it broadcasts one
UDP datagram from the laptop's LAN address to port 41883 (see src/core/wm_beacon.h):

    WMB1 ip=<laptop LAN IPv4> port=1883 t=<Unix time> mac=<first 16 bytes of HMAC-SHA256, hex>

The board connects only to an address it heard in an announcement that carries a valid MAC made with
the private key from `workbench.ps1 provision`. So a new DHCP address for the laptop does not need a
new firmware image. Outgoing broadcasts need no firewall exception; the key is never printed or logged.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import socket
import sys
import time

from .config import MQTT_PORT, RUNTIME, load_secrets, write_private

BEACON_PORT = 41883
INTERVAL_S = 2.0
STATUS_FILE = RUNTIME / "beacon_status.json"
PRIVATE_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def is_private_lan(ip: str) -> bool:
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(a in n for n in PRIVATE_NETS)


def key_bytes(hex_key: str) -> bytes:
    k = bytes.fromhex(hex_key)
    if len(k) != 32 or hex_key != hex_key.lower():
        raise ValueError("the beacon key must be 64 lowercase hex digits")
    return k


def announcement(ip: str, port: int, t: int, key: bytes) -> str:
    if not is_private_lan(ip) or not 1 <= port <= 65535 or not 0 <= t <= 0xFFFFFFFF:
        raise ValueError("announcement outside the allowed range")
    signed = f"WMB1 ip={ipaddress.IPv4Address(ip)} port={port} t={t}"
    return signed + " mac=" + hmac.new(key, signed.encode("ascii"), hashlib.sha256).hexdigest()[:32]


def detect_lan_ip() -> str | None:
    """The laptop's source address towards the LAN (no packet is sent by a UDP connect)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return None
    return ip if is_private_lan(ip) and is_local_address(ip) else None


def is_local_address(ip: str) -> bool:
    """True while this laptop still owns the address (binding fails once DHCP moved it)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((ip, 0))
        return True
    except OSError:
        return False


def run(ip: str, port: int, key: bytes, interval: float = INTERVAL_S, count: int | None = None) -> int:
    sent = errors = 0
    note = ""
    while count is None or sent + errors < count:
        if not is_local_address(ip):
            errors += 1
            note = f"{ip} is no longer this laptop's address: restart with  .\\workbench.ps1 start -Lan"
        else:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                    s.bind((ip, 0))                 # leave through the LAN interface that owns this address
                    s.sendto(announcement(ip, port, int(time.time()), key).encode("ascii"),
                             ("255.255.255.255", BEACON_PORT))
                sent += 1
                note = ""
            except OSError as e:
                errors += 1
                note = f"send failed: {type(e).__name__}"
        write_private(STATUS_FILE, json.dumps({"utc": time.time(), "ip": ip, "port": port, "sent": sent,
                                               "errors": errors, "note": note}))
        if note:
            print(note, flush=True)
        time.sleep(interval)
    return 0


def probe_message(kind: str, ip: str, port: int, key: bytes, now: int) -> str:
    """One announcement the board must NOT follow (hardware checks H2-5 and H2-6):
    wrong-key: signed with a random key -> rejected; stale: correctly signed but one hour older than the
    announcements already sent -> ignored as stale."""
    if kind == "wrong-key":
        import secrets as rnd
        return announcement(ip, port, now, rnd.token_bytes(32))
    if kind == "stale":
        return announcement(ip, port, now - 3600, key)
    raise ValueError(kind)


def send_once(ip: str, text: str) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((ip, 0))
        s.sendto(text.encode("ascii"), ("255.255.255.255", BEACON_PORT))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wm.beacon")
    ap.add_argument("--ip", required=True)
    ap.add_argument("--port", type=int, default=MQTT_PORT)
    ap.add_argument("--probe", choices=("wrong-key", "stale"),
                    help="send ONE announcement the board must refuse, then exit (approved hardware session only)")
    a = ap.parse_args(argv)
    if not is_private_lan(a.ip):
        raise SystemExit(f"{a.ip} is not a private LAN address")
    key = load_secrets().get("beacon_key")
    if not key:
        raise SystemExit("No beacon key yet. Run:  .\\workbench.ps1 provision --broker-auto")
    if a.probe:
        send_once(a.ip, probe_message(a.probe, a.ip, a.port, key_bytes(key), int(time.time())))
        print(f"sent one '{a.probe}' announcement", flush=True)
        return 0
    print(f"Announcing the broker at {a.ip}:{a.port} every {INTERVAL_S:.0f} s on UDP {BEACON_PORT}", flush=True)
    return run(a.ip, a.port, key_bytes(key))


if __name__ == "__main__":
    sys.exit(main())
