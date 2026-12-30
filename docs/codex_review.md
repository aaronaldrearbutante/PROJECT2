# Independent technical review — 2026-11-30

**Verdict: READY for the proposed, explicitly approved P2-HW1 hardware session, subject to
its pre-upload checks. This is not a hardware pass or a submission-ready verdict.**
No physical board test was performed. No debugger, serial port, flash, erase or reset was
invoked. No firewall, Wi-Fi or router setting was changed. Project 1 was read only. No Git
repository was created and nothing was staged, committed, pushed or tagged.

## Scope and evidence

Read the actual seven-page assignment, RESUME, README, requirements/verification matrices,
hardware plan and inventory. Inspected application tasks, portable logic, drivers and BSP,
RW007/lwIP/MQTT integration, linker/board/HAL/FreeRTOS configuration, backend validation,
ingestion, storage, control, dashboard generator, test code, provisioning and hardware tools.
Compared the pin/resource assumptions against Project 1's read-only hardware inventory.

The original milestone evidence is preserved in `evidence/offline/pre_codex_review/`.
Current reproduced evidence is `evidence/offline/offline_checks.json` and
`evidence/offline/e2e_synthetic.json`. `codex_artifacts.json` records the final synthetic
ELF inspection and service cleanup. Firmware binaries remain ignored build artifacts.

## Findings and limited corrections

| ID / severity | Independent finding | Correction / disposition |
|---|---|---|
| C1 — High | A preflight record containing a backup hash was sufficient for upload even if the backup had disappeared or changed. Approval could also be reused for multiple uploads. | Guard now re-hashes the actual private 1 MB backup, confines its path to `images/`, checks prepared batch/sector scope, and atomically consumes the batch before its one upload attempt. Even a failed uploader needs renewed review. Standalone erase/program/uploadfs are refused. |
| C2 — Medium | A failed AHT trigger could leave a CRC-valid previous conversion readable, which was then marked fresh. Calibration-enable status was not enforced. | Driver requires a successful trigger for each fetch, consumes it once, and rejects uncalibrated/busy initialization and uncalibrated data. Six added C checks cover stale conversion, failed trigger, repeat fetch and calibration failures. |
| C3 — Medium | Real-device verification commands could run without an explicit approval flag; the control procedure tested malformed messages but not unauthorized publishers. | Live procedures now require `--i-have-approval`. Control adds anonymous/wrong-password denial, explicit MQTT 5 ACL rejection of a valid ON command from `wm-ingest`, and authorized ON/OFF positive controls. The same six checks pass against the mock. |
| C4 — Medium | Serial frequency was calculated from report count, assuming exact 10-second reporting. Delayed/missing diagnostics could give a misleading result. A complete stream from failed sensors could also pass continuity. | Serial uses device timestamp and loop-count deltas. Continuity additionally fails on invalid sensor data, device faults, observer disconnection and malformed device messages. Added regression coverage. |
| C5 — Medium | The backup-directory privacy rule could be overridden by the general `.public.json` evidence exception. | Explicit final exclusions cover the directory and everything beneath it. A regression test covers `images/backup.public.json`. Never rename a backup for publication. |
| C6 — Low | Offline tests created a temporary bare Git repository, contrary to this review's hard restrictions. | Replaced that fixture with pinned `pathspec` Git-ignore parsing and filesystem enumeration. No Git commands are needed. This checks the current root ignore policy, not future repository history or Git global excludes. |
| C7 — Medium | MCU model/flash size did not verify the installed application or uniquely identify the board. | Probe additionally reads the 96-bit UID and validates plausible initial stack/reset vectors. Session requires the operator to confirm existing Project 1 identity from private serial diagnostics before upload and to keep the same board attached. UID/vector checks alone do not prove Project 1 identity. |
| C8 — Low | Session instructions omitted drain-before-stop and precise measurement interpretation; assignment page count was wrong. | Added cleanup/drain steps, exact erase span, one-attempt policy, approval flags, unauthorized tests, count/latency definitions and AHT inspection before upload. Corrected assignment to seven pages. |

No speculative firmware redesign or optional feature was added. Changes are confined to
`src/drivers/sensors.c/.h`, `tests/host/test_sensors.c`, `tools/build/upload_guard.py`,
`tools/build/prepare_image.py`, `tools/hw/probe_readonly.py`, `tools/hw/verify_device.py`,
`backend/wm/control.py`, `tests/integration/run_e2e.py`, `tests/python/test_tools.py`,
`backend/requirements.txt`, `.gitignore`, this report, RESUME, README, attribution and the
requirements/verification/session/inventory documents. Review-only `pypdf` was installed into the
project virtual environment to read the supplied assignment; it is not a runtime dependency.

