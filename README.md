# IoT Workbench Condition and Equipment Movement Monitor

BCA182 Project 2: logging, monitoring and control with the RT-Spark (STM32F407ZGT6).

The board measures temperature, humidity, light, proximity, motion and sound level at a shared
workbench. It detects when equipment is moved, gives local alerts, and has an indicator LED that
can be controlled with MQTT commands or a button.

```
RT-Spark (STM32Cube HAL + FreeRTOS) -> RW007 Wi-Fi -> Mosquitto -> Python ingestion -> InfluxDB -> Grafana
                                    <- cmd/indicator / ack -> command client
```

> **Status: firmware 1.1.0 tested on the real board on 2026-12-03.** The saved 30.5-minute run
> received and stored 367/367 messages; control passed 25/25 and latency 20/20.
> The LCD redraw target failed (43.657 ms versus 40 ms). See the
> [final review](docs/final_integration_review.md), [submission checklist](docs/submission_readiness.md),
> and [verification matrix](docs/verification_matrix.md).
>
> This is a classroom prototype, not a safety or security device.

| Document | Content |
|---|---|
| [docs/BCA182_Project2_Lab_Report_Final.pdf](docs/BCA182_Project2_Lab_Report_Final.pdf) | Final laboratory report, dated December 6, 2026; includes reviewed board photos and demo screenshots |
| [docs/requirements_matrix.md](docs/requirements_matrix.md) | Every assignment requirement and rubric item |
| [docs/architecture.md](docs/architecture.md) | Diagram, tasks, MQTT, InfluxDB, Grafana, priority and security |
| [docs/hardware/inventory.md](docs/hardware/inventory.md) | Components, pins and limitations |
| [docs/hardware/session_plan.md](docs/hardware/session_plan.md) | Approval list and steps for the board tests |
| [docs/verification_matrix.md](docs/verification_matrix.md) | Tests and results |
| [docs/codex_review.md](docs/codex_review.md) | Independent review, corrections and hardware readiness |
| [docs/report_draft.md](docs/report_draft.md) | Laboratory report draft |
| [docs/git_history.md](docs/git_history.md) | Categorized local commit catalog and audit scope |
| [ATTRIBUTION.md](ATTRIBUTION.md) | Reused code and licences |

## 1. Requirements

- 64-bit Windows 10 or 11, VS Code with PlatformIO (tested with PlatformIO Core 6.2.0), and Git.
- About 2 GB of free disk space and 1 GB of free memory.
- Internet access for the first build and setup. Administrator rights are not needed, except to
  add the firewall rule for the board.
- For the host tests, install the compiler once:
  `& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" pkg install -g -t platformio/toolchain-gccmingw32`
- For the board tests: an RT-Spark, a USB-C data cable, and a 2.4 GHz WPA2 network.

## 2. Build the firmware

Building never touches the board.

```powershell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"
& $pio run -e wm_check
```

| Environment | Purpose |
|---|---|
| `wm` | The real firmware. It needs `include/wm_secrets.h` (step 5). **Without that file it still builds, but networking is disabled** |
| `wm_check` | Full build with placeholder credentials (about 125 KB). It cannot connect, and its upload is always refused |
| `wm_storage` | Optional external-flash test. It needs separate approval |
| `guardtest` | Tests the upload guard. Its "upload" only prints a message |

The custom board settings are in `boards/rt_spark_f407zg.json`: 168 MHz, 1 MB flash, 128 KB
RAM and ST-LINK. The custom linker script puts the FreeRTOS heap in the 64 KB CCM RAM. Don't use
`pio debug`: it resets the board and can write to its flash.

## 3. Set up and start the backend

```powershell
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 setup
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 start
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 status
```

`setup` creates `.venv`, random local passwords in `secrets/`, and project-only copies of
Mosquitto, InfluxDB and Grafana in `.tools/`. It checks each download's SHA-256 and never runs
an installer. Mosquitto's website can be very slow, but an interrupted download continues when
you run `setup` again.

