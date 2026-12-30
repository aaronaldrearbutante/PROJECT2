"""Setup, start, stop and health check of the local backend (called by workbench.ps1).

InfluxDB and Grafana listen on 127.0.0.1 only. Mosquitto listens on 127.0.0.1, and also on the
laptop's LAN address only when started with --lan (needed for the real board). With --lan the
current LAN address is detected at start, and wm.beacon announces it to the board (signed), so a new
DHCP address does not need a new firmware image. This program never changes the firewall, the Wi-Fi
configuration or any system service.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import getpass
import hashlib
import ipaddress
import json
import os
import pathlib
import secrets as rnd
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from . import beacon, influx, packages
from .config import (ACL, GRAFANA_URL, INFLUX_ORG, MQTT_PORT, NAMESPACES, ROOT, RUNTIME, SECRETS, SECRETS_FILE,
                     load_secrets, write_private)

PIDS = RUNTIME / "pids.json"
LOGS = RUNTIME / "logs"
PORTS = {"mosquitto": MQTT_PORT, "influxdb": 8086, "grafana": 3000}
ORDER = ("mosquitto", "influxdb", "grafana", "ingest")
LAN_ONLY = ("beacon",)                             # runs only while the broker listens on the LAN
HEADER = ROOT / "include" / "wm_secrets.h"


# ---- processes -------------------------------------------------------------------------------
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = ctypes.c_void_p
_k32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
_k32.CloseHandle.argtypes = (ctypes.c_void_p,)
_k32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))
_k32.TerminateProcess.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
_k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
_k32.QueryFullProcessImageNameW.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p,
                                            ctypes.POINTER(ctypes.c_uint32))
_k32.GetProcessTimes.argtypes = (ctypes.c_void_p,) + (ctypes.POINTER(ctypes.c_uint64),) * 4
_ACCESS = 0x1000 | 0x0001 | 0x00100000            # query limited information, terminate, synchronize


def _identity(handle) -> tuple[str, int] | None:
    """(image path, creation time) of a running process. Protects against reused process ids."""
    code = ctypes.c_uint32()
    if not _k32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:   # STILL_ACTIVE
        return None
    buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
    t = [ctypes.c_uint64() for _ in range(4)]
    if not _k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(n)) or \
       not _k32.GetProcessTimes(handle, *(ctypes.byref(x) for x in t)):
        return None
    return buf.value, t[0].value


def _with_process(entry: dict, action):
    """Run action(handle) only if the recorded process is still the same one; otherwise None."""
    h = _k32.OpenProcess(_ACCESS, 0, entry["pid"])
    if not h:
        return None
    try:
        return action(h) if _identity(h) == (entry["image"], entry["created"]) else None
    finally:
        _k32.CloseHandle(h)


def _load_pids() -> dict:
    try:
        return json.loads(PIDS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def running(name: str) -> bool:
    e = _load_pids().get(name)
    return bool(e and _with_process(e, lambda h: True))


def spawn(name: str, cmd: list[str], env: dict | None = None, cwd: pathlib.Path = RUNTIME) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"{name}.log"
    if log.exists() and log.stat().st_size > 5_000_000:
        os.replace(log, log.with_suffix(".old.log"))
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    with open(log, "ab") as out:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=cwd,
                             env={**os.environ, **(env or {})}, creationflags=flags, close_fds=True)
    ident = _identity(p._handle)                   # noqa: SLF001 - the handle Popen already owns
    if ident is None:
        raise SystemExit(f"{name} stopped immediately. See {log.relative_to(ROOT)}")
    write_private(PIDS, json.dumps({**_load_pids(), name: {"pid": p.pid, "image": ident[0], "created": ident[1]}},
                                   indent=1))


def stop_one(name: str) -> bool:
    """End a service started by this program. Never touches any other process."""
    pids = _load_pids()
    entry = pids.pop(name, None)

    def end(h):
        _k32.TerminateProcess(h, 0)
        return _k32.WaitForSingleObject(h, 10000) == 0

    done = bool(entry and _with_process(entry, end))
    if entry:
        write_private(PIDS, json.dumps(pids, indent=1))
    return done


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def wait(cond, seconds: float, what: str) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.5)
    raise SystemExit(f"{what} did not become ready in {seconds:.0f} s. See {LOGS.relative_to(ROOT)}")


# ---- credentials and configuration ------------------------------------------------------------
def make_secrets() -> dict:
    """Random local credentials, created once. They are never printed."""
    if SECRETS_FILE.exists():
        s = load_secrets()
    else:
        s = {"mqtt": {u: rnd.token_urlsafe(24) for u in ACL},
             "influx_admin_password": rnd.token_urlsafe(24), "influx_admin_token": rnd.token_urlsafe(48),
             "grafana_admin_password": rnd.token_urlsafe(18)}
    if "beacon_key" not in s:                      # added for broker discovery; older files get one once
        s["beacon_key"] = rnd.token_bytes(32).hex()
        write_private(SECRETS_FILE, json.dumps(s, indent=1))
    elif not SECRETS_FILE.exists():
        write_private(SECRETS_FILE, json.dumps(s, indent=1))
    return s


def password_line(user: str, password: str) -> str:
    """Mosquitto's PBKDF2-SHA512 format ($7$). Computed here so that the password never appears on
    another program's command line."""
    salt, rounds = rnd.token_bytes(12), 101
    digest = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, rounds, 64)
    return f"{user}:$7${rounds}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def acl_text() -> str:
    out = ["# GENERATED from backend/wm/config.py. Anything that is not listed is denied."]
    for user, (read, write) in ACL.items():
        out += ["", f"user {user}"] + [f"topic read {t}" for t in read] + [f"topic write {t}" for t in write]
    return "\n".join(out) + "\n"