## Technical assessment

- **Board/build:** STM32F407ZG, 8 MHz HSE to 168 MHz, 1 MB flash, 128 KB SRAM and separate
  64 KB CCM match the documented target. `wm_check` compiles the full network path with
  synthetic credentials. The link contains MQTT, RW007, DHCP, FreeRTOS handlers and HAL.
  Heap is at `0x10000000`; DMA audio/matrix buffers are in `0x20000000` SRAM, not CCM task
  stacks. Linker reserves 4 KB for MSP. Clock fallback is present but remains unmeasured.
- **Concurrency:** six tasks at priorities 6/5/4/3/2/1, respectively sound/control/sensor/net/
  display/health. Stack sizes are 512/640/640/1024/640/640 words. HAL tick uses TIM6;
  FreeRTOS owns SysTick/SVC/PendSV. I2C2 and SPI2 use mutexes; software I2C belongs to sensing,
  LCD to display, outputs to control, and lwIP raw API to the network task. UART output is
  bounded and buffered. Network waits do not hold a sensor/control queue; RW007 waits and
  poll loops are bounded. This establishes isolation by inspection, not measured deadlines.
  Health/stat counters can race and slightly undercount drops, as already documented.
- **Sensors:** pin assignments agree with the prior inventory; scales are consistent with
  configured IMU ranges. CRC, bounds, bus failures and invalid/null telemetry are checked.
  An identical arbitrary frozen IMU frame is not detected (only all-zero/all-one frames).
  Historical evidence supports AHT2x on this board; an actual AHT10 is not supported by this
  seven-byte CRC driver. Inspect the physical part before committing the one upload.
  No speculative automatic AHT10 fallback was introduced.
- **Control/security:** active-low indicator is preloaded OFF before output mode; UP toggles
  it through the sole control task. Strict parsing rejects unknown/duplicate fields, bad IDs,
  versions/actions, oversized messages, expired deadlines, stale sessions and queued commands.
  The last 16 applied IDs suppress duplicates; this is a bounded cache, not permanent replay
  protection. Session tokens are freshness identifiers, not credentials. Authorization is the
  broker account/ACL. Acks read GPIO input state, which proves electrical pin state rather
  than emitted light. MQTT is plaintext and suitable only for this trusted-LAN prototype.
- **Network/recovery:** clean-session reconnects resubscribe, use bounded connection/subscription
  timeouts and backoff, publish status/last will, and change connection tokens. RW007 resets
  and Wi-Fi rejoin logic exist. The mock runs actual MQTT/control code over a Windows transport;
  it does not test STM32 interrupts, RW007 or lwIP TCP/IP on the board. Broker recovery is in
  P2-HW1; router/Wi-Fi-outage testing needs separate approval.
- **Storage/dashboard:** strict schema matches the firmware encoder; source/topic/bucket
  separation prevents synthetic data entering the real bucket. UTC arrival timestamps are
  assigned before database retry buffering; uptime, boot ID and sequence accompany them.
  This is arrival time, not sensor acquisition wall time. The bounded memory buffer is lost
  on process termination; stop only after draining. Dashboard covers required signals,
  axes/events, connectivity, data age/time, commanded versus actual state and four alerts.
  Independently inspected the preserved synthetic screenshot; it is readable and explicitly
  labeled. Live queries/alerts were reproduced; no new browser screenshot was captured.
- **Attribution/privacy:** third-party libraries, ports and prior projects are identified.
  Codex corrections and the new test dependency are now attributed. Credential values were
  not displayed or inspected manually; the authorized services/tests use local credentials
  internally. Provisioned images and Project 1 backup must remain private. A future public
  repository and its history still require a fresh secret review after provisioning.

