# Requirements matrix

Source: *BCA182 - Project 2* (8 physical PDF pages, Asst. Prof. Paul Rodolf P. Castor, September 2026). The
PDF is not published. "T" numbers refer to [verification_matrix.md](verification_matrix.md).

| Status | Meaning |
|---|---|
| **Offline OK** | Implemented, and its offline or synthetic test passed |
| **Built** | Implemented and compiled; the behaviour can only be tested on the board |
| **HW OK** | Passed on the real board (batch P2-HW1, firmware v1.0.0, and/or batch P2-HW2, firmware v1.1.0; the version is named where it matters); see Parts B and C of the verification matrix |
| **HW partial** | Some parts passed on the real board; the rest is pending or needs a retest |
| **HW pending** | Needs a board test or retest. **Not yet passed** |
| **User / Codex** | Needs action from the student or the Codex reviewer |

Board results are from 2026-12-01 (firmware v1.0.0, "B" numbers in
[verification_matrix.md](verification_matrix.md)) and from 2026-12-03 (firmware v1.1.0, batch
P2-HW2: "H2" numbers in Part C, and the rows marked v1.1.0 in Part B). The retests were first
blocked on 2026-12-03 because the laptop's network address changed; v1.1.0, which finds the broker
by a signed announcement, was approved and uploaded that day, and P2-HW2 is complete.

## Rubric (100 points)

This shows what is ready for each criterion. It does not predict the grade.

| Criterion | Pts | Ready now | Still needed |
|---|---|---|---|
| System concept and architecture | 10 | Application, thresholds and diagram (`architecture.md`), inventory with board results, this matrix; broker discovery (v1.1.0) | Photos for the report (private; hide the RW007 label and LAN address); the AHT model is unconfirmed (marking not visible) |
| Onboard peripheral integration | 20 | Drivers and integration for all sensors, keys, LEDs, buzzer, matrix, LCD, IR, Wi-Fi; flash/RTC/SD self-test. Board results: temperature/humidity, proximity, tilt, microphone, LEDs, buzzer, matrix, LCD, self-test (B3, B5-B10); on v1.1.0 light, movement and DOWN/Mute PASS after retests (B4, B6, B8) | microSD and IR remote not tested (no card, no remote) |
| STM32Cube/FreeRTOS firmware | 20 | Clean build, six application tasks, queues, mailboxes, mutexes, notifications, error handling. Uploaded and running on the board (B1, H2-1). Serial analysis on v1.1.0: 50.0 Hz, 0 µs late, stacks and queue wait measured (B11) | LCD redraw 42.0-43.7 ms, above its 40 ms target (H2-7 FAIL); v1.0.0 whole-log reanalysis records multiple boots and USB disconnects |
| MQTT and remote control | 15 | Schema, two commands, checks, acks, pin read-back, priority, reconnect. On the board: LED control by MQTT seen, 25/25 control checks and 20/20 latency trials on v1.0.0 and v1.1.0 (B14-B17); broker discovery (H2-3 to H2-6) | LED during a broker outage: the operator's statement on v1.1.0 is not specific (B18) |
| InfluxDB and Grafana | 15 | Schema, separate buckets, dashboards and four alerts; synthetic tests (T12-T18). Real data stored and matched (B12, B19, H2-4); real-data screenshots with acks, sensor changes and movement (B13, v1.1.0) | Alert-firing screenshot absent (B13); visible limits/events satisfy page 5's alternative minimum |
| Testing and reliability | 10 | Automated tests. On the board: 30.5-minute runs PASS on v1.0.0 and v1.1.0 (367/367 each), latency 57.35 / 89.88 / 249.27 ms (v1.0.0) and 56.81 / 80.44 / 255.12 ms (v1.1.0), broker recovery automated PASS on both (B17-B19) | Cause of the MQTT drops (after B19, and at 19:09 on 2026-12-03) not determined |
| Documentation and repository | 10 | Documents, setup, secret checks, attribution | GitHub publication and final submission packaging; local history complete |

## Requirements by section

### Resources and rules (pages 1-2, 8)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| R1 | Real RT-Spark board and its onboard sensors | Custom board settings; no external sensors | HW OK (B1: all sensors detected) |
| R2 | PlatformIO with `framework = stm32cube`; no Arduino | `platformio.ini`; checked automatically (T6) | Offline OK |
| R3 | FreeRTOS kernel, port and configuration; no other RTOS | `lib/FreeRTOS-Kernel`, `include/FreeRTOSConfig.h` | Offline OK (build) |
| R4 | Documented board settings, clock, memory, linker, pins and upload | `boards/`, `src/bsp/`, README, inventory | HW OK (used for the verified upload, B1) |
| R5 | Check revision, MCU, pins, power and buses | Inventory from the schematic and earlier work | HW partial: HW V1.1, MCU 0x413, 1024 KB (B2); AHT marking not visible |
| R6 | Broker, InfluxDB and Grafana (local is allowed) | `workbench.ps1` | Offline OK |
| R7 | GitHub repository with meaningful commits | Local repository and component commits created; see `git_history.md`. No remote or push | User / Codex |
| R8 | No secrets in the repository | Git-ignored local files, templates, scan (T7) | Offline OK. Repeat before publishing |
| R9 | Identify dependencies and reused code | `ATTRIBUTION.md` | Done; student to review |
| R10 | Show a successful upload and execution | Upload gate and session plan | HW OK (B1: v1.0.0, `Verified OK`; P2-HW2: v1.1.0, `Verified OK`, H2-1); screenshots exist, photos private (P4) |