def check_lan_ip(text: str) -> str:
    """Accept only a private LAN IPv4 address: never 0.0.0.0, loopback or a public address."""
    try:
        ip = ipaddress.IPv4Address(text.strip())
    except ValueError:
        raise SystemExit(f"'{text}' is not an IPv4 address") from None
    private = any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
    if not private:
        raise SystemExit(f"{ip} is not a private LAN address (10.x, 172.16-31.x or 192.168.x)")
    return str(ip)


def mosquitto_conf(lan_ip: str | None) -> str:
    listeners = ["127.0.0.1"] + ([check_lan_ip(lan_ip)] if lan_ip else [])
    q = lambda p: str(p).replace("\\", "/")        # noqa: E731
    return "\n".join([
        "# GENERATED by backend/wm/manage.py", "allow_anonymous false",
        f"password_file {q(SECRETS / 'mosquitto.passwd')}", f"acl_file {q(SECRETS / 'mosquitto.acl')}",
        "persistence false", "max_packet_size 4096", "max_queued_messages 200", "max_inflight_messages 10",
        "connection_messages true", "log_type error", "log_type warning", "log_type notice", "log_dest stdout",
        "log_timestamp_format %Y-%m-%dT%H:%M:%S",
        *[f"listener {MQTT_PORT} {a}" for a in listeners]]) + "\n"


def write_broker_files(s: dict, lan_ip: str | None) -> pathlib.Path:
    write_private(SECRETS / "mosquitto.passwd", "\n".join(password_line(u, p) for u, p in s["mqtt"].items()) + "\n")
    write_private(SECRETS / "mosquitto.acl", acl_text())
    conf = RUNTIME / "mosquitto.conf"
    write_private(conf, mosquitto_conf(lan_ip))
    return conf


# ---- services ------------------------------------------------------------------------------------
def lan_address(s: dict) -> str:
    """The laptop's current LAN address. The stored one is only a fallback when detection fails."""
    ip = beacon.detect_lan_ip() or s.get("lan_ip")
    if not ip:
        raise SystemExit("The laptop's LAN address was not found. Is Wi-Fi connected?")
    return check_lan_ip(ip)


def start_mosquitto(s: dict, lan: bool) -> None:
    ip = lan_address(s) if lan else None
    conf = write_broker_files(s, ip)
    spawn("mosquitto", [str(packages.install("mosquitto")), "-c", str(conf)])
    wait(lambda: port_open(MQTT_PORT), 15, "Mosquitto")
    if ip:
        wait(lambda: port_open(MQTT_PORT, ip), 5, f"The Mosquitto LAN listener on {ip} (did the laptop's address change?)")
        write_private(RUNTIME / "lan.json", json.dumps({"lan_ip": ip}))


def start_beacon(s: dict) -> None:
    ip = json.loads((RUNTIME / "lan.json").read_text(encoding="utf-8"))["lan_ip"]
    beacon.STATUS_FILE.unlink(missing_ok=True)
    spawn("beacon", [sys.executable, "-m", "wm.beacon", "--ip", ip, "--port", str(MQTT_PORT)],
          {"PYTHONPATH": str(ROOT / "backend"), "PYTHONUNBUFFERED": "1"}, cwd=ROOT)
    wait(lambda: (beacon_health() or {}).get("sent", 0) > 0, 10, "The broker announcement")