Primary references cross-checked: [ST STM32F407ZG](https://www.st.com/en/microcontrollers-microprocessors/stm32f407zg.html)
for memory/CPU specifications and [Aosong AHT21 manual](https://www.aosong.com/userfiles/files/media/Data%20Sheet%20AHT21.pdf)
for calibration and CRC behavior. The supplied assignment and local implementation are the
primary sources for the rubric and implementation conclusions.

## Rubric coverage (100 points)

| Criterion | Points | Offline assessment | Required physical/submission evidence |
|---|---:|---|---|
| Concept and architecture | 10 | Coherent application, architecture, inventory and traceability | Board photos/revision and actual module inventory |
| Onboard integration | 20 | All required sensor paths and relevant feedback/diagnostics implemented | Controlled sensor changes, visible/audible outputs, tested storage/RTC/IR limitations |
| STM32Cube/FreeRTOS | 20 | Full build, link, task/IRQ/bus ownership reviewed | Successful approved upload, execution, timing/stack/concurrency evidence |
| MQTT and control | 15 | Actual protocol/control code and authorization pass synthetic tests | Physical ON/OFF, local priority, malformed/unauthorized tests and observed LED |
| InfluxDB/Grafana | 15 | Persistence, timestamps, queries/alerts and separation pass synthetic tests | Board-originated message/value/time matching and real dashboard screenshots |
| Testing/reliability | 10 | Automated procedures and analysis reviewed/corrected | At least 10 real latency trials, broker recovery and continuous 30-minute run |
| Documentation/repository | 10 | Rebuild/session instructions and attribution present | Final report/personal details/photos, meaningful Git history and GitHub repository (not authorized now) |

All categories are covered in implementation/planning. Points cannot be awarded from offline
tests alone. Storage diagnostics remain read-only by design; document media availability and
justify excluded writes rather than claiming a full storage test passed.

## Reproduced results

Final sequential offline run: **16/16 groups passed**, no skips; **2,764 core C checks,
30 sensor C checks and 165 Python tests**, all passing. Cppcheck: no findings. Upload guard:
two expected refusals and one allowed harmless echo; no board access. All three clean builds
have **zero warnings**:

| Environment | Flash bytes | SRAM bytes | CCM bytes | Scope |
|---|---:|---:|---:|---|
| `wm_check` | 106,292 | 57,824 | 49,152 | Full network code, synthetic credentials, upload forbidden |
| `wm` | 55,080 | 19,888 | 49,152 | Unprovisioned, no Wi-Fi connectivity |
| `wm_storage` | 55,960 | 20,144 | 49,152 | Unprovisioned optional diagnostic, never run |

These sizes include the linker MSP reservation in SRAM; CCM is the 48 KB FreeRTOS heap.
The full-network load ends at `0x08019F33`, within sectors 0-4. Final ELF/BIN hashes are in
the evidence JSON. A provisioned `wm` image must still be built, hashed and mapped privately.

Synthetic integration: **138/138 passed**, 134 seconds, including the six new security
procedure checks. Ten synthetic command trials: **11.85 / 15.68 / 17.11 ms** min/median/max.
These are laptop/mock measurements, not the assignment's physical latency result. During
the undisturbed 50-second interval, all 50 received messages were stored; all 71 compared
messages matched values and arrival timestamps differed by at most 3 ms. Broker and database
outage recovery passed. The real bucket remained empty of synthetic data.

Attempts were retained rather than hidden:

- `codex_sandbox_attempt.json`: host/Python checks passed, but PlatformIO cache locks were
  denied by the sandbox; builds and upload-guard execution could not complete there.
- `codex_concurrent_attempt.json`: all three clean firmware builds passed; the mock build
  failed because it was running in the overlapping smoke test. Subsequent runs are sequential.
- `codex_initial_e2e.json`: original 132-check integration reproduced successfully before
  adding six authorization checks.
- One intermediate Python run exposed the `.public.json` exclusion regression; corrected
  by explicitly excluding all descendants of the backup directory and rerun in the final suite.

Services were drained (`pending=0`) and stopped. Final cleanup is also recorded in artifact
evidence. No hardware permission has been granted by this review.

## Hardware handoff and remaining uncertainties

No unresolved offline implementation blocker is identified after these corrections. Physical
risks remain: actual AHT variant, matrix/LCD/codec behavior, stack margins and interrupt timing,
real RW007 transport/rejoin behavior, Wi-Fi/LAN reachability, sensor thresholds, and 30-minute
stability. Failed physical checks must remain failures until resolved; this review cannot
guarantee a single-upload demonstration succeeds.

**Next action:** the user reviews and explicitly approves or rejects P2-HW1 in
`hardware/session_plan.md`. After approval, first inspect the unpowered board/revision/AHT
marking. The batch covers protected local provisioning, the specified temporary firewall
rule and LAN broker, read-only identity/backup probing, one reviewed upload affecting internal
sectors 0-4 and resetting the MCU, onboard tests, broker interruption and cleanup. It does
not authorize router changes, storage writes, a second upload, restoring Project 1 or Git.
The final provisioned image hash/sector map and installed Project 1 identity must pass review
before uploading. Do not reuse the synthetic build's hash as approval for that image.