### System design and inventory (pages 2-3)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| D1 | Original, justified application with meaningful conditions | `architecture.md`, "Problem and purpose" | Done; student to review |
| D2 | Use environmental, light/proximity and motion data | `task_sensor.c` | HW OK (real data stored, B12, B19) |
| D3 | Full inventory: bus or pins, use and evidence | `docs/hardware/inventory.md` | Documented; Project 2 column filled from v1.0.0 and v1.1.0 board results; microSD, IR remote and the AHT model still open |
| D4 | Read and demonstrate **every** fitted sensor | Three named sensors, plus the microphone level | HW OK: temperature/humidity, proximity, tilt, microphone PASS (v1.0.0); light and movement PASS on v1.1.0 (B4, B6). AHT model unconfirmed (D5) |
| D5 | Temperature and humidity change, with units and timestamps | CRC-checked driver. **AHT10/AHT2x difference documented** | HW partial: both changes PASS (B3); exact AHT model unconfirmed |
| D6 | Repeatable light and near-object changes | `verify_device.py sensors` runs each test twice | HW OK: proximity twice PASS (B5, v1.0.0); light twice PASS on v1.1.0, third attempt (B4; earlier attempts NOT VALID or doubtful, kept) |
| D7 | Accelerometer and gyroscope axes, and a controlled motion event | Six axes, movement detector, tilt | HW OK: tilt PASS (v1.0.0); movement FAIL on v1.0.0, PASS on v1.1.0 (third attempt; B6) |
| D8 | Buttons and indicators, including an MQTT command | `task_control.c` | HW OK: UP, LEFT, RIGHT, LEDs and MQTT command PASS (B8, B14, v1.0.0); DOWN → `MUTED` PASS on v1.1.0 (B8) |
| D9 | LCD, LED matrix, RGB/LEDs and IR receiver | LCD pages, status matrix, IR diagnostic | HW OK with limits: LCD pages, matrix, LEDs seen; IR own echo PASS (B8, B9, v1.0.0 and v1.1.0); Mute pill PASS on v1.1.0. No IR remote tested; LCD redraw above its target on v1.1.0 (H2-7) |
| D10 | Wi-Fi data transfer; inspect RTC, flash and microSD | MQTT over RW007; `module_diag.c` | HW OK: Wi-Fi/MQTT, RTC and flash PASS (B9, B19; v1.0.0 and v1.1.0); microSD `NO_CARD` (no card, not tested) |
| D11 | Explain and prove hardware or driver limits | Inventory, "Limitations and reasons for exclusion" | Documented; shown on the board for microSD (`NO_CARD`) and the AHT marking |

### Firmware (pages 3-4)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| F1 | Sensor task: initialise, set intervals, check errors, add counters/timestamps | `task_sensor.c`: `seq`, `uptime_ms`, valid flags | HW OK (B1, B19: sequence complete, 0 invalid readings); driver errors Offline OK |
| F2 | Communication task: Wi-Fi, broker, publish, subscribe, reconnect, without blocking sensing | `task_net.c`, `mqtt_link.c`; broker discovery in v1.1.0 | HW OK: Wi-Fi, MQTT and reconnect work (B18, B19, v1.0.0 and v1.1.0); broker discovery PASS (H2-3 to H2-6); sensor never late on v1.1.0 (B11) |
| F3 | Control task: validate, drive output, handle buttons, report actual state | `task_control.c`, `wm_control.c` | HW OK (B14-B16) |
| F4 | Queues, mutexes or notifications, with reasons | `architecture.md`, "Communication between tasks" | Built |
| F5 | Explain priorities, stacks and shared resources | `architecture.md`, "FreeRTOS design" | Documented; measured on v1.1.0: lowest free stack per task 149-661 words (B11) |
| F6 | Environment/proximity every 1-5 s, faster motion, telemetry every 5-10 s | 2 s, 20 ms and 5 s | HW partial: telemetry every 5 s (B19 on both versions); sensor loop 50.0 Hz on v1.1.0 (B11). The 2 s environment/proximity rate was not measured separately |
| F7 | Use `vTaskDelayUntil`; document and test timing | Sensor and display tasks; `#TIMING` log | HW OK for the sensor task on v1.1.0: period 19,795-20,205 µs, 0 µs late (B11). Display: redraw 42.0-43.7 ms, above its 40 ms target (H2-7 FAIL) |
| F8 | Check initialisation and read errors | Read-back checks, fault flags, re-initialisation | Driver Offline OK; board start-up checks passed and no I2C errors in B19 |
| F9 | Recover from Wi-Fi and MQTT loss | Backoff, time limits, Wi-Fi module restart | MQTT HW OK (B18 on v1.0.0 and v1.1.0; also recovered from the unplanned drops after B19 and at 19:09 on 2026-12-03, causes not determined); Wi-Fi outage not tested |
| F10 | Reject invalid or unauthorised commands | Broker access list and firmware checks | HW OK (B15: 25/25) |
| F11 | Serial diagnostics and a safe default output | `#BOOT`, `#TASK`, `#TIMING`, `#HEALTH`, `#NETSTAT`; indicator starts OFF | HW OK (B1, B10); log analysis PASS on v1.1.0 (B11, final boot); v1.0.0 log not analysed |
| F12 | Evidence that sensing and control stay responsive | Timing counters and recovery procedure | HW OK on v1.1.0: latency 20/20, UP logged during the broker outage, sensor 0 µs late, command queue wait at most 51 µs (B11, B17, B18) |