def beacon_health() -> dict | None:
    try:
        h = json.loads(beacon.STATUS_FILE.read_text(encoding="utf-8"))
        return h if time.time() - h["utc"] < 10 else None
    except (OSError, ValueError, KeyError):
        return None


def influx_ready() -> bool:
    try:
        return influx.request("GET", "/ready", None, timeout=2)[0] == 200
    except OSError:
        return False


def _api(method: str, path: str, token: str | None, body: dict | None = None) -> dict:
    code, raw = influx.request(method, path, token, json.dumps(body).encode() if body is not None else None)
    if code not in (200, 201):
        raise SystemExit(f"InfluxDB {method} {path.split('?')[0]} failed: HTTP {code}")   # no body: may hold tokens
    return json.loads(raw)


def configure_influx(s: dict) -> None:
    """First start: create the organisation, both buckets, and two minimal tokens."""
    if _api("GET", "/api/v2/setup", None)["allowed"]:
        _api("POST", "/api/v2/setup", None, {
            "username": "admin", "password": s["influx_admin_password"], "org": INFLUX_ORG,
            "bucket": NAMESPACES[0].bucket, "token": s["influx_admin_token"]})
    admin = s["influx_admin_token"]
    org = _api("GET", f"/api/v2/orgs?org={INFLUX_ORG}", admin)["orgs"][0]["id"]
    have = {b["name"]: b["id"] for b in _api("GET", "/api/v2/buckets?limit=100", admin)["buckets"]}
    for ns in NAMESPACES:
        if ns.bucket not in have:
            have[ns.bucket] = _api("POST", "/api/v2/buckets", admin, {"orgID": org, "name": ns.bucket})["id"]
    for key, action in (("influx_ingest_token", "write"), ("influx_read_token", "read")):
        if key not in s:
            perms = [{"action": action, "resource": {"type": "buckets", "id": have[ns.bucket], "orgID": org}}
                     for ns in NAMESPACES]
            s[key] = _api("POST", "/api/v2/authorizations", admin,
                          {"orgID": org, "description": key, "permissions": perms})["token"]
            write_private(SECRETS_FILE, json.dumps(s, indent=1))


def start_influxdb(s: dict) -> None:
    data = RUNTIME / "influxdb"
    data.mkdir(parents=True, exist_ok=True)
    spawn("influxdb", [str(packages.install("influxdb")), "--http-bind-address", "127.0.0.1:8086",
                       "--bolt-path", str(data / "influxd.bolt"), "--sqlite-path", str(data / "influxd.sqlite"),
                       "--engine-path", str(data / "engine"), "--reporting-disabled", "--log-level", "warn"])
    wait(influx_ready, 60, "InfluxDB")
    configure_influx(s)


def grafana_ready() -> bool:
    try:
        with urllib.request.urlopen(GRAFANA_URL + "/api/health", timeout=2) as r:
            return json.loads(r.read()).get("database") == "ok"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def start_grafana(s: dict) -> None:
    home = packages.install("grafana").parent.parent
    g = RUNTIME / "grafana"
    (g / "plugins").mkdir(parents=True, exist_ok=True)
    src = ROOT / "backend" / "grafana"
    env = {
        "GF_SERVER_HTTP_ADDR": "127.0.0.1", "GF_SERVER_HTTP_PORT": "3000",
        "GF_PATHS_DATA": str(g), "GF_PATHS_LOGS": str(g / "log"), "GF_PATHS_PLUGINS": str(g / "plugins"),
        "GF_PATHS_PROVISIONING": str(src / "provisioning"), "WM_DASHBOARDS": str(src / "dashboards"),
        "GF_SECURITY_ADMIN_USER": "admin", "GF_SECURITY_ADMIN_PASSWORD": s["grafana_admin_password"],
        "GF_SECURITY_DISABLE_GRAVATAR": "true", "GF_USERS_ALLOW_SIGN_UP": "false",
        "GF_ANALYTICS_REPORTING_ENABLED": "false", "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
        "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES": "false", "GF_NEWS_NEWS_FEED_ENABLED": "false",
        "GF_PLUGINS_PREINSTALL_DISABLED": "true", "GF_LOG_MODE": "console", "GF_LOG_LEVEL": "warn",
        "GF_DASHBOARDS_MIN_REFRESH_INTERVAL": "5s",
        "WM_INFLUX_URL": influx.INFLUX_URL, "WM_INFLUX_ORG": INFLUX_ORG, "WM_INFLUX_READ_TOKEN": s["influx_read_token"],
    }
    spawn("grafana", [str(packages.install("grafana")), "server", "--homepath", str(home)], env, cwd=home)
    wait(grafana_ready, 180, "Grafana")            # the first start creates its database