The first `start` creates the InfluxDB buckets and access tokens, and loads the Grafana
dashboards and alerts. Open <http://127.0.0.1:3000> (user `admin`). To see the password, run
`workbench.ps1 password` in your own terminal.

| Command | Action |
|---|---|
| `start` / `stop` | Start or stop all services, or one with `--only mosquitto` (or `influxdb`, `grafana`, `ingest`). `start -Lan` also lets the board connect |
| `status` | Check every service; also shows ingestion counters |
| `command on`, `command off` | Send a command and wait for its ack |
| `command latency`, `command malformed`, `command watch` | Time commands, send invalid ones, or show live messages |
| `test` | All offline checks (about 2 minutes) |
| `smoke` | Synthetic end-to-end test (about 3 minutes) |

Add `--test` to a command to use the mock device instead of the board.
Logs are in `.runtime/logs/`. `stop` only ends processes that this project started.

## 4. Test without the board

```powershell
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 test
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 smoke
```

Results are saved in `evidence/offline/`. The mock device runs the firmware's own MQTT,
command and movement code with **synthetic** sensor values. It uses a separate topic, a
separate database bucket, and a dashboard marked **SYNTHETIC TEST DATA**. The mock results
don't prove that the board works.

For a final review that preserves existing evidence and the provisioned `wm` image, use:

```powershell
.venv\Scripts\python tools\review_offline.py
.venv\Scripts\python tools\audit_publication.py --history --ref main
```

`review_offline.py` rebuilds only `wm_check` and writes a new timestamped JSON record.
The ordinary `test` command rebuilds all firmware environments and replaces its main result
file; `smoke` starts local services and replaces synthetic evidence. Keep historical evidence
before running those commands. The publication scan needs the original ignored credentials
to compare real values and does not inspect image pixels.

## 5. Add the Wi-Fi details

Run this in your own terminal, and never share the password in a chat:

```powershell
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 provision
```

It asks for the Wi-Fi name and password, then creates the git-ignored `include/wm_secrets.h`. The
template is `include/wm_secrets.example.h`. Rebuild `wm` afterwards.

**The laptop's address can change without a new firmware (firmware 1.1.0).** The board does not store
the broker's address. `start -Lan` detects the laptop's current LAN address and runs a small service
that announces it every 2 s, signed with a private key made at setup. The board connects only to
an address from a correctly signed announcement (`docs/design/broker_discovery.md`). To switch an
existing `wm_secrets.h` to this mode without retyping the Wi-Fi password:
`.\workbench.ps1 provision --broker-auto`. **Tested on the board on 2026-12-03** (firmware 1.1.0). It
found the laptop's new DHCP address and was ready 3.8 s after the Wi-Fi join. It rejected an
announcement with a wrong key and ignored an older one (`RESUME.md`).

**Never share a provisioned firmware file: it contains the passwords.**

## 6. Upload gate

An upload erases part of the flash, replaces the installed firmware and resets the board.
`tools/build/upload_guard.py` refuses it unless **all** of these are true:

1. `WM_APPROVED_BATCH` is set to an approved batch for that environment.
2. `probe_readonly.py` passed less than 20 minutes ago and backed up the whole flash.
3. The firmware is exactly the image recorded by `prepare_image.py`.
4. The private 1 MB backup still exists and matches its SHA-256; the prepared image uses only
   the batch's approved flash sectors.
5. The batch has not attempted an upload before. It is consumed immediately before upload,
   even if the uploader subsequently fails; a retry needs new review and approval.

The guard cannot know whether the user has agreed. **Get explicit approval first**, then follow
[docs/hardware/session_plan.md](docs/hardware/session_plan.md) exactly. It also explains the
firewall rule and how to restore the previous firmware.

## 7. Demonstration

Do this only after an approved upload, with the backend started using `start -Lan`.

