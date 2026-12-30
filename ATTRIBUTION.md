# Attribution and third-party components

No project-level licence has been chosen for the original project code. The third-party
licences below are unchanged. "P1" is the same author's BCA182 Project 1
(<https://github.com/pauul14/Smart-Baby-Monitor>, local commit `f884644`). "Lab 4" is the same
author's RT-Spark-Smart-Item-Guardian (commit `dd82fd1`).

## Reused from the author's earlier projects

| Files | Source | Changes in Project 2 |
|---|---|---|
| `boards/`, `include/FreeRTOSConfig.h`, `tools/build/fpu_flags.py`, `gen_hal_conf.py`, `prepare_image.py` | P1 (originally Lab 4) | Comments; `gen_hal_conf.py` also enables the SD module. `include/stm32f4xx_hal_conf.h` is regenerated |
| `tools/build/upload_guard.py`, `tools/hw/probe_readonly.py` | P1, rewritten | New batch ids, full flash backup required, also guards `erase`/`program`/`uploadfs` |
| `tools/hw/common.py`, `serial_capture.py` | P1 | None |
| `src/bsp/clock.c`, `timebase.c`, `fault.c`, `bsp.h`, `board_pins.h` | P1 | Matrix, IR and SD pins restored from Lab 4; two IRQ priorities added |
| `src/bsp/console.c` | P1 | Interrupt-driven transmit ring instead of polling |
| `src/common/mini_printf.*` | P1 / Lab 4 | None |
| `src/core/bm_ported.*` | P1 `logic_ext.c`, `bm_core.h` | Selected functions, same logic |
| `src/core/ir_nec_codec.*`, `src/drivers/ir_nec.*`, `led_matrix.*` | Lab 4 | Hook and IRQ names |
| `src/drivers/rtc_clock.*` | Lab 4 | Reduced: never sets the time, no backup registers |
| `src/drivers/i2c_buses.*`, `font5x7.c`, `spi_flash.*` | P1 (from Lab 4) | Reused integration |
| `src/drivers/sensors.*` | P1 (from Lab 4) | AHT fetch requires a successful trigger and calibration; failed-trigger freshness checks |
| `src/drivers/lcd.c`, `bm_lcd.h` | P1 (from Lab 4) | Window/pixel output exposed for the 1.1.0 graphics layer |
| `src/drivers/board_io.*` | P1 | LED read-back and IR receiver dispatch added |
| `src/drivers/audio_in.*` | P1 | Used only as a level meter |
| `src/net/rw007.*` | P1 | Bounded waits, reset clears a pending frame, SPI re-init under the bus lock |
| `src/net/net_port.*`, `lwipopts.h`, `arch/cc.h` | P1 | TLS removed, `net_restart()` and MQTT options added |

Everything else was written for Project 2. The baby-monitor application, cry classifier, ML
files, datasets, Android application, TLS/HTTPS code, secrets and evidence of Project 1 were
**not** copied. AI assistance (Anthropic Claude Code) was used to write the code, tests and
documentation. OpenAI Codex independently reviewed the implementation and made the limited
corrections listed in `docs/codex_review.md` and the final evidence/tooling/documentation
review in `docs/final_integration_review.md`. The student must review and be able to explain all of it.

## Third-party components in this repository

| Component | Location | Version and origin | Licence |
|---|---|---|---|
| FreeRTOS kernel | `lib/FreeRTOS-Kernel/` (unmodified) | V10.3.1 from STM32CubeF4 1.28.1 | MIT (`LICENSE_MIT_header.txt`) |
| lwIP core, IPv4, Ethernet, MQTT client | `lib/lwip/` (unmodified) | 2.2.1, tag `STABLE-2_2_1_RELEASE`, archive SHA-256 `ce0b7461…539` | BSD-3-Clause (`COPYING`) |
| HAL configuration template | `include/stm32f4xx_hal_conf.h` | STMicroelectronics, STM32CubeF4 1.28.1 | BSD-3-Clause |
| Linker script structure | `boards/ldscripts/` | STMicroelectronics STM32CubeIDE | BSD-3-Clause |

## Values or protocols used; the code itself is new

| Source | Used for | Licence |
|---|---|---|
| RT-Thread-packages/rw007, commit `94df57f` | RW007 SPI protocol | Apache-2.0 |
| RT-Thread `components/drivers/wlan` v4.1.1 | JOIN command layout | Apache-2.0 |
| RT-Thread BSP `stm32f407-rt-spark` | LCD, RGB matrix and ES8388 register/timing values | Apache-2.0 |
| RT-Spark schematic, Rev HW1.1 | Pin map (the PDF is not redistributed) | per upstream |
| TDK ICM-20608-G, Dyna-Image AP3216C and Aosong AHT21 datasheets | Register maps | reference only |
| Classic 5x7 dot-matrix characters | `font5x7.c` | public domain |

## Tools and services (downloaded by PlatformIO or `workbench.ps1 setup`, not redistributed)

| Component | Version | Licence |
|---|---|---|
| PlatformIO `ststm32` platform | 19.7.1 | Apache-2.0 |
| STM32CubeF4 HAL/LL and CMSIS | 1.28.1 | BSD-3-Clause (CMSIS: Apache-2.0) |
| Eclipse Mosquitto | 2.1.4 | EPL-2.0 or EDL-1.0 |
| InfluxDB OSS | 2.10.1 | MIT |
| Grafana OSS | 12.4.16 | AGPL-3.0 (used unmodified) |
| 7-Zip (only to unpack Mosquitto) | 26.06, or an installed copy | LGPL-2.1+ (some parts differ) |
| paho-mqtt (Python) | 2.1.0 | EPL-2.0 or EDL-1.0 |
| pytest / pyserial | 8.3.4 / 3.5 | MIT / BSD-3-Clause |
| pathspec (repository-free ignore checks) | 1.1.1 | MPL-2.0 |
| MinGW-w64 GCC, Cppcheck (tests only) | PlatformIO packages | GPL |

Package hashes and where each one is published: `backend/wm/packages.py`.