def start_ingest(_s: dict) -> None:
    from .ingest import STATUS_FILE
    STATUS_FILE.unlink(missing_ok=True)
    spawn("ingest", [sys.executable, "-m", "wm.ingest"], {"PYTHONPATH": str(ROOT / "backend"),
                                                          "PYTHONUNBUFFERED": "1"}, cwd=ROOT)
    wait(lambda: (ingest_health() or {}).get("mqtt_connected"), 20, "The ingestion service")


def ingest_health() -> dict | None:
    from .ingest import STATUS_FILE
    try:
        h = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        return h if time.time() - h["utc"] < 10 else None
    except (OSError, ValueError, KeyError):
        return None


# ---- commands --------------------------------------------------------------------------------------
def cmd_setup() -> int:
    RUNTIME.mkdir(exist_ok=True)
    make_secrets()
    for name in packages.PACKAGES:
        print(f"{name}: {packages.install(name).relative_to(ROOT)}")
    print("Setup complete. Next:  .\\workbench.ps1 start")
    return 0


def cmd_start(lan: bool, only: tuple[str, ...] = ORDER) -> int:
    s = make_secrets()
    RUNTIME.mkdir(exist_ok=True)
    if lan and running("mosquitto"):
        stop_one("mosquitto")                      # restart with the LAN listener
        time.sleep(1)
    stop_one("beacon")                             # announces only the listener started below
    (RUNTIME / "lan.json").unlink(missing_ok=True)
    for name in only:
        if running(name):
            print(f"{name}: already running")
            continue
        if name in PORTS and port_open(PORTS[name]):
            print(f"{name}: port {PORTS[name]} is used by another program. Nothing was changed.")
            return 2
        print(f"{name}: starting ...", flush=True)
        if name == "mosquitto":
            start_mosquitto(s, lan)
        else:
            {"influxdb": start_influxdb, "grafana": start_grafana, "ingest": start_ingest}[name](s)
        print(f"{name}: ready")
    if lan and "mosquitto" in only:
        print("beacon: starting ...", flush=True)
        start_beacon(s)
        print("beacon: ready")
    print(f"Dashboard: {GRAFANA_URL}   (user admin; password: .\\workbench.ps1 password)")
    lan_file = RUNTIME / "lan.json"
    lan_ip = json.loads(lan_file.read_text(encoding="utf-8"))["lan_ip"] if lan and lan_file.exists() else None
    print("Broker: " + (f"127.0.0.1 and {lan_ip} (announced to the board)" if lan_ip
                        else "127.0.0.1 only (use 'start -Lan' for the real board)"))
    return 0


def cmd_stop(only: tuple[str, ...] = ORDER) -> int:
    if "mosquitto" in only:
        (RUNTIME / "lan.json").unlink(missing_ok=True)
        only = (*only, *LAN_ONLY)
    for name in reversed(only):
        print(f"{name}: {'stopped' if stop_one(name) else 'was not running'}")
    return 0


def health() -> dict:
    h = ingest_health()
    out = {
        "mosquitto": running("mosquitto") and port_open(MQTT_PORT),
        "influxdb": running("influxdb") and influx_ready(),
        "grafana": running("grafana") and grafana_ready(),
        "ingest": running("ingest") and bool(h and h["mqtt_connected"]),
    }
    if "beacon" in _load_pids():                   # only while started with --lan
        out["beacon"] = running("beacon") and bool(beacon_health())
    return {"services": out, "ingest_detail": h, "all_ok": all(out.values())}


def cmd_status() -> int:
    h = health()
    print(json.dumps(h, indent=1))
    return 0 if h["all_ok"] else 1


def cmd_password() -> int:
    if not sys.stdout.isatty():
        print("The password is shown only in an interactive terminal (it must not end up in a log).")
        return 2
    print("Grafana user: admin\nGrafana password:", load_secrets()["grafana_admin_password"])
    return 0


def c_string(text: str) -> str:
    """C string literal for any text; non-ASCII bytes become octal escapes (always 3 digits)."""
    out = []
    for b in text.encode("utf-8"):
        ch = chr(b)
        out.append(ch if 32 <= b < 127 and ch not in '"\\?' else f"\\{b:03o}")
    return '"' + "".join(out) + '"'


