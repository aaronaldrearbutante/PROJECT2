"""Project-local, portable installation of the pinned services (no admin rights, no system install).

Every package is checked against a pinned SHA-256 before it is unpacked, and nothing is executed
during installation. The Mosquitto project only publishes a Windows installer, so 7-Zip unpacks
the installer file instead of running it.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import pathlib
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile

from .config import TOOLS

DL = TOOLS / "dl"
# name -> (URL, SHA-256, where the hash is published)
PACKAGES = {
    "mosquitto": ("https://mosquitto.org/files/binary/win64/mosquitto-2.1.4-install-windows-x64.exe",
                  "034017c8f8e3b5b86bdbd971f6c5184370311058e4de7b96a0f10204bbb9e7c8",
                  "microsoft/winget-pkgs EclipseFoundation.Mosquitto 2.1.4"),
    "influxdb": ("https://dl.influxdata.com/influxdb/releases/influxdb2-2.10.1-windows_amd64.zip",
                 "56d4a62b78c5baf1553f2d5ed47c5389fb429f0e4412761554019c7f80540cfd",
                 "InfluxDB v2.10.1 GitHub release notes"),
    "grafana": ("https://dl.grafana.com/oss/release/grafana-12.4.16.windows-amd64.zip",
                "1c651b08edb945c1c3c7d335c240864570194cbfec2da824434b259574e36faf",
                "dl.grafana.com .sha256 file"),
}
# Only used to unpack the Mosquitto installer. Hash: microsoft/winget-pkgs 7zip.7zip 26.06 (x64)
SEVEN_ZIP = ("https://github.com/ip7z/7zip/releases/download/26.06/7z2606-x64.exe",
             "9b697f65ecc2d9b0152f5ee96d72dde522a7827690349d9307935dacf40f42ec")
EXES = {"mosquitto": "mosquitto.exe", "influxdb": "influxd.exe", "grafana": "grafana.exe"}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_exe(name: str) -> pathlib.Path | None:
    hits = sorted((TOOLS / name).rglob(EXES[name])) if (TOOLS / name).exists() else []
    return hits[0] if hits else None


def download(url: str, digest: str, attempts: int = 200) -> pathlib.Path:
    """Resumable download (mosquitto.org closes long transfers), then a mandatory hash check."""
    DL.mkdir(parents=True, exist_ok=True)
    final = DL / url.rsplit("/", 1)[1]
    if final.exists() and sha256(final) == digest:
        return final
    part = final.with_name(final.name + ".part")
    for n in range(attempts):
        have = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                shutil.copyfileobj(r, f, 1 << 16)
        except urllib.error.HTTPError as e:
            if e.code != 416:                                # 416: the file is already complete
                print(f"  attempt {n + 1}: HTTP {e.code}")
                continue
        except (OSError, http.client.HTTPException) as e:
            print(f"  attempt {n + 1}: {type(e).__name__} at {part.stat().st_size if part.exists() else 0} bytes")
            continue
        if sha256(part) == digest:
            os.replace(part, final)
            return final
        if part.stat().st_size <= have:                      # complete but wrong
            part.unlink()
            break
    raise SystemExit(f"Download of {final.name} failed or its SHA-256 does not match. Nothing was installed.")


def seven_zip() -> pathlib.Path:
    """7z.exe: an installed copy, or a project-local one. Windows' own tar.exe (bsdtar) reads the
    7-Zip installer as the 7z archive it is, so that installer is not executed either."""
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base and (pathlib.Path(base) / "7-Zip" / "7z.exe").exists():
            return pathlib.Path(base) / "7-Zip" / "7z.exe"
    dest = TOOLS / "7zip"
    exe = dest / "7z.exe"
    if not exe.exists():
        archive = download(*SEVEN_ZIP)
        dest.mkdir(parents=True, exist_ok=True)
        tar = pathlib.Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "tar.exe"
        r = subprocess.run([str(tar), "-xf", str(archive), "-C", str(dest), "7z.exe", "7z.dll"],
                           capture_output=True, text=True)
        if r.returncode != 0 or not exe.exists():
            raise SystemExit(f"Windows tar.exe could not unpack {archive.name}: {r.stderr[-200:]}")
    return exe


def _unpack(name: str, archive: pathlib.Path, out: pathlib.Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            base = out.resolve()
            for info in z.infolist():                        # refuse paths that leave the target folder
                if not (base / info.filename).resolve().is_relative_to(base):
                    raise SystemExit(f"{archive.name} contains an unsafe path")
            z.extractall(out)
        return
    r = subprocess.run([str(seven_zip()), "x", "-y", f"-o{out}", str(archive)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"7-Zip could not unpack {archive.name}: {r.stdout[-300:]}")


def _rename(src: pathlib.Path, dst: pathlib.Path, seconds: float = 120) -> None:
    """Rename a freshly unpacked folder. Antivirus scanners may hold its files open for a while."""
    end = time.monotonic() + seconds
    while True:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(2)


def install(name: str) -> pathlib.Path:
    """Return the service executable, installing the package below .tools/ if necessary."""
    exe = find_exe(name)
    if exe:
        return exe
    url, digest, origin = PACKAGES[name]
    print(f"{name}: downloading and verifying (SHA-256 from {origin})")
    archive = download(url, digest)
    tmp, dest = TOOLS / f"{name}.tmp", TOOLS / name
    for d in (tmp, dest):                                    # leftovers of an interrupted setup, only below .tools/
        if d.exists():
            shutil.rmtree(d)
    tmp.mkdir(parents=True)
    _unpack(name, archive, tmp)
    _rename(tmp, dest)
    exe = find_exe(name)
    if not exe:
        raise SystemExit(f"{EXES[name]} was not found in {archive.name}")
    return exe
