"""Compile the host programs with PlatformIO's MinGW GCC (no hardware, no network)."""
from __future__ import annotations

import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
PIO_HOME = pathlib.Path(os.environ.get("PLATFORMIO_CORE_DIR", pathlib.Path.home() / ".platformio"))
MINGW = PIO_HOME / "packages" / "toolchain-gccmingw32" / "bin"
HOST = ROOT / ".pio" / "host"
LW = "lib/lwip/src"
CORE = ["src/core/wm_control.c", "src/core/wm_json.c", "src/core/wm_sense.c", "src/common/mini_printf.c"]
BASE = ["-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Isrc/core",
        "-Isrc/common", "-Itests/host"]


def gcc_env() -> dict:
    return {**os.environ, "PATH": f"{MINGW}{os.pathsep}{os.environ['PATH']}"}


def compile_c(name: str, args: list[str]) -> pathlib.Path:
    gcc = MINGW / "gcc.exe"
    if not gcc.exists():
        raise SystemExit("MinGW is missing. Install it once with:  pio pkg install -g -t platformio/toolchain-gccmingw32")
    HOST.mkdir(parents=True, exist_ok=True)
    exe = HOST / f"{name}.exe"
    r = subprocess.run([str(gcc), *BASE, *args, "-lm", "-o", str(exe)], cwd=ROOT, env=gcc_env(),
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"{name} did not compile:\n{r.stdout}{r.stderr}")
    return exe


def build_core_test() -> pathlib.Path:
    return compile_c("test_core", ["tests/host/test_core.c", *CORE, "src/core/bm_ported.c", "src/core/ir_nec_codec.c"])


def build_beacon_test() -> pathlib.Path:
    return compile_c("test_beacon", ["tests/host/test_beacon.c", "src/core/wm_beacon.c", "src/core/wm_sha256.c",
                                     "src/common/mini_printf.c"])


def build_ui_test() -> pathlib.Path:
    return compile_c("test_ui", ["-Isrc/app", "-Isrc/drivers", "tests/host/test_ui.c", "tests/host/lcd_fb.c",
                                 "src/app/ui.c", "src/drivers/wb_gfx.c", "src/drivers/wb_font.c", *CORE])


def build_sensor_test() -> pathlib.Path:
    return compile_c("test_sensors", ["-Itests/host/stubs", "-Isrc/drivers", "tests/host/test_sensors.c",
                                      "src/drivers/sensors.c"])


def build_mock() -> pathlib.Path:
    """Mock device: the firmware's mqtt_link.c and core, plus lwIP's unmodified mqtt.c."""
    return compile_c("host_device", [
        "-Isrc/net", f"-I{LW}/include", "tests/host/host_device.c", "tests/host/lwip_winsock.c", "src/net/mqtt_link.c",
        *CORE, f"{LW}/apps/mqtt/mqtt.c", f"{LW}/core/pbuf.c", f"{LW}/core/mem.c", f"{LW}/core/memp.c",
        f"{LW}/core/def.c", f"{LW}/core/ipv4/ip4_addr.c", "-lws2_32"])
