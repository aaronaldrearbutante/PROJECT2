"""Evidence collection for the approved hardware session. Uses MQTT, InfluxDB and log files only:
it never flashes, resets or opens the debugger.

    .venv\\Scripts\\python tools\\hw\\verify_device.py sensors      guided sensor and module checks
    ...                                             control      commands, malformed, local priority
    ...                                             latency      at least 10 command-response trials
    ...                                             recovery     broker outage of --seconds (default 30)
    ...                                             continuity   30-minute run
    ...                                             serial LOG   check a serial_capture.py log

Results: evidence/hardware/<time>_<name>.json (git-ignored; review, then rename to *.public.json
to publish). --test runs the same code against the mock device. Such results say
"SYNTHETIC" and are never hardware evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from wm import influx, manage  # noqa: E402
from wm.config import REAL, TELEMETRY_PERIOD_S, TEST, load_secrets, redact  # noqa: E402
from wm.control import ControlClient, run_latency, run_malformed, run_unauthorized  # noqa: E402

MIN_LIGHT_BASELINE_LUX = 2.0        # a covered sensor (0 lux) cannot show a fall in light
START_FRESH_S = 5.5                 # sensor steps judge only telemetry whose window began after Enter
TASKS = ("sound", "control", "sensor", "net", "display", "health")


class Recorder:
    def __init__(self):
        self.tel: list[tuple[float, dict]] = []          # (arrival time, message)
        self.offline: list[float] = []
        self.invalid = 0

    def __call__(self, channel, m, retained):
        if "invalid" in m:
            self.invalid += 1
        elif channel == "telemetry" and not retained:
            self.tel.append((time.time(), m))
        elif channel == "status" and m["state"] == "offline" and not retained:
            self.offline.append(time.time())

    def since(self, t0: float) -> list[dict]:
        return [m for t, m in self.tel if t >= t0]


# ---- pure analysis (unit-tested) ---------------------------------------------------------------
def analyse_continuity(rows: list[tuple[float, dict]], duration_s: float, offline: int, stored: int | None,
                       observer_disconnects: int, required_s: float = 1800.0) -> dict:
    """Expected = scheduled samples, from the device's sequence numbers. The clock-based number is
    an independent estimate that also shows messages lost at the start, the end or a reboot."""
    boots: dict[str, list[int]] = {}
    for _, m in rows:
        boots.setdefault(m["boot_id"], []).append(m["seq"])
    unique = sum(len(set(s)) for s in boots.values())
    expected = sum(max(s) - min(s) + 1 for s in boots.values())
    gaps = [{"boot_id": b, "after_seq": a, "missing": c - a - 1}
            for b, s in boots.items() for u in [sorted(set(s))] for a, c in zip(u, u[1:]) if c - a > 1]
    times = [t for t, _ in rows]
    intervals = [b - a for a, b in zip(times, times[1:])]
    first, last = (rows[0][1], rows[-1][1]) if rows else ({}, {})
    same_boot = len(boots) == 1
    res = {
        "duration_s": round(duration_s, 1), "telemetry_period_s": TELEMETRY_PERIOD_S,
        "expected_by_sequence": expected, "expected_by_clock": math.floor(duration_s / TELEMETRY_PERIOD_S),
        "received_unique": unique, "duplicates": len(rows) - unique, "missing": expected - unique, "gaps": gaps,
        "missing_percent": round(100.0 * (expected - unique) / expected, 3) if expected else None,
        "resets": max(len(boots) - 1, 0), "device_offline_messages": offline,
        "observer_disconnects": observer_disconnects, "stored_in_influxdb": stored,
        "largest_interval_s": round(max(intervals), 2) if intervals else None,
        "faults_seen": sorted({f for _, m in rows for f in m["faults"]}),
        "invalid_sensor_messages": {k: sum(not m["valid"][k] for _, m in rows)
                                    for k in ("env", "light", "prox", "imu", "sound")},
        "health_first": first.get("health"), "health_last": last.get("health"),
        "health_change": {k: last["health"][k] - first["health"][k] for k in first["health"]}
        if rows and same_boot else None,
    }
    res["criteria"] = {
        f"ran at least {required_s:.0f} s": duration_s >= required_s,
        "no reset": len(boots) == 1,
        "at most 1 % missing by sequence": bool(expected) and (expected - unique) <= 0.01 * expected,
        "at most 1 % (+1) missing by clock": unique >= 0.99 * math.floor(duration_s / TELEMETRY_PERIOD_S) - 1,
        "stored count equals received count": stored == unique,
        "all required sensor readings valid": bool(rows) and not any(res["invalid_sensor_messages"].values()),
        "no reported device faults": not res["faults_seen"],
        "observer stayed connected": observer_disconnects == 0,
    }
    res["pass"] = all(res["criteria"].values())
    return res


def analyse_serial(text: str) -> dict:
    lines = [x.split("\t", 1)[-1] for x in text.splitlines() if x and not x.startswith("# ")]
    boots = set(re.findall(r"boot_id=([0-9a-f]{8})", text))
    tasks: dict[str, dict] = {}
    for x in lines:
        m = re.search(r"#TASK,([^,\r\n]+),prio=(\d+),stack_free_words=(\d+),cpu_permille=(\d+)", x)
        if m:
            t = tasks.setdefault(m[1], {"prio": int(m[2]), "stack_free_words_min": 10 ** 6, "reports": 0})
            t["stack_free_words_min"] = min(t["stack_free_words_min"], int(m[3]))
            t["reports"] += 1
    timing = [x for x in lines if "#TIMING," in x]
    loops = [int(v) for v in re.findall(r"sensor_loops=(\d+)", text)]
    measured = [(int(t), int(n)) for t, n in
                re.findall(r"\[\s*(\d+)\]\s*#TIMING,sensor_loops=(\d+)", text)]
    elapsed_ms = (measured[-1][0] - measured[0][0]) % (1 << 32) if len(measured) >= 2 else 0
    sensor_hz = ((measured[-1][1] - measured[0][1]) % (1 << 32)) * 1000 / elapsed_ms \
        if 0 < elapsed_ms < (1 << 31) else None
    late = [int(v) for v in re.findall(r"late_max_us=(\d+)", text)]
    checks = {
        "firmware identified": any(re.search(r"#(ID|BOOT),fw=wm-monitor", x) for x in lines),
        "one boot id": len(boots) == 1,
        "no fatal error": "#FATAL" not in text,
        "all six application tasks reported": all(tasks.get(t, {}).get("reports", 0) >= 2 for t in TASKS),
        "every task keeps at least 32 free stack words": bool(tasks) and
        all(t["stack_free_words_min"] >= 32 for t in tasks.values()),
        "sensor task runs at about 50 Hz": sensor_hz is not None and 49 <= sensor_hz <= 51,
        "capture without a serial disconnect": "# disconnected" not in text,
    }
    return {"boot_ids": sorted(boots), "tasks": tasks, "sensor_hz": sensor_hz,
            "sensor_late_max_us": max(late) if late else None,
            "last_timing": timing[-1] if timing else None,
            "diag": [x[x.index("#DIAG"):] for x in lines if "#DIAG," in x], "checks": checks,
            "pass": all(checks.values())}


# ---- helpers --------------------------------------------------------------------------------------
def save(name: str, ns, result: dict) -> int:
    now = dt.datetime.now(dt.timezone.utc)
    synthetic = ns.src == "synthetic"
    out = {"utc": now.isoformat(timespec="seconds"), "procedure": name,
           "label": "SYNTHETIC mock run, NOT hardware evidence" if synthetic else "real board run", **result}
    folder = ROOT / "evidence" / ("raw" if synthetic else "hardware")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y%m%dT%H%M%SZ}_{name}{'_SYNTHETIC' if synthetic else ''}.json"
    path.write_text(redact(json.dumps(out, indent=1)) + "\n", encoding="utf-8")
    print(f"\n{'PASS' if result['pass'] else 'FAIL / INCOMPLETE'}  -> {path.relative_to(ROOT)}")
    return 0 if result["pass"] else 1


def device(ns, rec: Recorder) -> ControlClient:
    return ControlClient(ns, on_message=rec)


def operator_ready(prompt: str) -> bool:
    """False if nobody can answer. (On Windows the NUL device also reports itself as a terminal.)"""
    if not sys.stdin.isatty():
        return False
    try:
        input(prompt)
        return True
    except EOFError:
        print()
        return False


def need_live(c: ControlClient) -> None:
    if not c.wait_live():
        raise SystemExit("The device is not sending live messages. Nothing was tested.")


def stored_count(rows: list[tuple[float, dict]], ns) -> int | None:
    """Unique (boot, seq) pairs in InfluxDB that were also received in this run."""
    if not rows:
        return 0
    start = dt.datetime.fromtimestamp(rows[0][0] - 30, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    flux = (f'from(bucket: "{ns.bucket}") |> range(start: {start}) |> filter(fn: (r) => '
            f'r._measurement == "workbench_telemetry" and r.device_id == "{ns.device_id}" and '
            '(r._field == "seq" or r._field == "boot_id")) '
            '|> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")')
    try:
        db = {(r["boot_id"], int(r["seq"])) for r in influx.query(flux, load_secrets()["influx_read_token"])}
    except (OSError, RuntimeError, KeyError) as e:
        print("InfluxDB query failed:", type(e).__name__)
        return None
    return len(db & {(m["boot_id"], m["seq"]) for _, m in rows})


# ---- procedures --------------------------------------------------------------------------------------
def values(rows: list[dict], key) -> list[float]:
    out = []
    for m in rows:
        v = key(m)
        if v is not None:
            out.append(float(v))
    return out


def start_condition(step: str, recent: list[dict]) -> tuple[bool, str]:
    """Whether a sensor step may start its baseline, from the telemetry of the last ~11 s (2 messages).
    Added after the 2026-12-03 retest: both light baselines were 0 lux (no steady lamp), and the movement
    baseline started ~3 s after the hand left the board. The operator no longer has to judge this."""
    if len(recent) < 2:
        return False, "waiting for two telemetry messages"
    if step.startswith("light"):
        lux = values(recent, lambda m: m["light_lux"])
        if len(lux) < 2 or min(lux) < MIN_LIGHT_BASELINE_LUX:
            shown = ", ".join(f"{v:.1f}" for v in lux) or "no valid reading"
            return False, (f"light is {shown} lux; aim a lamp at the sensor and keep it still "
                           f"(needs at least {MIN_LIGHT_BASELINE_LUX:g} lux in two readings)")
    if step.startswith("movement"):
        if any(m["motion"]["event"] or m["motion"]["active"] for m in recent):
            return False, "the board moved in the last 10 s; take your hands off it and keep it still"
    return True, "ready"


def axis_change(a: list[dict], b: list[dict], key: str) -> float | None:
    """Largest change of one axis between the mean of phase a and any sample of phase b."""
    va, vb = [m[key] for m in a if m[key]], [m[key] for m in b if m[key]]
    if not va or not vb:
        return None
    return max(abs(s[i] - sum(x[i] for x in va) / len(va)) for s in vb for i in range(3))


# (name, instruction, judge(baseline rows, action rows) -> (pass, measured values))
def sensor_steps():
    def rise(key, need):
        def judge(a, b):
            va, vb = values(a, key), values(b, key)
            d = max(vb) - sum(va) / len(va) if va and vb else None
            return d is not None and d >= need, {"baseline_mean": sum(va) / len(va) if va else None,
                                                 "action_max": max(vb) if vb else None, "required_rise": need}
        return judge

    def dark(a, b):
        va, vb = values(a, lambda m: m["light_lux"]), values(b, lambda m: m["light_lux"])
        mean = sum(va) / len(va) if va else None
        return bool(va and vb) and mean >= MIN_LIGHT_BASELINE_LUX and min(vb) <= 0.5 * mean, {
            "baseline_mean": mean, "action_min": min(vb) if vb else None,
            "required": f"baseline of at least {MIN_LIGHT_BASELINE_LUX:g} lux, then at most half of it"}

    def near(a, b):
        va, vb = values(a, lambda m: m["proximity_raw"]), values(b, lambda m: m["proximity_raw"])
        return bool(va and vb) and max(va) < 516 <= max(vb), {
            "baseline_max": max(va) if va else None, "action_max": max(vb) if vb else None,
            "required": "baseline < 516 <= action"}

    def move(a, b):
        n = b[-1]["motion"]["events"] - a[-1]["motion"]["events"] if a and b else 0
        peak = values(b, lambda m: m["motion"]["peak_g"])
        quiet = bool(a) and not any(m["motion"]["event"] for m in a)
        return quiet and n >= 1, {"new_events": n, "baseline_quiet": quiet, "action_peak_g": max(peak) if peak else None,
                                  "gyro_peak_dps": max(values(b, lambda m: m["motion"]["peak_dps"]), default=None)}

    def tilt(a, b):
        d = axis_change(a, b, "accel_g")
        t = values(b, lambda m: m["motion"]["tilt_deg"])
        return bool(d is not None and d >= 0.3 and t and max(t) >= 20), {
            "largest_axis_change_g": d, "tilt_max_deg": max(t) if t else None, "required": ">= 0.3 g and >= 20 deg"}

    light = "Cover the AP3216C light sensor completely with your hand and keep it covered"
    prox = "Hold your hand 2-3 cm above the AP3216C sensor and keep it there"
    return [
        ("temperature", "Breathe slowly on the AHT sensor, or hold a finger just above it",
         rise(lambda m: m["temperature_c"], 0.5)),
        ("humidity", "Breathe slowly on the AHT sensor", rise(lambda m: m["humidity_pct"], 3.0)),
        ("light, run 1", light, dark), ("light, run 2 (repeatability)", light, dark),
        ("proximity, run 1", prox, near), ("proximity, run 2 (repeatability)", prox, near),
        ("movement event (gyroscope and accelerometer)", "Gently shake and turn the board for about 3 s, then put it down", move),
        ("orientation (accelerometer axes)", "Tilt the board by about 45 degrees and hold it still", tilt),
        ("microphone level (nothing is recorded)", "Clap several times near the board", rise(lambda m: m["sound_dbfs"], 6.0)),
    ]


OBSERVATIONS = [
    "The yellow indicator LED was OFF after start-up",
    "UP key: the yellow LED changes and the LCD's top pill changes between 'LED ON' (yellow) and 'LED OFF'",
    "DOWN key: the LCD's top-right pill changes between grey 'SOUND' and amber 'MUTED'",
    "LEFT key: the LCD changes between the two pages",
    "While moving: red LED on, RGB matrix red, LCD shows MOVING",
    "Movement start: two short buzzer chirps when not muted",
    "RIGHT key: the RGB matrix shows red, green, blue, white in turn",
    "The LCD readings agree with the Grafana dashboard",
]


def select_checks(only: str) -> tuple[list, list[str]]:
    """Steps and observations whose names start with one of the comma-separated terms."""
    terms = [t.strip().lower() for t in only.split(",") if t.strip()]
    chosen = [s for s in sensor_steps() if s[0].lower().startswith(tuple(terms))] if terms else []
    texts = [o for o in OBSERVATIONS if o.lower().startswith(tuple(terms))] if terms else []
    names = [s[0].lower() for s in chosen] + [o.lower() for o in texts]
    unknown = [t for t in terms if not any(n.startswith(t) for n in names)]
    if not terms or unknown:
        raise SystemExit(f"--only matched nothing for: {', '.join(unknown) or '(empty)'}")
    return chosen, texts


def p_sensors(ns, a) -> int:
    """Every finished step is saved, also when the operator stops early (Ctrl+C) or input ends.
    --only repeats selected checks. It is saved as "sensors_retest", never as the full procedure."""
    only = getattr(a, "only", None)
    chosen, texts = select_checks(only) if only is not None else (sensor_steps(), OBSERVATIONS)
    if not sys.stdin.isatty():
        raise SystemExit("This procedure needs the operator in an interactive terminal.")
    steps: list[dict] = []
    seen: list[dict] = []
    stopped = None
    try:
        if only is None:
            _run_sensor_steps(ns, steps)
            _ask_observations(seen)
        else:
            if chosen:
                _run_sensor_steps(ns, steps, chosen)
            if texts:
                _ask_observations(seen, texts)
    except (KeyboardInterrupt, EOFError) as e:
        stopped = type(e).__name__
        print("\nStopped early: the finished steps are saved and the result is marked incomplete.")
    complete = stopped is None and len(steps) == len(chosen) and len(seen) == len(texts)
    scope = {} if only is None else {
        "scope": "PARTIAL RETEST of selected checks; the original results are kept separately",
        "selected": [s[0] for s in chosen] + list(texts)}
    return save("sensors" if only is None else "sensors_retest", ns, {
        **scope,
        "complete": complete, "stopped_by": stopped, "steps": steps, "operator_observations": seen,
        "pass": complete and all(s["pass"] for s in steps) and all(o["answer"] == "yes" for o in seen)})


def _run_sensor_steps(ns, steps: list[dict], chosen=None) -> None:
    rec = Recorder()
    with device(ns, rec) as c:
        need_live(c)
        for name, text, judge in chosen or sensor_steps():
            input(f"\n[{name}]\n  Leave the board undisturbed, then press Enter (baseline, 20 s).")
            shown, t_enter = "", time.time()
            while True:                                 # the tool, not the operator, decides when to start
                # Only messages whose 5 s window began after Enter count. On 2026-12-03 the board moved at
                # 10:28:45, but its message arrived at 10:28:47, after the check had already passed.
                ok, why = start_condition(name, rec.since(max(time.time() - 11, t_enter + START_FRESH_S)))
                if ok:
                    break
                if why != shown:
                    print("  Not yet:", why)
                    shown = why
                time.sleep(1)
            print("  Baseline started.")
            t0 = time.time()
            time.sleep(20)
            base = rec.since(t0 + 5)                    # drop the window that may include the last action
            input(f"  Now: {text}.\n  Press Enter, then do it immediately (25 s).")
            t1 = time.time()
            time.sleep(25)
            act = rec.since(t1)
            ok, info = judge(base, act)
            print("  PASS" if ok else "  FAIL", info)
            steps.append({"step": name, "instruction": text, "pass": bool(ok), "measured": info,
                          "baseline_messages": len(base), "action_messages": len(act),
                          "action_start_utc": dt.datetime.fromtimestamp(t1, dt.timezone.utc).isoformat()})


def _ask_observations(seen: list[dict], texts=None) -> None:
    print("\nOperator observations. Answer only for what you really saw: y = yes, n = no, s = not checked.")
    for text in texts or OBSERVATIONS:
        ans = ""
        while ans not in ("y", "n", "s"):
            ans = input(f"  {text}? [y/n/s] ").strip().lower()
        seen.append({"observation": text, "answer": {"y": "yes", "n": "no", "s": "not checked"}[ans]})


def p_control(ns, a) -> int:
    rec, rows = Recorder(), []
    with device(ns, rec) as c:
        need_live(c)
        for action in ("ON", "OFF", "ON"):
            ack, ms = c.command(action)
            rows.append({"case": f"valid {action}", "ack": ack, "latency_ms": round(ms, 1),
                         "pass": bool(ack and ack["result"] == "accepted" and ack["actual"] == action)})
            time.sleep(1)
        local = None
        if operator_ready("\nThe indicator is ON (remote). Press Enter, then press the UP key once within 15 s."):
            end = time.time() + 20
            while time.time() < end and not local:
                i = c.indicator or {}
                if (i.get("commanded"), i.get("actual"), i.get("source")) == ("ON", "OFF", "local"):
                    local = i
                time.sleep(0.2)
        rows.append({"case": "local button overrides the remote command", "indicator": local, "pass": local is not None,
                     "note": "" if local else "not observed (needs the operator)"})
        ack, _ = c.command("ON")
        rows.append({"case": "a later remote command wins", "ack": ack, "pass": bool(ack and ack["actual"] == "ON")})
        rows += run_malformed(c)
        rows += run_unauthorized(c)
    for r in rows:
        print("PASS" if r["pass"] else "FAIL", r["case"])
    return save("control", ns, {"rows": rows, "pass": all(r["pass"] for r in rows)})


def p_latency(ns, a) -> int:
    with device(ns, Recorder()) as c:
        need_live(c)
        res = run_latency(c, a.trials)
    print(f"{res['successful']}/{res['trials']}  min {res['min_ms']}  median {res['median_ms']}  max {res['max_ms']} ms")
    return save("latency", ns, {**res, "pass": res["successful"] == res["trials"]})


def p_recovery(ns, a) -> int:
    """Stop only the local broker for --seconds, start it again, and check automatic recovery."""
    secrets = load_secrets()
    lan = ns is REAL
    if not manage.running("mosquitto"):
        raise SystemExit("The broker must have been started with workbench.ps1.")
    rec = Recorder()
    with device(ns, rec) as c:
        need_live(c)
        t0 = time.time()
        while not rec.since(t0) and time.time() < t0 + 20:
            time.sleep(0.2)
        if not rec.since(t0):
            raise SystemExit("No telemetry arrived. Nothing was tested.")
        before = rec.since(t0)[-1]
        try:
            print(f"Stopping the broker for {a.seconds:.0f} s (press UP on the board to check local control) ...")
            manage.stop_one("mosquitto")
            time.sleep(a.seconds)
        finally:
            manage.start_mosquitto(secrets, lan)        # always restored, also after Ctrl+C
        back = time.time()
        while not rec.since(back) and time.time() < back + 120:
            time.sleep(0.2)
        first = next(((t, m) for t, m in rec.tel if t >= back), None)
        time.sleep(3 * TELEMETRY_PERIOD_S)
        after = rec.since(back)[-1] if first else None
        ack, _ = c.command("ON") if after else (None, 0.0)
        c.command("OFF")
    checks = {"telemetry resumed within 120 s": first is not None}
    if after:
        checks |= {
            "no reset (same boot id)": after["boot_id"] == before["boot_id"],
            "sampling continued (sequence matches uptime)":
                abs((after["uptime_ms"] - before["uptime_ms"]) / 1000 / TELEMETRY_PERIOD_S
                    - (after["seq"] - before["seq"])) <= 1,
            "new session (re-subscribed)": after["session"] != before["session"],
            "unsent telemetry was counted": after["health"]["telemetry_unsent"] > before["health"]["telemetry_unsent"],
            "a command works after recovery": bool(ack and ack["result"] == "accepted" and ack["actual"] == "ON")}
    for k, v in checks.items():
        print("PASS" if v else "FAIL", k)
    return save("recovery", ns, {
        "outage_s": a.seconds, "recovery_s": round(first[0] - back, 1) if first else None, "checks": checks,
        "before": {k: before[k] for k in ("boot_id", "session", "seq", "uptime_ms", "health")},
        "after": {k: after[k] for k in ("boot_id", "session", "seq", "uptime_ms", "health")} if after else None,
        "pass": all(checks.values()) and len(checks) > 1})


def p_continuity(ns, a) -> int:
    rec = Recorder()
    with device(ns, rec) as c:
        need_live(c)
        d0, off0 = c.disconnects, len(rec.offline)
        start, t0 = time.monotonic(), time.time()
        next_note = 60.0
        print(f"Recording for {a.minutes:g} minutes. Keep this window open and do not stop the services.")
        try:
            while (el := time.monotonic() - start) < a.minutes * 60:
                time.sleep(1)
                if el >= next_note:
                    print(f"{el / 60:.0f} min: {len(rec.since(t0))} messages", flush=True)
                    next_note += 60.0
        except KeyboardInterrupt:
            print("Stopped early: the result will be marked incomplete.")
        duration = time.monotonic() - start
        rows = [r for r in rec.tel if r[0] >= t0]
        time.sleep(5)                                   # let the last message reach InfluxDB
        res = analyse_continuity(rows, duration, len(rec.offline) - off0, stored_count(rows, ns), c.disconnects - d0)
    res["invalid_messages"] = rec.invalid
    res["criteria"]["no malformed device messages"] = rec.invalid == 0
    res["pass"] = all(res["criteria"].values())
    print(json.dumps({k: v for k, v in res.items() if not k.startswith("health_")}, indent=1))
    return save("continuity", ns, res)


def p_serial(ns, a) -> int:
    if not a.log:
        raise SystemExit("Give the log file: verify_device.py serial <file>")
    res = analyse_serial(pathlib.Path(a.log).read_text(encoding="utf-8", errors="replace"))
    for k, v in res["checks"].items():
        print("PASS" if v else "FAIL", k)
    return save("serial", ns, res)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    procs = {"sensors": p_sensors, "control": p_control, "latency": p_latency, "recovery": p_recovery,
             "continuity": p_continuity, "serial": p_serial}
    ap.add_argument("procedure", choices=procs)
    ap.add_argument("log", nargs="?")
    ap.add_argument("--test", action="store_true", help="dry run against the mock device (synthetic)")
    ap.add_argument("--i-have-approval", action="store_true", help="the real hardware session was explicitly approved")
    ap.add_argument("--only", help='sensors: repeat selected checks, e.g. "light,movement event,DOWN key"')
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--minutes", type=float, default=30.5)
    a = ap.parse_args(argv)
    if not a.test and a.procedure != "serial" and not a.i_have_approval:
        print("STOP: real-device tests require explicit session approval and --i-have-approval")
        return 2
    return procs[a.procedure](TEST if a.test else REAL, a)


if __name__ == "__main__":
    sys.exit(main())
