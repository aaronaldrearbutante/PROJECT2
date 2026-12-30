"""Read-only preflight for an APPROVED hardware session. Needs --i-have-approval.

Adapted from BCA182 Project 1. Through the onboard ST-LINK it:
  * identifies the MCU (device id 0x413, 1024 KB flash);
  * reads the complete 1 MB internal flash into a local backup file, so that the currently
    installed firmware (Project 1) can be restored later. The backup may contain Wi-Fi
    credentials: it stays in the git-ignored evidence/hardware/images/ folder.
OpenOCD only runs `init` and memory reads: no reset, halt, erase or program command. The stock
target script also sets debug bits (DBGMCU_CR, DBGMCU_APB1_FZ) that are cleared at power-off.

Only a complete PASS writes evidence/hardware/preflight_latest.json, which the upload guard needs.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys

from common import OPENOCD, OPENOCD_SCRIPTS, ROOT, list_stlink_ports, redact, run, sha256, utc_stamp, write_json

HW = ROOT / "evidence" / "hardware"
PREFLIGHT = HW / "preflight_latest.json"
FLASH_BYTES = 1024 * 1024
READS = {"idcode": ("mdw 0xE0042000", "e0042000", 1), "flash_kb": ("mdh 0x1FFF7A22", "1fff7a22", 1),
         "vectors": ("mdw 0x08000000 2", "08000000", 2),
         "uid": ("mdw 0x1FFF7A10 3", "1fff7a10", 3)}
LINE = re.compile(r"^0x([0-9a-fA-F]{8}):((?:\s+[0-9a-fA-F]+)+)\s*$", re.M)


def openocd_cmd(dump_path: str) -> list[str]:
    cmd = [str(OPENOCD), "-s", str(OPENOCD_SCRIPTS), "-f", "interface/stlink.cfg", "-c", "transport select swd",
           "-f", "target/stm32f4x.cfg", "-c", "reset_config none", "-c", "init"]
    for text, _, _ in READS.values():
        cmd += ["-c", text]
    return cmd + ["-c", "dump_image {%s} 0x08000000 %d" % (dump_path.replace("\\", "/"), FLASH_BYTES),
                  "-c", "shutdown"]


def parse_reads(text: str) -> dict[str, list[int]]:
    seen = {a.lower(): [int(w, 16) for w in words.split()] for a, words in LINE.findall(text)}
    return {n: seen[addr] for n, (_, addr, count) in READS.items() if len(seen.get(addr, [])) == count}


def evaluate(n_stlink: int, rc: int | None, text: str, dump_size: int | None) -> dict[str, bool]:
    r = parse_reads(text or "")
    vectors = r.get("vectors", [0, 0])
    return {"one_stlink": n_stlink == 1, "openocd_ok": rc == 0, "all_values_read": len(r) == len(READS),
            "device_id_0x413": "idcode" in r and r["idcode"][0] & 0xFFF == 0x413,
            "flash_1024_kb": r.get("flash_kb") == [1024], "full_flash_backup": dump_size == FLASH_BYTES,
            "plausible_installed_vectors": 0x20000000 < vectors[0] <= 0x20020000 and vectors[0] % 8 == 0 and
            0x08000000 <= (vectors[1] & ~1) < 0x08100000 and bool(vectors[1] & 1),
            "unique_device_id_read": "uid" in r and r["uid"] not in ([0] * 3, [0xFFFFFFFF] * 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--i-have-approval", action="store_true",
                    help="the user approved this hardware session (this program connects to the board)")
    if not ap.parse_args(argv).i_have_approval:
        print("STOP: this connects to the board's debugger. Run it only in an approved hardware session.")
        return 2
    PREFLIGHT.unlink(missing_ok=True)               # an old PASS must never allow a new upload
    images = HW / "images"
    images.mkdir(parents=True, exist_ok=True)
    stamp = utc_stamp()
    dump = images / f"backup_before_project2_{stamp}.bin"
    ports = [p for p in list_stlink_ports() if p["is_stlink"]]
    rc, text = None, ""
    if len(ports) == 1:
        try:
            p = run(openocd_cmd(str(dump)), timeout=180)
            rc, text = p.returncode, p.stdout + p.stderr
        except Exception as e:  # noqa: BLE001 - timeout or missing tool means STOP
            text = f"openocd did not run: {type(e).__name__}"
    checks = evaluate(len(ports), rc, text, dump.stat().st_size if dump.exists() else None)
    ok = all(checks.values())
    rec = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "pass": ok, "checks": checks,
           "values": {k: [hex(x) for x in v] for k, v in parse_reads(text).items()},
           "backup_sha256": sha256(dump) if ok else None, "backup_file": f"images/{dump.name}" if ok else None}
    write_json(HW / f"probe_{stamp}.json", rec)
    if not ok:
        (HW / f"probe_{stamp}.log").write_text(redact(text), encoding="utf-8")
    for k, v in checks.items():
        print(f"{'PASS' if v else 'STOP'}  {k}")
    if ok:
        write_json(PREFLIGHT, rec)
        print("PASS: the installed firmware is backed up; the upload guard accepts this result for 20 minutes.")
    else:
        print("STOP: do not upload. Report this result.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
