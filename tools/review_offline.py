"""Repeat offline checks without replacing prior evidence or the provisioned wm image.

No services, serial ports, debugger, upload target or network configuration are used.
Results use an exclusive timestamped file; full hardware/e2e verification is out of scope.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys

import run_checks as checks


def main() -> int:
    checks.host_tests()
    checks.run("python_tests", [sys.executable, "-m", "pytest", "-o", "addopts=-p no:cacheprovider", "-q", "tests/python"])
    checks.run("grafana_files_are_current", [sys.executable, "backend/grafana/generate.py", "--check"])
    checks.run("powershell_script_parses", ["powershell", "-NoProfile", "-Command",
        "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
        "(Resolve-Path 'workbench.ps1'),[ref]$null,[ref]$e); if($e){$e; exit 1}"])
    checks.static_analysis()
    checks.run("pio_clean_wm_check", [checks.PIO, "run", "-e", "wm_check", "-t", "clean"])
    build = checks.run("pio_build_wm_check", [checks.PIO, "run", "-e", "wm_check"])
    item = checks.results["pio_build_wm_check"]
    item["warnings"] = [line for line in build.splitlines() if "warning:" in line]
    if item["pass"]:
        binary = checks.ROOT / ".pio/build/wm_check/firmware.bin"
        item.update(bin_bytes=binary.stat().st_size,
                    bin_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    now = dt.datetime.now(dt.timezone.utc)
    out = checks.ROOT / "evidence/offline" / (now.strftime("%Y%m%dT%H%M%S%fZ") + "_final_review.json")
    passed = all(r["pass"] is True for r in checks.results.values())
    with out.open("x", encoding="utf-8") as f:
        json.dump({"label": "Offline integration review; NOT hardware or live service verification.",
                   "utc": now.isoformat(), "all_selected_pass": passed,
                   "not_rerun": ["provisioned wm/wm_storage builds", "upload guard CLI",
                                 "live synthetic e2e", "hardware procedures"],
                   "results": checks.results}, f, indent=2)
        f.write("\n")
    print(f"{sum(r['pass'] is True for r in checks.results.values())}/{len(checks.results)} checks passed; "
          f"{out.relative_to(checks.ROOT)}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
