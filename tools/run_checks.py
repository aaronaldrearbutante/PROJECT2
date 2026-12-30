"""Run every offline check and record the results. No hardware is used and no service is needed.

    .\\workbench.ps1 test [--skip-build]

Writes evidence/offline/offline_checks.json. The service integration test is separate
(.\\workbench.ps1 smoke).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tools")]

import build_host  # noqa: E402
from wm.config import redact  # noqa: E402

PIO = build_host.PIO_HOME / "penv" / "Scripts" / "pio.exe"
CPPCHECK = build_host.PIO_HOME / "packages" / "tool-cppcheck" / "cppcheck.exe"
ENVS = ("wm", "wm_check", "wm_storage")
results: dict[str, dict] = {}


def run(name: str, cmd: list, ok=lambda rc, out: rc == 0, env: dict | None = None) -> str:
    print(f"== {name}", flush=True)
    p = subprocess.run([str(c) for c in cmd], cwd=ROOT, env={**os.environ, **(env or {})}, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=1800)
    out = redact(p.stdout + p.stderr)
    passed = bool(ok(p.returncode, out))
    results[name] = {"pass": passed, "exit_code": p.returncode, "tail": out.strip().splitlines()[-6:]}
    print("\n".join(out.strip().splitlines()[-25 if not passed else -2:]))
    return out


def host_tests() -> None:
    samples = build_host.HOST / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    for old in samples.glob("*.json"):                  # the Python tests must never use outdated samples
        old.unlink()
    for name, build, args in (("host_core_tests", build_host.build_core_test, [samples]),
                              ("host_sensor_driver_tests", build_host.build_sensor_test, []),
                              ("host_beacon_tests", build_host.build_beacon_test, []),
                              ("host_ui_tests", build_host.build_ui_test, [])):
        try:
            run(name, [build(), *args], env=build_host.gcc_env())
        except SystemExit as e:
            results[name] = {"pass": False, "tail": redact(str(e)).splitlines()[-10:]}
    try:
        exe = build_host.build_mock()
    except SystemExit as e:
        results["mock_refuses_the_real_namespace"] = {"pass": False, "tail": redact(str(e)).splitlines()[-10:]}
        return
    run("mock_refuses_the_real_namespace", [exe], lambda rc, out: rc == 2 and "REFUSED" in out,
        {"WM_SIM_ROOT": "bca182/wbmon"})


def static_analysis() -> None:
    if not CPPCHECK.exists():
        results["cppcheck"] = {"pass": None, "tail": ["not installed: skipped"]}
        return
    out = run("cppcheck", [CPPCHECK, "--enable=warning,performance,portability", "--std=c11", "--language=c", "--quiet",
                           "--inline-suppr", "--suppress=missingIncludeSystem", "--error-exitcode=3",
                           "-Isrc/core", "-Isrc/common", "src/core", "src/net/mqtt_link.c", "src/app", "src/common",
                           "src/drivers", "src/bsp"])
    results["cppcheck"]["findings"] = [x for x in out.splitlines() if re.search(r": (error|warning|performance|port)", x)]


def firmware() -> None:
    for env in ENVS:
        name = f"pio_build_{env}"
        run(f"pio_clean_{env}", [PIO, "run", "-e", env, "-t", "clean"])   # a full build shows every warning
        out = run(name, [PIO, "run", "-e", env])
        bdir = ROOT / ".pio" / "build" / env
        if not results[name]["pass"]:
            continue
        mem = {m[0]: {"used_bytes": int(m[1]) * (1024 if m[2] == "KB" else 1), "percent": float(m[3])}
               for m in re.findall(r"(FLASH|CCMRAM|RAM):\s+(\d+) (B|KB)\s+\d+ \w+\s+([\d.]+)%", out)}
        results[name] |= {
            "warnings": [x for x in out.splitlines() if "warning:" in x], "memory": mem,
            "elf_sha256": hashlib.sha256((bdir / "firmware.elf").read_bytes()).hexdigest(),
            "bin_sha256": hashlib.sha256((bdir / "firmware.bin").read_bytes()).hexdigest(),
            "bin_bytes": (bdir / "firmware.bin").stat().st_size}
    results["pio_build_wm"]["provisioned"] = (ROOT / "include" / "wm_secrets.h").exists()


def guard() -> None:
    """env:guardtest replaces the upload with an echo, so even a broken guard cannot reach the board."""
    cmd = [PIO, "run", "-e", "guardtest", "-t", "upload"]
    echo = "NO-HARDWARE-UPLOAD"

    def echoed(out: str) -> bool:                       # the command's own output, not PlatformIO's description
        return any(x.strip() == echo for x in out.splitlines())

    run("guard_refuses_without_approval", cmd,
        lambda rc, out: rc != 0 and "UPLOAD REFUSED" in out and not echoed(out), {"WM_APPROVED_BATCH": ""})
    run("guard_refuses_a_hardware_batch_for_another_env", cmd,
        lambda rc, out: rc != 0 and "UPLOAD REFUSED" in out and not echoed(out), {"WM_APPROVED_BATCH": "P2-HW1"})
    run("guard_allows_the_no_hardware_test", cmd,
        lambda rc, out: rc == 0 and "upload_guard: allowed" in out and echoed(out), {"WM_APPROVED_BATCH": "TEST-NOHW"})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-build", action="store_true", help="skip the PlatformIO builds and the guard test")
    a = ap.parse_args()
    host_tests()
    run("python_tests", [sys.executable, "-m", "pytest", "tests/python"])
    run("grafana_files_are_current", [sys.executable, "backend/grafana/generate.py", "--check"])
    run("powershell_script_parses", ["powershell", "-NoProfile", "-Command",
        "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path 'workbench.ps1'),"
        "[ref]$null,[ref]$e); if($e){$e; exit 1}"])
    static_analysis()
    if not a.skip_build:
        firmware()
        guard()
    failed = [k for k, v in results.items() if v["pass"] is False]
    skipped = [k for k, v in results.items() if v["pass"] is None] + (["firmware builds", "guard"] if a.skip_build else [])
    out = ROOT / "evidence" / "offline" / "offline_checks.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "label": "Offline checks only. NOT hardware verification.",
        "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "all_pass": not failed and not skipped, "failed": failed, "skipped": skipped, "results": results},
        indent=1) + "\n", encoding="utf-8")
    print(f"\n{sum(v['pass'] is True for v in results.values())} passed, failed: {failed or 'none'}, "
          f"skipped: {skipped or 'none'} -> {out.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
