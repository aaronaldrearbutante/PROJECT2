"""Publish selected, provenance-labelled saved output; never operate hardware.

Requires the private originals. Identifiers and known private values are redacted.
This produces text excerpts, not screenshots and not new measurements.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

import audit_publication as audit

ROOT = Path(__file__).resolve().parents[1]
HW = ROOT / "evidence/hardware"


def main():
    values, ssids = audit.private_values()

    def redact(line):
        for value in sorted(values | ssids, key=len, reverse=True):
            text = value.decode("utf-8", errors="strict")
            if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", text):
                line = re.sub(r"(?<![\d.])" + re.escape(text) + r"(?![\d.])", "<private-address>", line)
            else:
                line = line.replace(text, "<private-value>")
        line = re.sub(r"(?<=#CMD,)id=[^,\s]+", "id=<ephemeral-id>", line)
        return re.sub(r"\b(boot_id|session|cmd_id)=\S+?(?=,|\s|$)", r"\1=<ephemeral-id>", line)

    sections = []
    serial = HW / "p2_hw2_serial.log"
    lines = serial.read_text(encoding="utf-8").splitlines()
    start = next(i for i, row in enumerate(lines) if "#BOOT," in row and "boot_id=f96d26d2" in row)
    groups = [
        ("Final 1.1.0 boot and display", ["BOOT", "SENS", "LCD", "UI"], False, 1),
        ("Task stack diagnostics", ["TASK"], False, 8),
        ("Final timing report (the LCD target failure is retained)", ["TIMING"], True, 1),
        ("Telemetry and command output samples", ["TEL", "CMD"], False, 3),
        ("Final module diagnostics (including NO_CARD)", ["DIAG"], True, 8),
        ("MQTT events, including the later disconnect", ["MQTT"], True, 6),
    ]
    for title, tags, last, limit in groups:
        chosen = []
        for tag in tags:
            found = [(i + 1, row) for i, row in enumerate(lines) if i >= start and f"#{tag}," in row]
            chosen.extend(found[-limit:] if last else found[:limit])
        sections.append((title, serial, sorted(chosen)))
    upload = HW / "p2_hw2_upload.log"
    selected = [(i + 1, row) for i, row in enumerate(upload.read_text().splitlines())
                if "Verified OK" in row or "[SUCCESS]" in row]
    assert any("Verified OK" in row for _, row in selected)
    sections.append(("Saved upload result (2026-12-03; no new upload)", upload, selected))
    continuity = HW / "p2_hw2_continuity_console.log"
    selected = [(i + 1, row) for i, row in enumerate(continuity.read_text().splitlines())
                if any(word in row.lower() for word in ("367", "1830", "missing", "duplicate", "pass"))]
    sections.append(("Saved continuity console result", continuity, selected))
    out = ["# Saved hardware output excerpts", "",
           "Selected original output, not new measurements or screenshots. Line numbers refer to the",
           "unchanged private source. Known private values and ephemeral identifier fields are redacted.",
           "Selection does not establish behavior outside each displayed interval; full-capture failures",
           "and failed/partial attempts remain in the public result JSON and final review.", ""]
    for title, source, rows in sections:
        out += [f"## {title}", "", f"Source: `{source.name}`; SHA-256 `{hashlib.sha256(source.read_bytes()).hexdigest()}`.",
                "", "```text"]
        out.extend(f"L{number}: {redact(row)}" for number, row in rows)
        out += ["```", ""]
    data = "\n".join(out).encode()
    assert audit.scan(data, "evidence/hardware/saved_transcripts.public.md", values, ssids) == 0
    target = HW / "saved_transcripts.public.md"
    with target.open("xb") as f:
        f.write(data)
    print("Saved provenance-labelled public text excerpts; private originals unchanged.")


if __name__ == "__main__":
    main()
