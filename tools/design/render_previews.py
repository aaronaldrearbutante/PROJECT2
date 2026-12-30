"""Render the LCD design previews from the host UI test (SIMULATED, not photos of the board).

Builds and runs tests/host/test_ui.c, which writes raw 240 x 240 RGB565 frames, and converts them to PNG
(2x, nearest neighbour) in docs/design/. The welcome frames become one animated PNG (APNG, plays in
browsers). Pure Python: zlib + struct, no imaging library.

Run:  .venv\\Scripts\\python.exe tools\\design\\render_previews.py
"""
from __future__ import annotations

import pathlib
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_host  # noqa: E402

OUT = ROOT / "docs" / "design"
SCALE = 2
STILLS = {"overview": "lcd_overview", "overview_alerts": "lcd_overview_alerts",
          "overview_muted_led_on": "lcd_overview_muted_led_on", "overview_faults": "lcd_overview_searching_fault",
          "system": "lcd_system", "welcome_settled": "lcd_welcome_settled"}


def rgb_rows(raw: bytes) -> list[bytes]:
    px = struct.unpack("<57600H", raw)
    rows = []
    for y in range(240):
        line = bytearray()
        for x in range(240):
            c = px[y * 240 + x]
            r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
            line += bytes(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))) * SCALE
        rows += [bytes(line)] * SCALE
    return rows


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def idat(rows: list[bytes]) -> bytes:
    return zlib.compress(b"".join(b"\x00" + r for r in rows), 9)


def png(rows: list[bytes]) -> bytes:
    w, h = len(rows[0]) // 3, len(rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", idat(rows)) + chunk(b"IEND", b""))


def apng(frames: list[list[bytes]], delays_ms: list[int]) -> bytes:
    w, h = len(frames[0][0]) // 3, len(frames[0])
    out = [b"\x89PNG\r\n\x1a\n", chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)),
           chunk(b"acTL", struct.pack(">II", len(frames), 0))]
    seq = 0
    for i, (rows, d) in enumerate(zip(frames, delays_ms)):
        out.append(chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, h, 0, 0, d, 1000, 0, 0)))
        seq += 1
        data = idat(rows)
        if i == 0:
            out.append(chunk(b"IDAT", data))
        else:
            out.append(chunk(b"fdAT", struct.pack(">I", seq) + data))
            seq += 1
    out.append(chunk(b"IEND", b""))
    return b"".join(out)


def main() -> int:
    exe = build_host.build_ui_test()
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([str(exe), tmp], env=build_host.gcc_env(), capture_output=True, text=True)
        print(r.stdout.strip().splitlines()[-1])
        if r.returncode:
            print(r.stdout)
            return 1
        d = pathlib.Path(tmp)
        OUT.mkdir(parents=True, exist_ok=True)
        for src, name in STILLS.items():
            (OUT / f"{name}_SIMULATED.png").write_bytes(png(rgb_rows((d / f"{src}.rgb565").read_bytes())))
        welcome = sorted(d.glob("welcome_[0-9]*.rgb565"))
        frames = [rgb_rows(p.read_bytes()) for p in welcome]
        delays = [200] * (len(frames) - 1) + [1200]
        (OUT / "lcd_welcome_animation_SIMULATED.png").write_bytes(apng(frames, delays))
    print(f"wrote {len(STILLS)} stills and a {len(frames)}-frame animation to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