### MQTT, storage, dashboard and control (pages 4-5)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| M1 | Unique topics and device ID; no public unauthenticated broker | `bca182/wbmon/rtspark-wb01/...`; password and access list | Offline OK |
| M2 | Structured, distinct telemetry, status, command and ack messages | JSON with `type` and version | Offline OK |
| M3 | Validate messages; keep actual and requested state separate | `wm_control.c`; `commanded`, `requested`, `actual` | Offline OK |
| M4 | Store **real**, timestamped measurements in InfluxDB | Ingestion adds UTC time | HW OK (B12, H2-4; B19: 367 of 367 stored on v1.0.0 and on v1.1.0) |
| M5 | Consistent measurements, fields, units and tags | `architecture.md`, "Ingestion and InfluxDB" | Offline OK |
| M6 | Document ingestion start-up and failure handling | README and `architecture.md` | Offline OK |
| M7 | Required Grafana views, time range, and a threshold or alert | Dashboards, limit lines and four alerts | HW partial: real data shown (B12); real-data screenshots on v1.1.0 (B13); alert firing not recorded; visible thresholds/events satisfy page 5's alternative |
| M8 | Clear titles, units, legends and time axes | Generated dashboards, one unit per chart | Appearance checked with synthetic data (T18); real-data screenshots exist (B13, v1.1.0); panel-by-panel review completed in `publication_evidence.md` |
| M9 | Show a change in each sensor during logging | `verify_device.py sensors` | HW OK: changes logged for temperature, humidity, proximity, tilt and sound (v1.0.0), light and movement (v1.1.0, B4, B6); screenshots show sensor changes and movement (B13) |
| M10 | Report each signal's interval, timestamp and field | Report draft, section 5 | Done |
| M11 | Never present made-up samples as live data | Separate topics, bucket, tag and dashboard; `src` check | Offline OK |
| M12 | At least two MQTT commands from an authorised user | `command on`, `command off` | HW OK (B14, B17; B17 also on v1.1.0) |
| M13 | Valid command, visible change, true ack, and local input with a priority rule | Pin read-back; last valid action wins | HW OK (B14, B16: change seen by the operator) |

### Verification and deliverables (pages 5-6)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| V1 | Test matrix: condition, expected, observed, result | `verification_matrix.md` | Parts B and C filled, each result labelled with its firmware version; open: H2-7 FAIL, B13 alert, B18 LED statement |
| V2 | At least 10 command trials: minimum, median, maximum | `verify_device.py latency` | HW OK (B17: 20/20, 57.35 / 89.88 / 249.27 ms on v1.0.0; 20/20, 56.81 / 80.44 / 255.12 ms on v1.1.0) |
| V3 | Continuous 30-minute run, with expected and received messages and faults | `verify_device.py continuity` | HW OK (B19: 367/367, 0 missing, 0 resets on v1.0.0, with keys pressed and movement during the run; 367/367, 0 missing, 0 resets on v1.1.0 with the board untouched) |
| V4 | Temporary disconnection; recovery without another upload | `verify_device.py recovery` | HW OK (B18 automated checks on v1.0.0 and v1.1.0); the operator's LED observation during the outage is not specific |
| P1 | Working prototype | Firmware v1.1.0 running on the board since 2026-12-03 (v1.0.0 before) | HW OK with open points: H2-7 FAIL (LCD redraw), microSD and IR remote not tested |
| P2 | GitHub repository | Local repository reviewed; no GitHub remote created | Publication approval required |
| P3 | Laboratory report | `docs/report_draft.md` | Revised draft with both members, technical discussion and conclusion; submission date intentionally blank; student review and final evidence packaging required |
| P4 | Photos and screenshots | List in `session_plan.md` and `hardware/p2_hw2_plan.md` | HW partial: board, LCD and RGB matrix photos (private; hide the RW007 label and LAN address before publishing) and four real-data dashboard screenshots; no alert screenshot, no welcome-screen or LED-OFF photo |
| P5 | Completed verification matrix | `verification_matrix.md` | HW OK with open points (see V1) |
| P6 | Another person can rebuild and demonstrate it from the README | README and `workbench.ps1` | Setup tested on this laptop; **not yet tested by another person**; offline reproduction and its scope are documented in `final_integration_review.md` |
