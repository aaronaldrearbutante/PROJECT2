"""Value-free publication audit of candidate files, Git index, and every reachable blob.

Run with the real ignored credentials available. This is a local data audit, not a
vulnerability assessment or a substitute for visually inspecting published images.
"""
from __future__ import annotations

import argparse
import ast
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess

import pathspec

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def private_values():
    values, ssids = set(), set()

    def collect(obj):
        if isinstance(obj, dict):
            for value in obj.values():
                collect(value)
        elif isinstance(obj, list):
            for value in obj:
                collect(value)
        elif isinstance(obj, str) and len(obj) >= 8:
            values.add(obj)

    cfg = ROOT / "secrets/backend.local.json"
    if cfg.exists():
        collect(json.loads(cfg.read_text(encoding="utf-8")))
    headers = [ROOT / "include/wm_secrets.h", *ROOT.glob("private/snapshots/wm_secrets*.h")]
    for header in headers:
        if not header.exists():
            continue
        for name, literal in re.findall(r'^#define\s+(WM_\w+)\s+("(?:[^"\\]|\\.)*")',
                                        header.read_text(encoding="utf-8"), re.M):
            if not any(word in name for word in ("PASS", "KEY", "SSID", "HOST")):
                continue
            value = ast.literal_eval(literal)
            if value in ("auto", "127.0.0.1"):
                continue
            (ssids if "SSID" in name else values).update((value, literal[1:-1]))
    home = str(Path.home())
    values.update((home, home.replace("\\", "/"), home.replace("\\", "\\\\")))
    # DHCP can change after provisioning; saved hardware logs reveal addresses that
    # no longer occur in the current private configuration. Do not print them.
    for log in (ROOT / "evidence/hardware").glob("*.log"):
        for value in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", log.read_text(errors="replace")):
            try:
                addr = ipaddress.IPv4Address(value)
            except ValueError:
                continue
            if not value.endswith(".0") and any(addr in ipaddress.ip_network(n) for n in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                values.add(value)
    return {v.encode() for v in values if v}, {v.encode() for v in ssids if v}


def candidates():
    if (ROOT / ".git").exists():
        yield from sorted({p.decode() for p in git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0") if p})
        return
    spec = pathspec.GitIgnoreSpec.from_lines((ROOT / ".gitignore").read_text().splitlines())
    for folder, dirs, files in os.walk(ROOT):
        rel = Path(folder).relative_to(ROOT)
        dirs[:] = [d for d in dirs if d != ".git" and ((rel / d).as_posix() == "evidence/hardware" or
                   not spec.match_file((rel / d).as_posix() + "/"))]
        for name in files:
            p = (rel / name).as_posix()
            if not spec.match_file(p):
                yield p


def forbidden(path):
    p = path.lower()
    parts = p.split("/")
    return (any(x in parts for x in ("private", "secrets", ".pio", ".runtime", ".tools", ".venv",
                                    ".claude", ".codex", ".agents", "__pycache__"))
            or parts[-1] == "claude.md" or p == "include/wm_secrets.h"
            or p.startswith("docs/bca182_project2_repo_files/")
            or p.startswith(("evidence/raw/", "evidence/hardware/images/"))
            or (parts[-1].startswith(".env") and parts[-1] != ".env.example")
            or p.endswith((".env", ".local.json", ".local.ini", ".local.toml"))
            or (p.endswith(".pdf") and p != "docs/bca182_project2_lab_report_final.pdf")
            or p.endswith((".elf", ".bin", ".hex", ".exe", ".dll", ".zip", ".log",
                           ".jpg", ".jpeg", ".heic", ".mp4", ".wav", ".pem", ".key", ".pyc"))
            or (p.startswith("evidence/hardware/") and not
                (p.endswith((".public.json", ".public.md")) or p == "evidence/hardware/readme.md")))


def scan(data, path, values, ssids):
    needles = values | {s for s in ssids if not (path.startswith("lib/") and len(s) < 8)}
    markers = (rb"-----BEGIN [A-Z ]*PRIVATE KEY-----", rb"gh[pousr]_[A-Za-z0-9]{30,}",
               rb"github_pat_[A-Za-z0-9_]{30,}", rb"AKIA[A-Z0-9]{16}")
    def contains(value):
        if re.fullmatch(rb"(?:\d{1,3}\.){3}\d{1,3}", value):
            return bool(re.search(rb"(?<![\d.])" + re.escape(value) + rb"(?![\d.])", data))
        return value in data
    return sum(contains(v) for v in needles) + sum(bool(re.search(p, data)) for p in markers)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--ref", help="Audit this outgoing branch instead of all refs (requires --history)")
    a = ap.parse_args()
    if a.ref and not a.history:
        ap.error("--ref requires --history")
    history_refs = [a.ref] if a.ref else ["--all"]
    values, ssids = private_values()
    files = list(candidates())
    bad_paths = sum(forbidden(p) for p in files)
    matches = sum(scan((ROOT / p).read_bytes(), p, values, ssids) for p in files)
    staged = blobs = commits = 0
    if (ROOT / ".git").exists():
        for row in git("ls-files", "--stage", "-z").split(b"\0"):
            if not row:
                continue
            info, raw_path = row.split(b"\t", 1)
            p = raw_path.decode()
            oid = info.split()[1].decode()
            staged += 1
            bad_paths += bool(forbidden(p))
            matches += scan(git("cat-file", "blob", oid), p, values, ssids)
        if a.history:
            for row in git("rev-list", "--objects", *history_refs).decode().splitlines():
                oid, _, p = row.partition(" ")
                if git("cat-file", "-t", oid).strip() != b"blob":
                    continue
                blobs += 1
                bad_paths += bool(forbidden(p))
                matches += scan(git("cat-file", "blob", oid), p, values, ssids)
            # Check every tree as well: one blob may have multiple historical paths.
            for oid in git("rev-list", *history_refs).decode().splitlines():
                commits += 1
                bad_paths += sum(forbidden(p.decode()) for p in
                                 git("ls-tree", "-r", "--name-only", "-z", oid).split(b"\0") if p)
    result = {"candidate_files": len(files), "index_files": staged, "history_blobs": blobs,
              "history_commits": commits, "forbidden_paths": bad_paths, "private_value_matches": matches,
              "history_ref": a.ref or "--all",
              "real_credentials_available": (ROOT / "include/wm_secrets.h").exists() and
                                            (ROOT / "secrets/backend.local.json").exists(),
              "pass": bad_paths == 0 and matches == 0}
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
