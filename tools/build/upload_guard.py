"""PlatformIO post-script: refuse every upload that is not covered by an approved session (fail closed).

Adapted from BCA182 Project 1 tools/build/upload_guard.py. An upload proceeds only if ALL hold:
  G1 WM_APPROVED_BATCH names a batch in BATCH_ENVS that covers the current environment;
  G2 evidence/hardware/preflight_latest.json (written only by a PASS of tools/hw/probe_readonly.py,
     which also backs up the installed firmware) is at most MAX_AGE_S old; the backup still matches;
  G3 the ELF has exactly the SHA-256 in evidence/hardware/prepared_<batch>.json, i.e. the image
     that was reviewed and its sector map is in scope. Any changed image needs review;
  G4 this batch has not attempted its single upload (consumed before the uploader starts).
Building (`pio run`) is never affected. Every decision is recorded in evidence/hardware/.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib

MAX_AGE_S = 20 * 60
# P2-HW2: broker discovery + LCD design (firmware 1.1.0). Defined in advance; usable only after the user's
# explicit approval, a fresh PASS preflight (which backs up the installed P2-HW1 image) and a reviewed pin.
BATCH_ENVS = {"P2-HW1": {"wm"}, "P2-HW2": {"wm"}, "P2-STORAGE": {"wm_storage"}, "TEST-NOHW": {"guardtest"}}
PIN_REQUIRED = {"P2-HW1", "P2-HW2", "P2-STORAGE"}
SECTOR_LIMIT = {"P2-HW1": 4, "P2-HW2": 4}
GUARDED_TARGETS = ("upload", "program", "erase", "uploadfs")


def decide(batch: str | None, env_name: str, preflight: dict | None, now: dt.datetime) -> tuple[bool, str]:
    if not batch or batch not in BATCH_ENVS:
        return False, "G1: WM_APPROVED_BATCH is not set to an approved batch id"
    if env_name not in BATCH_ENVS[batch]:
        return False, f"G1: batch {batch} does not cover env '{env_name}'"
    if batch == "TEST-NOHW":
        return True, "ok (no-hardware test batch)"
    if not preflight or preflight.get("pass") is not True:
        return False, "G2: no PASS preflight (run tools/hw/probe_readonly.py)"
    if not preflight.get("backup_sha256"):
        return False, "G2: preflight has no backup of the installed firmware"
    try:
        age = (now - dt.datetime.fromisoformat(preflight["utc"])).total_seconds()
    except (KeyError, ValueError, TypeError):
        return False, "G2: preflight record unreadable"
    if not 0 <= age <= MAX_AGE_S:
        return False, f"G2: preflight is {age:.0f} s old (allowed 0..{MAX_AGE_S})"
    return True, "ok"


def check_pin(batch: str | None, env_name: str, elf_sha256: str | None, pin: dict | None) -> tuple[bool, str]:
    if batch not in PIN_REQUIRED:
        return True, "ok"
    if not pin:
        return False, f"G3: no prepared_{batch}.json (run tools/build/prepare_image.py and review it)"
    if pin.get("env") != env_name:
        return False, f"G3: the reviewed image is for env '{pin.get('env')}', not '{env_name}'"
    if pin.get("batch") != batch:
        return False, "G3: prepared image belongs to a different batch"
    sectors = pin.get("sectors")
    if not isinstance(sectors, list) or not sectors or any(type(n) is not int for n in sectors):
        return False, "G3: missing flash sector map"
    if batch in SECTOR_LIMIT and (min(sectors) != 0 or max(sectors) > SECTOR_LIMIT[batch]):
        return False, f"G3: {batch} covers only sectors 0-{SECTOR_LIMIT[batch]}"
    if not elf_sha256 or pin.get("elf_sha256") != elf_sha256:
        return False, "G3: the ELF differs from the reviewed image (rebuilt?)"
    return True, "ok"


def load_json(path: pathlib.Path) -> dict | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def check_backup(hw: pathlib.Path, preflight: dict | None) -> tuple[bool, str]:
    """Check bytes privately; never print or decode the installed firmware."""
    try:
        path = (hw / preflight["backup_file"]).resolve()
        path.relative_to((hw / "images").resolve())
        if path.stat().st_size != 1024 * 1024:
            return False, "G2: backup is not the complete 1 MB flash"
        if hashlib.sha256(path.read_bytes()).hexdigest() != preflight["backup_sha256"]:
            return False, "G2: backup hash changed"
    except (OSError, KeyError, TypeError, ValueError):
        return False, "G2: backup is missing or outside the private images directory"
    return True, "ok"


def reserve_upload(hw: pathlib.Path, batch: str, sha: str) -> tuple[bool, str]:
    """Consume approval before invoking the uploader, including if that attempt fails."""
    try:
        with (hw / f"consumed_{batch}.json").open("x", encoding="utf-8") as f:
            json.dump({"batch": batch, "elf_sha256": sha,
                       "utc": dt.datetime.now(dt.timezone.utc).isoformat()}, f)
    except FileExistsError:
        return False, "G4: this batch already attempted its one upload; stop for a new review and approval"
    except OSError:
        return False, "G4: cannot record the upload attempt"
    return True, "ok"


def _guard(source, target, env):  # noqa: ARG001 - SCons signature
    hw = pathlib.Path(env.subst("$PROJECT_DIR")) / "evidence" / "hardware"
    now = dt.datetime.now(dt.timezone.utc)
    env_name = env.subst("$PIOENV")
    batch = os.environ.get("WM_APPROVED_BATCH")
    preflight = load_json(hw / "preflight_latest.json")
    pin = load_json(hw / f"prepared_{batch}.json") if batch in BATCH_ENVS else None
    elf = pathlib.Path(env.subst("$BUILD_DIR")) / "firmware.elf"
    sha = hashlib.sha256(elf.read_bytes()).hexdigest() if elf.exists() else None
    ok, why = decide(batch, env_name, preflight, now)
    if ok:
        ok, why = check_pin(batch, env_name, sha, pin)
    if ok and batch in PIN_REQUIRED:
        ok, why = check_backup(hw, preflight)
    hw.mkdir(parents=True, exist_ok=True)
    if ok and batch in PIN_REQUIRED:
        ok, why = reserve_upload(hw, batch, sha)
    (hw / f"upload_{now.strftime('%Y%m%dT%H%M%S%fZ')}.json").write_text(json.dumps(
        {"utc": now.isoformat(timespec="seconds"), "env": env_name, "batch": batch, "allowed": ok,
         "reason": why, "elf_sha256": sha}, indent=2) + "\n", encoding="utf-8")
    if not ok:
        print(f"UPLOAD REFUSED by upload_guard: {why}")
        env.Exit(1)
    print(f"upload_guard: allowed ({batch}, env {env_name}, elf {(sha or 'none')[:16]})")


try:
    Import("env")  # noqa: F821 - provided by SCons when run as a PlatformIO extra script
    env.AddPreAction("upload", _guard)  # noqa: F821
    def _refuse_other(source, target, env):
        print("UPLOAD REFUSED: approval covers only the reviewed upload, never program/erase/uploadfs")
        env.Exit(1)
    for _t in GUARDED_TARGETS[1:]:
        env.AddPreAction(_t, _refuse_other)  # noqa: F821
except NameError:
    pass  # imported by unit tests