1. **Monitoring:** open **Workbench Monitor**. Check that *Device status* is ONLINE and *Data
   age* is low. Change each sensor: breathe on the temperature/humidity sensor, cover the light
   sensor, put a hand near it, then move and tilt the board.
2. **Logging:** choose a longer time range to show history. Compare a value with the serial
   `#TEL` line and the InfluxDB record.
3. **Control:** run `command on` and `command off`. Show the LED and the ack.
4. **Priority:** run `command on`, then press **UP**. The dashboard shows *Commanded ON* and
   *Actual OFF*, because the last valid action wins.
5. **Safety:** run `command malformed`. Every invalid command is rejected, and the LED stays off
   until the final duplicate test, which turns it on and then off.
6. **Recovery:** run `stop --only mosquitto`, then press UP to show that the board still
   responds. Run `start -Lan --only mosquitto`. The board reconnects by itself.
7. **Other modules:** press **RIGHT** to run the self-test. Results appear in the serial log:
   `& $pio device monitor -b 115200`.

| Key | Action |
|---|---|
| UP | Turn the indicator on or off |
| DOWN | Mute or unmute the buzzer |
| LEFT | Change the LCD page |
| RIGHT | Run the module self-test |

## Design

The LCD and Grafana share one original visual identity (`docs/design/visual_identity.md`):

- dark cards and a few colour tokens;
- status colours always shown with a word;
- an original rounded font, *WB Round*, generated by `tools/design/gen_font.py`;
- a 3-second welcome animation of the "bench and signal" mark.

Previews (`docs/design/*_SIMULATED.png`, from `tools/design/render_previews.py`) are host renders,
not photos of the board.

## 8. Project layout

| Path | Content |
|---|---|
| `platformio.ini`, `boards/`, `include/` | Build, board, linker, FreeRTOS and HAL configuration |
| `src/app/` | FreeRTOS tasks and module self-test |
| `src/core/` | Portable logic: movement, commands, output control, JSON |
| `src/drivers/`, `src/bsp/` | Device drivers, pins, clocks and console |
| `src/net/` | RW007 driver, lwIP connection and MQTT connection manager |
| `lib/` | FreeRTOS V10.3.1 and lwIP 2.2.1 (unmodified sources) |
| `backend/wm/` | Ingestion, command client and service manager |
| `backend/grafana/` | Data source, dashboards, alert rules and their generator |
| `tests/` | C tests, mock device, Python tests and the end-to-end test |
| `tools/` | Test runner, upload guard and hardware-session tools |
| `evidence/` | Offline results. Hardware results stay private until reviewed |

Never published: `secrets/`, `include/wm_secrets.h`, `.tools/`, `.runtime/`, the assignment PDF,
raw logs, raw private photos and flash backups. Reviewed evidence is indexed in
[docs/publication_evidence.md](docs/publication_evidence.md).

## 9. Troubleshooting

| Problem | What to check |
|---|---|
| `port ... is used by another program` | Close that program or service. This project never stops other programs |
| `.ps1 cannot be loaded` | Use `powershell -ExecutionPolicy Bypass -File .\workbench.ps1 ...` as shown |
| Grafana does not start | Free some memory, then check `.runtime/logs/grafana.log`. The first start can take a minute |
| *Data age* keeps increasing | Run `status`. If services are healthy, check the board's `#MQTT` and `#NET` serial lines |
| Board cannot connect | Check that you used `start -Lan`, that `status` shows `beacon`, the firewall rule and 2.4 GHz Wi-Fi. The LCD shows `SEARCHING` until a signed announcement arrives; serial shows `#BROKER` lines |
| `#NET,not_provisioned` | Do step 5, then rebuild |
| `No live message from the device` | The board is offline. Commands are sent only after a live message |
| Constant `aht` fault | The fitted sensor may be a real AHT10. See note 1 in the inventory |
| `UPLOAD REFUSED` | The guard is working as intended. The message says which condition is missing |
