"""Derive public summaries from saved evidence, without contacting hardware or services.

Requires private originals. Writes new files exclusively; never updates an existing result.
Review the output and run audit_publication.py before committing any derived evidence.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/hw"))
from verify_device import analyse_serial

HW = ROOT / "evidence/hardware"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def without_identifiers(data):
    if isinstance(data, dict):
        return {k: without_identifiers(v) for k, v in data.items()
                if k not in {"boot_id", "boot_ids", "session", "cmd_id"}}
    if isinstance(data, list):
        return [without_identifiers(v) for v in data]
    return data


def main():
    sources = sorted(HW.glob("2026120[13]T*.json"))
    for source in sources:
        if source.name.endswith(".public.json"):
            continue
        original = json.loads(source.read_text(encoding="utf-8"))
        notes = []
        if source.name == "20261201T110058Z_sensors.json":
            notes.append("Original overall FAIL retained. Light run 1 is NOT VALID despite its original true flag: baseline was zero.")
        if source.name == "20261203T101200Z_sensors_retest.json":
            notes.append("Both zero-baseline light runs are NOT VALID; movement failed its still-baseline condition; Mute observation passed.")
        if source.name == "20261203T103026Z_sensors_retest.json":
            notes.append("Light run 1 NOT VALID. Run 2 passed the tool but fell before the timed action: inconclusive for controlled repeatability. Movement tool FAIL retained; later retest passed.")
        if source.name.endswith("_serial.json"):
            notes.append("Historical parser omitted the timer service task. Separate corrected reanalysis is published; original result retained.")
        if original.get("procedure") == "recovery":
            notes.append("Automated checks do not establish that the operator visibly saw the LED change during the outage.")
        version = "1.0.0" if source.name.startswith("20261201") else "1.1.0"
        if source.name.endswith("_serial.json"):
            version = "mixed 1.0.0/1.1.0 capture"
        save(source.with_suffix(".public.json"), {
            "label": "Reviewed derivative of saved real-board evidence; not a new hardware run.",
            "firmware": version, "source": source.name, "source_sha256": sha(source),
            "redaction": "Ephemeral boot/session/command identifier fields omitted; numerical results and original pass flags retained.",
            "review_notes": notes, "original_result": without_identifiers(original)})

    findings = {"label": "Independent read-only checks of saved evidence, not a new hardware run.",
                "review_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "latency": [], "serial": {}}
    for version, filename in (("1.0.0", "20261201T110133Z_latency.json"), ("1.1.0", "20261203T101634Z_latency.json")):
        source = HW / filename
        result = json.loads(source.read_text())
        latencies = [r["latency_ms"] for r in result["rows"] if r["ok"]]
        calculated = [round(f(latencies), 2) for f in (min, statistics.median, max)]
        findings["latency"].append({"firmware": version, "source_sha256": sha(source),
            "successful_rows": len(latencies), "total_rows": len(result["rows"]),
            "min_median_max_ms": calculated,
            "matches_reported": calculated == [result[k] for k in ("min_ms", "median_ms", "max_ms")]})

    for name in ("p2_hw1_serial.log", "p2_hw2_serial.log"):
        source = HW / name
        text = source.read_text(encoding="utf-8", errors="replace")
        full = analyse_serial(text)
        findings["serial"][name] = {"source_sha256": sha(source), "scope": "whole saved capture",
                                     "analysis": full}
        if name == "p2_hw2_serial.log":
            lines = text.splitlines()
            start = next(i for i, line in enumerate(lines) if "#BOOT," in line and "boot_id=f96d26d2" in line)
            final = "\n".join(lines[start:])
            findings["serial"]["p2_hw2_final_boot"] = {"scope": "final boot segment only; whole-log failure retained",
                "first_line_index_zero_based": start, "analysis": analyse_serial(final),
                "welcome": [dict(zip(("duration_ms", "frames", "frame_work_max_us"), map(int, row))) for row in
                    re.findall(r"#UI,welcome_ms=(\d+),frames=(\d+),frame_work_max_us=(\d+)", final)],
                "lcd_redraw_max_us": max(map(int, re.findall(r"lcd_work_max_us=(\d+)", final))),
                "lcd_target_us": 40000}
            findings["serial"]["p2_hw2_final_boot"]["lcd_target_pass"] = findings["serial"]["p2_hw2_final_boot"]["lcd_redraw_max_us"] < 40000

            continuity = json.loads((HW / "20261203T110157Z_continuity.json").read_text())
            end = dt.datetime.fromisoformat(continuity["utc"])
            begin = end - dt.timedelta(seconds=continuity["duration_s"])
            seq = []
            keys = motion = 0
            for line in lines:
                if "\t" not in line:
                    continue
                stamp, message = line.split("\t", 1)
                try:
                    when = dt.datetime.fromisoformat(stamp)
                except ValueError:
                    continue
                if begin <= when <= end:
                    m = re.search(r"#TEL,seq=(\d+)", message)
                    if m:
                        seq.append(int(m[1]))
                    keys += "#KEY," in message
                    motion += "#MOTION,start" in message
            findings["continuity_serial_crosscheck"] = {
                "scope": "Window inferred from result save time minus duration; boundaries may differ from observer start/stop.",
                "telemetry_lines": len(seq), "unique_sequence_numbers": len(set(seq)),
                "sequence_span": max(seq) - min(seq) + 1 if seq else 0,
                "key_presses": keys, "motion_start_lines": motion,
                "database_count": continuity["stored_in_influxdb"],
                "database_count_basis": "Saved hardware result only; database service was not restarted or queried."}
    match = HW / "p2_hw2_first_telemetry_match.json"
    m = json.loads(match.read_text())
    findings["first_telemetry"] = {"source_sha256": sha(match), "messages": len(m["messages"]),
        "all_saved_comparisons_match": all(x["in_influx"] and x["values_match"] for x in m["messages"]),
        "scope": "Checks saved comparison results; does not repeat the original InfluxDB query."}
    pin = json.loads((HW / "prepared_P2-HW2.json").read_text())
    findings["tested_image"] = {"firmware": "1.1.0", "recorded_elf_sha256": pin["elf_sha256"],
        "recorded_bin_sha256": pin["bin_sha256"],
        "current_wm_elf_matches": sha(ROOT / ".pio/build/wm/firmware.elf") == pin["elf_sha256"],
        "current_wm_bin_matches": sha(ROOT / ".pio/build/wm/firmware.bin") == pin["bin_sha256"],
        "upload_verified_in_saved_log": "Verified OK" in (HW / "p2_hw2_upload.log").read_text()}
    save(HW / "final_review.public.json", findings)
    print("Published derived summaries for", len(sources), "original result files and a separate read-only reanalysis.")


if __name__ == "__main__":
    main()