def header_text(ssid: str, wifi_pass: str, lan_ip: str, mqtt_pass: str, beacon_key: str | None = None) -> str:
    if not 1 <= len(ssid.encode()) <= 32 or not 8 <= len(wifi_pass.encode()) <= 32:
        raise SystemExit("The SSID must have 1-32 bytes and the WPA2 password 8-32 bytes (RW007 driver limit).")
    wifi = f"#define WM_WIFI_SSID {c_string(ssid)}\n#define WM_WIFI_PASS {c_string(wifi_pass)}\n"
    return broker_header(wifi, lan_ip, mqtt_pass, beacon_key)


def broker_header(wifi_lines: str, host: str, mqtt_pass: str, beacon_key: str | None) -> str:
    """host "auto": the board connects only to an address announced with a valid beacon MAC."""
    if host == "auto" and not beacon_key:
        raise SystemExit("Broker discovery needs a beacon key")
    key = f"#define WM_BEACON_KEY {c_string(beacon.key_bytes(beacon_key).hex())}\n" if beacon_key else ""
    return ("/* GENERATED by workbench.ps1 provision. PRIVATE: git-ignored, never publish. */\n"
            "#ifndef WM_SECRETS_H\n#define WM_SECRETS_H\n" + wifi_lines +
            f"#define WM_MQTT_HOST {c_string(host if host == 'auto' else check_lan_ip(host))}\n"
            f"#define WM_MQTT_PORT {MQTT_PORT}\n"
            f"#define WM_MQTT_USER {c_string('wm-device')}\n#define WM_MQTT_PASS {c_string(mqtt_pass)}\n"
            + key + "#endif\n")


def wifi_lines_of(header: str) -> str:
    """The two Wi-Fi lines of an existing header, unchanged (their values are never printed)."""
    keep = [ln for ln in header.splitlines() if ln.startswith(("#define WM_WIFI_SSID ", "#define WM_WIFI_PASS "))]
    if len(keep) != 2:
        raise SystemExit("include/wm_secrets.h has no Wi-Fi settings. Run the full  .\\workbench.ps1 provision")
    return "\n".join(keep) + "\n"


def cmd_provision_broker_auto() -> int:
    """Switch an existing header to broker discovery, keeping its Wi-Fi lines. Nothing is printed
    from the header. The firmware must be rebuilt (and uploaded in an approved session)."""
    s = make_secrets()
    try:
        old = HEADER.read_text(encoding="utf-8")
    except OSError:
        raise SystemExit("include/wm_secrets.h is missing. Run the full  .\\workbench.ps1 provision") from None
    write_private(HEADER, broker_header(wifi_lines_of(old), "auto", s["mqtt"]["wm-device"], s["beacon_key"]))
    print("include/wm_secrets.h now uses broker discovery (WM_MQTT_HOST \"auto\" + beacon key). Rebuild the firmware.")
    return 0


def cmd_provision() -> int:
    """Asks the user for the Wi-Fi details in this terminal and writes include/wm_secrets.h.
    It does not contact the board; the firmware must be rebuilt and uploaded afterwards."""
    if not sys.stdin.isatty():
        print("Run this in your own terminal: it asks for the Wi-Fi password.")
        return 2
    s = make_secrets()
    print("The values stay on this laptop in git-ignored files. The board supports 2.4 GHz WPA2 only.")
    ip = beacon.detect_lan_ip() or s.get("lan_ip", "")
    ssid = input("Wi-Fi name (SSID): ")
    text = header_text(ssid, getpass.getpass("Wi-Fi password (hidden): "), "auto", s["mqtt"]["wm-device"],
                       s["beacon_key"])
    write_private(HEADER, text)
    if ip:
        s["lan_ip"] = check_lan_ip(ip)             # informational; the board finds the broker by its beacon
    write_private(SECRETS_FILE, json.dumps(s, indent=1))
    print("Wrote include/wm_secrets.h. Next: rebuild the firmware (pio run -e wm).")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="workbench.ps1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("setup", "status", "password"):
        sub.add_parser(name)
    sub.add_parser("provision").add_argument("--broker-auto", action="store_true",
                                             help="keep the Wi-Fi settings; switch to broker discovery")
    for name in ("start", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--only", choices=ORDER, action="append")
        if name == "start":
            p.add_argument("--lan", action="store_true", help="also listen on the laptop's LAN address")
    a = ap.parse_args(argv)
    if a.cmd == "start":
        return cmd_start(a.lan, tuple(a.only or ORDER))
    if a.cmd == "stop":
        return cmd_stop(tuple(a.only or ORDER))
    if a.cmd == "provision" and a.broker_auto:
        return cmd_provision_broker_auto()
    return {"setup": cmd_setup, "status": cmd_status, "password": cmd_password, "provision": cmd_provision}[a.cmd]()


if __name__ == "__main__":
    sys.exit(main())
