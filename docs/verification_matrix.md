# Verification matrix

**Offline and synthetic results do not prove that anything works on the board.** Part A was run
on the development laptop on 2026-11-30. Part B was run on the real board on 2026-12-01 (batch
P2-HW1, firmware v1.0.0). Part C was run on the real board on 2026-12-03 (batch P2-HW2, firmware
v1.1.0); the v1.1.0 retests of Part B cases are added to the same Part B rows, each marked with its
firmware version, and never replace the v1.0.0 result. Enter only measured results, and keep a
record of every failed attempt.

## Final integration review (2026-12-03 to 2026-12-04)

The restored assignment has eight physical pages. [final_integration_review.md](final_integration_review.md)
contains the current review and offline results; earlier tables below remain historical.
The final `20261204T094326873157Z_final_review.json` records 11/11 offline checks, 210 Python
tests and 3,259 C assertions (2,764 core, 30 sensor, 187 beacon, 278 UI), with a clean `wm_check`
build and zero warnings. The earlier sandbox build failure is retained in its separate file.

Fresh public-source reproduction initially failed one Python test because it required a
private local consumed-upload record (209/210, firmware build passed). The fixture now checks
both records in a temporary directory. A fresh export of the fix passed 11/11 checks and
210/210 Python tests, without secrets or hardware records. Both timestamped
`*_public_source_reproduction.json` files are retained; this used cached dependencies on the
same machine, not a second-machine deployment.
`evidence/hardware/final_review.public.json` includes corrected serial analysis of both full captures
and the final v1.1.0 boot. The parser now includes `Tmr Svc` (221 free words). Whole-log failures
remain failures; the final v1.1.0 boot passes its serial criteria and still fails H2-7 at 43,657 us.

Public copies preserve all failed, partial and passed attempts. Page 5 permits a threshold/event
indicator or an alert; the dashboard has real-data thresholds/events. B13's alert screenshot
remains unperformed, but is not the assignment's only way to meet that minimum. The operator's
outage-LED observation remains ambiguous. No new hardware test was run for this review.

## December 5 recorded demonstration captures (reviewed December 6)

The three reviewed captures are in `docs/images/demo-20261205/`. They are later demonstration
evidence, not another continuity, latency or sensor-repeatability test. The sensor view shows
stored data after shutdown (last telemetry 22:10:50 UTC+8). The control view shows ON-to-OFF
states and an accepted OFF acknowledgment at 22:08:20; the connection log records offline
at 22:11:12. The selected five-minute view does not contain the earlier ON acknowledgment
or a controlled change in every sensor. Existing December 1/3 tests and failures below remain
the basis for those claims. No new board test was run during publication preparation.

The final 19-page report dated December 6 is `BCA182_Project2_Lab_Report_Final.pdf`.
Its Appendix A includes reviewed, redacted board photographs and these demo captures.

## Part A: offline and synthetic tests

### Earlier independent reproduction (2026-11-30; historical)

Review: `codex_review.md`. Results at that milestone were **16/16 offline checks**, **2,764 core C +
30 sensor C checks**, **165 Python tests**, and **138/138 synthetic integration checks**.
All three clean firmware builds have zero warnings. Full-network `wm_check` uses 106,292 B
flash, 57,824 B SRAM and 49,152 B CCM. `wm` without provisioning uses 55,080 B flash;
`wm_storage` without provisioning uses 55,960 B. Full hashes and final artifacts are in
`evidence/offline/archive/offline_checks_before_P2-HW2_20261130T2256.json` and
`evidence/offline/codex_artifacts.json`. The newer `offline_checks.json` is the 2026-12-03 18-check run.
Synthetic latency: **11.85 / 15.68 / 17.11 ms** min/median/max, 10 successful trials.
These results do not satisfy B17 or B19; the board's own results are in Part B.

Added coverage: backup existence/hash and single-upload enforcement, flash-sector/batch
scope, AHT failed-trigger freshness/calibration, real-test approval gate, elapsed-time
frequency analysis, dead-sensor/disconnected-observer continuity failures, and unauthorized
MQTT command rejection. Temporary services were drained and stopped. Preserved failed
review attempts and their causes are documented in `codex_review.md`.

### Original offline milestone (preserved historical results)

Evidence:

- **[O]** `evidence/offline/pre_codex_review/offline_checks.json` (14:20 UTC): 16 of 16 checks passed, none skipped
- **[E]** `evidence/offline/pre_codex_review/e2e_synthetic.json` (14:17 UTC): 132 of 132 checks passed in 120 s
- **[S]** `evidence/offline/pre_codex_review/dashboard_synthetic.png`

| # | Test | Expected | Observed | Result |
|---|---|---|---|---|
| T1 | C tests of the portable firmware code: valid/invalid data, unit conversion, limits, movement, command parsing (200,000 altered messages), duplicates, old commands, priority, ack state, reconnect timing, JSON limits | No failures | 2,764 checks, 0 failures; largest telemetry message 1,103 of 1,399 bytes [O] | PASS (offline) |
| T2 | Real sensor drivers on a simulated I2C bus: CRC error, busy, out of range, no reply, frozen data, wrong chip, failed read-back, IR overflow | Every fault is detected | 24 checks, 0 failures [O] | PASS (offline) |
| T3 | Clean PlatformIO builds of `wm`, `wm_check` and `wm_storage` with `-Wall -Wextra` | Successful | 3 of 3 built, 0 warnings (sizes below) [O] | PASS (build only) |
| T4 | Cppcheck on the project's firmware code (not all of the reused network code) | No findings | 0 findings [O] | PASS |
| T5 | Upload guard, using an upload command that only prints a message | Refuses unless every condition is met | Refused twice before the upload step; allowed only the harmless test [O] | PASS (no hardware) |
| T6 | PlatformIO settings | `stm32cube` only; every environment uses the guard | As expected [O] | PASS |
| T7 | Find every file Git would publish, and search them for real passwords, private keys and the Windows user path | None found; private files are ignored | None found [O]. The Wi-Fi details don't exist yet. **Run this again after provisioning and before publishing** | PASS |
| T8 | Message schema: messages from the C code, plus invalid ones | Valid accepted, invalid rejected | As expected (Python tests) [O] | PASS |
| T9 | Ingestion: timestamps, duplicates, gaps, reboots, data types, separate buckets, database failures | As designed | As expected (Python tests) [O] | PASS |
| T10 | Service settings, allowed addresses, password hashes, download hashes, and stopping only this project's processes | As designed | As expected (Python tests) [O] | PASS |
| T11 | Board probe and test-result analysis, including incomplete or interrupted sessions | Cannot pass with missing data | As expected. All Python tests for T6-T11: 159 passed [O] | PASS |
| T12 | Live security: ports, logins and the access list | Local access only; wrong users refused | All 3 ports on 127.0.0.1 only. 3 bad logins refused and 7 forbidden message paths blocked. One allowed path worked, showing that the test method works [E] | PASS (synthetic) |
| T13 | Commands to the mock device | ON/OFF acks show the actual state; invalid commands change nothing; last valid action wins | All passed: 12 invalid commands and 1 duplicate rejected; button override correct; a stuck output gave `output_fault` with the real state [E] | PASS (synthetic) |
| T14 | Link loss, a retained old command, an 8 s broker outage and a frozen connection | Reconnects and subscribes again; old command rejected; local control still works | All passed, with the same boot ID and a new session. The broker sent `offline` for the frozen connection [E] | PASS (synthetic) |
| T15 | Storage, including an InfluxDB outage | Stored data matches MQTT; waiting data is kept; correct UTC time | Undisturbed 50 s: no gaps, and the same messages in InfluxDB as on MQTT. Every value compared was equal, and timestamps were less than 1 s apart. Outage data was stored with nothing dropped. No synthetic data in the real bucket [E] | PASS (synthetic) |
| T16 | Grafana | Login required; data source, panel queries and alerts work | All passed. All 4 alert rules recovered after the database outage, and "No current telemetry" was active with no board [E] | PASS (synthetic) |
| T17 | 10 command trials with the **mock device on the same laptop** | 10 correct acks | 10 of 10: **13.51 / 16.62 / 20.22 ms** (min / median / max) [E]. **Not the board's result:** no Wi-Fi or STM32 was used | PASS (synthetic) |
| T18 | Look at the synthetic dashboard | Lines, gaps, states, tables and labels are readable | **The first version failed** (see below). The corrected page shows Commanded ON with Actual OFF after a button press [S] | PASS after fixes (synthetic) |
| T19 | Try the board-test tools on the mock device, at the real 5 s rate where telemetry rate matters | Work correctly, and never pass without enough evidence | Latency, control and recovery worked. A 90 s continuity run (18 of 18 received and stored) was correctly marked incomplete. Without an operator, the button and sensor checks did not pass. An interruption bug was found and fixed. The results are local and not published | PASS after fix (synthetic) |

### Build results (T3)

| Build | Flash | RAM | CCM RAM | Firmware ELF SHA-256 |
|---|---|---|---|---|
| `wm_check` (**all code, placeholder credentials**) | 106,236 B (10.13 %) | 57,824 B (44.12 %) | 49,152 B (75 %) | `ff0c2583â€¦2309` |
| `wm` (**no Wi-Fi details yet, so no network code**) | 55,016 B (5.25 %) | 19,888 B (15.17 %) | 49,152 B (75 %) | `b6461155â€¦4f87` |
| `wm_storage` (no Wi-Fi details yet) | 55,904 B (5.33 %) | 20,144 B (15.37 %) | 49,152 B (75 %) | `f792c0deâ€¦a437` |

The linker script reserves RAM for the main stack, which is included in the RAM figure. The CCM
RAM figure is the FreeRTOS heap. **None of these is the image that will be uploaded.** Once the
Wi-Fi details are added, `wm` will be about the size of `wm_check`. Its SHA-256 must be recorded
and reviewed then. The build date and time are stored in the firmware, so a full rebuild changes
the SHA-256.

### Problems found during testing and fixed

| Problem | Fix |
|---|---|
| **Dashboard had no chart lines, and its tiles showed "no data"**, although every query passed | Time steps of at least 10 s, and no field-name filter. Automatic checks added |
| With no data, two tiles were green, as if everything was healthy | Grey until there is data |
| The state timeline showed `-âˆž+` instead of ON/OFF | Fixed colour mode |
| Project 1's RW007 code could wait forever if the Wi-Fi module stopped answering | Time limits added. **The fix still needs to be tested on the board** |
| The Wi-Fi stall timer could restart the module too soon after a reconnect | Reset the timer while Wi-Fi is down |
| An interrupted sensor or control test lost its results | Sensor results are saved and marked incomplete. A missing button check does not stop the control test |
| The unsent counter missed some messages sent during a frozen connection (12 of 23 counted) | Documented. Sequence gaps are the reliable count |
| **The first two end-to-end runs had 3 failures, then 1** | Run 1: not enough undisturbed time, and an alert was checked during a planned outage. Run 2: the test used old message numbers. The checks were corrected and made stricter; no system fault was found |

Project 1's log output waited for the serial port, which would have delayed the 20 ms sensor
task. Project 2 was designed to avoid this. **Later v1.1.0 timing is measured in B11 and the final reanalysis.**

### What Part A cannot prove

- Sensor readings, and which temperature/humidity sensor is fitted
- LEDs, buzzer, matrix, LCD, keys, IR, flash, RTC, microSD and microphone
- The RW007, real Wi-Fi, lwIP's TCP/IP code and interrupts (the mock uses Windows networking)
- FreeRTOS timing, stack use, priorities and shared buses on the STM32
- Long-term stability, real command time, the firewall rule and LAN access

## Part B: board tests (batch P2-HW1, 2026-12-01)

Batch P2-HW1 ([session plan](hardware/session_plan.md)) was run on the real board on
2026-12-01. Times are UTC+8. The board ran firmware **v1.0.0** (`wm` image, ELF SHA-256
`d0b49d2aâ€¦`, BIN SHA-256 `49f95237â€¦`), uploaded once at 18:24:55 with `Verified OK`. Every
saved v1.0.0 result below comes from boot `a51afd38`, and applies to v1.0.0 only. **Since
2026-12-03 the board runs firmware v1.1.0** (Part C). Where a v1.1.0 retest or repeat was run, it is
added to the row after the v1.0.0 result and marked **v1.1.0**; the Result column names the
firmware version of each result.

Result files are in `evidence/hardware/` (file names below omit that folder). They are private
and Git-ignored until reviewed for private data. Original results are kept unchanged; a retest
is added as a new file and a new entry, and never replaces the first result.

Result words: **PASS**; **FAIL**; **PARTIAL** (some required parts passed, others are not
confirmed); **NOT VALID** (the run could not test the condition, whatever the tool reported);
**PENDING** (not done yet, or waiting for a retest).

| # | Test | Expected | Observed | Result |
|---|---|---|---|---|
| B1 | Upload, start-up and firmware identity | Upload verified; one `#BOOT,fw=wm-monitor`; same image as reviewed | Upload guard allowed batch P2-HW1 for the reviewed ELF (`upload_20261201T102507133679Z.json`, same SHA-256 as `prepared_P2-HW1.json`); `Verified OK` (`p2_hw1_upload.log`). One `#BOOT,fw=wm-monitor,ver=1.0.0,â€¦,boot_id=a51afd38`; `#SENS` with `icm=1, ap3216c=1, aht=1`; `#LCD,present=1,id=81b3`; Wi-Fi joined 4.3 s after start-up and `#MQTT,ready` about 0.1 s later (`p2_hw1_serial.log`). **Limitation:** the board restarted later, after B19 (see "Events after B19") | PASS |
| B2 | MCU, flash size and board revision | Device ID 0x413, 1024 KB, recorded UID and plausible vectors; photo; prior Project 1 identity confirmed separately | `probe_20261201T102234Z.json`: every check PASS (device ID 0x413, 1024 KB flash, UID read, plausible vectors, one ST-LINK, full 1 MB backup). The chip ID matched the Project 1 records (private `expected_identity.json`). Before the upload, the serial identity matched Project 1's PCM R2 (`project1_identity.log`). Private photos show **HW V1.1**. **Limitation:** the photos were taken with the board powered (session plan deviation) and must be checked for printed IDs before publishing | PASS |
| B3 | Temperature/humidity sensor: marking, then breathe on it | Part confirmed; at least +0.5 Â°C and +3 %RH; valid | `20261201T110058Z_sensors.json`: temperature 31.36 â†’ 34.01 Â°C (+2.65 Â°C); humidity 84.41 â†’ 100.0 %RH. `#SENS` shows `aht=1, aht_status=0x18`. **U8's marking is not visible** in the photo: recorded as AHT2x-compatible (works with the CRC driver), exact model unconfirmed. 100.0 %RH is the top of the range (breath), so the size of the rise says nothing about accuracy | PARTIAL (both changes PASS; part not confirmed) |
| B4 | AP3216C: cover it, twice | Light falls to half or less, both times | `20261201T110058Z_sensors.json`. Run 1: baseline 0.0 lux, minimum 0.0 lux. The tool marked it PASS, but with a 0 lux baseline the check could not fail: **NOT VALID**. Run 2: 6.57 â†’ 0.0 lux, PASS. During B19 the tool was corrected to need a baseline of at least 2 lux; a retest is saved separately (`sensors_retest`). **v1.1.0 (boot `f96d26d2`), three attempts, all kept:** attempt 1 (`20261203T101200Z_sensors_retest.json`, 18:06-18:07): both runs had a 0.0 lux baseline, **NOT VALID** (the tool reported FAIL under the 2 lux rule). Attempt 2 (`20261203T103026Z_sensors_retest.json`, 18:26-18:28): run 1 **NOT VALID** (0.0 lux baseline: the torch went off 9 s into the baseline); run 2 22,937.3 â†’ 0.7 lux, PASS by the rule, but the reading began to fall about 6 s before the timed cover. Attempt 3 (`20261203T111909Z_sensors_retest.json`, 19:14-19:17, after the tool fix in Part C): run 1 5.8 â†’ 0.0 lux, run 2 5.75 â†’ 0.0 lux (baseline from 2 messages), **both PASS**. The baselines were low (about 6 lux) | v1.0.0: run 1 NOT VALID, run 2 PASS (not retested on v1.0.0). **v1.1.0: PASS** (attempt 3, 2 of 2; attempts 1-2 NOT VALID or doubtful) |
| B5 | AP3216C: hand near it, twice | From below 516 to at least 516 counts, both times | `20261201T110058Z_sensors.json`: run 1 baseline max 1 â†’ 1023 counts; run 2 baseline max 4 â†’ 1023 counts | PASS |
| B6 | ICM-20608: move it, then tilt it | Still before; new event; axes change by at least 0.3 g; tilt at least 20Â° | `20261201T110058Z_sensors.json`. **Movement FAIL:** one new event (12) with 1.87 g and 482.6 Â°/s peaks, but the baseline was not still (`baseline_quiet=false`; stored data show event 11 at 18:52:40). **Orientation PASS:** largest axis change 1.06 g, tilt up to 92.75Â°. **v1.1.0, movement, three attempts, all kept:** attempt 1 (`20261203T101200Z_sensors_retest.json`, 18:10): 1 new event, 2.26 g, 438.3 Â°/s, but the baseline was not still: FAIL. Attempt 2 (`20261203T103026Z_sensors_retest.json`, 18:30): the tool reported FAIL (`baseline_quiet=false`; 2 new events, 2.93 g, 662.6 Â°/s), but the stored data show the board **was still** from 18:28:57 to 18:30:02. The tool's start check had passed before the message reporting the 18:28:45 movement arrived, so this was a **tool-timing failure, disproved by the stored data**; the file is kept unchanged. Attempt 3 (`20261203T111909Z_sensors_retest.json`, 19:18, fixed tool): still baseline, 1 new event, 2.80 g, 444.4 Â°/s: **PASS**. Orientation was not retested on v1.1.0 | v1.0.0: FAIL (movement), orientation PASS. **v1.1.0: movement PASS** (attempt 3; attempt 1 FAIL, attempt 2 tool-timing FAIL) |
| B7 | Microphone: clap (nothing is recorded) | Level rises by at least 6 dB | `20261201T110058Z_sensors.json`: âˆ’48.67 â†’ âˆ’22.9 dBFS (+25.8 dB). Uncalibrated, relative to full scale; not dB SPL | PASS |
| B8 | Four keys, two LEDs, buzzer, RGB matrix and LCD | Operator confirms each one | Operator answers in `20261201T110058Z_sensors.json`: **yes** to UP (yellow LED changes, LCD "LED ON/OFF (local)"), LEFT (LCD pages), movement (red LED, red matrix, LCD "MOVING"), two buzzer chirps at movement start, RIGHT (matrix red, green, blue, white). **No** to "DOWN changes Mute on the LCD", although the serial log shows four DOWN presses, each switching mute, and the LCD line is redrawn every 0.5 s. **Unresolved.** The file's overall `pass: false` (this answer and B6) is kept unchanged. **v1.1.0** (new LCD layout with a larger pill): the operator answered **yes** to "DOWN: the LCD's top-right pill changes between grey `SOUND` and amber `MUTED`" (`20261203T101200Z_sensors_retest.json`; the serial log shows DOWN at 18:11:52). A private photo shows the `MUTED` pill with the LED ON. The other B8 items were not asked again on v1.1.0 | v1.0.0: PARTIAL (DOWN/Mute unresolved, not explained). **v1.1.0: DOWN â†’ `MUTED` PASS** (B8 resolved on v1.1.0) |
| B9 | Self-test: flash, RTC, IR echo, codec and microSD | Record each `#DIAG` result, including any limitation | Run twice at 19:00 (`p2_hw1_serial.log`). Both times: flash PASS (JEDEC `ef4017`, 8 MB, read only), IR echo PASS (own frame echoed; no remote), codec PASS, RTC PASS (LSE, already running, advanced 2 s; calendar not set), microSD `NO_CARD`. **Limitation:** no card was available, so microSD was not tested beyond card detection. **v1.1.0:** RIGHT pressed three times, at 19:11:53, 19:12:02 and 19:13:44 (`p2_hw2_serial.log`; also listed in `p2_hw2_serial_final_boot.json`). Each time: flash PASS (`ef4017`, 8 MB, read only), IR echo PASS, codec PASS, RTC PASS (LSE, already running, advanced 2 s; calendar not set), microSD `NO_CARD`. Private photos show the RGB matrix lit in three colours | v1.0.0: PASS. **v1.1.0: PASS** (3 runs). microSD not tested on either (no card) |
| B10 | Output at start-up | Indicator OFF (LED seen and status message) | `#IND,source=boot,actual=0` (`p2_hw1_serial.log`); operator: yellow LED OFF after start-up, **yes** (`20261201T110058Z_sensors.json`) | PASS |
| B11 | All tasks running together, with a Wi-Fi connection | 6 tasks reported; at least 32 free stack words each; sensor task at about 50 Hz; no `#FATAL`. Record the largest delay and queue wait | **Not run yet.** `verify_device.py serial` has not been run on `p2_hw1_serial.log`. That log also holds later boots and USB serial disconnects (see "Events after B19"), so its "one boot id" and "capture without a serial disconnect" checks are expected to fail on the whole file. Boot `a51afd38` must be analysed separately and labelled that way. **v1.1.0:** `20261203T112045Z_serial.json` (whole `p2_hw2_serial.log`): every check PASS except "one boot id", so the file says `pass: false` (kept). The log holds 4 boots, all explained: `ec825af6` (v1.0.0, before the upload), `45559baa` (after the upload), and `6feefc6d` and `f96d26d2` (RESET pressed twice, 18:04:30 and 18:04:37). Final boot alone (`p2_hw2_serial_final_boot.json`, labelled as a segment of the log): **every check PASS**. Lowest free stack: net 661, display 427, sound 412, sensor 403, control 392, health 380 and IDLE 149 words. Sensor task 50.0 Hz, period 19,795-20,205 Âµs, `late_max_us` 0, work at most 1,802 Âµs; control work at most 226 Âµs; longest command queue wait 51 Âµs; no `#FATAL`; **0 serial disconnects in the whole capture** (board on a USB dock). LCD work at most 43,657 Âµs (see H2-7) | v1.0.0: PENDING (not analysed). **v1.1.0: PASS** (final boot; the whole log fails only "one boot id") |
| B12 | Real telemetry in the serial log, InfluxDB and Grafana | Same values and sequence number; correct time | `20261201T102623Z_first_telemetry_match.json`: the first 14 messages of boot `a51afd38` were in both the serial log and InfluxDB; 6 fields compared, 0 mismatches, none in only one place. InfluxDB time minus serial log time: âˆ’0.20 to +1.33 s. A live Grafana query returned message 14, matching the serial log. **Limitation:** only 14 messages were compared field by field | PASS |
| B13 | Dashboard with real data | Every panel is correct, and a limit or movement alert appears | Only the first real-data screenshot exists (`dashboard_real_first_telemetry.png`). The operator said the LCD readings agree with the dashboard (`20261201T110058Z_sensors.json`). No panel-by-panel check or alert screenshot yet. **v1.1.0:** real-data screenshots `p2_hw2_dashboard_real_15m.png`, `p2_hw2_dashboard_real_2h.png` and `p2_hw2_dashboard_real_final_retest.png` (private until checked). They are recorded as showing acks, sensor changes, movement, and commanded versus actual state. A firing alert and a panel-by-panel check are **not recorded** | v1.0.0: PENDING. **v1.1.0: PARTIAL** (real-data screenshots; alert not recorded) |
| B14 | MQTT ON and OFF | **LED is seen to change**, and each ack matches | `20261201T110118Z_control.json`: valid ON, OFF, ON accepted with `actual` ON, OFF, ON. Operator: "Yes, the remote LED control sequence worked" (`20261201T111052Z_operator_statements.json`). **Limitation:** the answer was given in chat after the test, and the question described the expected sequence | PASS |
| B15 | Invalid, duplicate and unauthorized commands | 12 invalid commands leave OFF; duplicate does not reapply ON; anonymous/wrong-password login and read-only user's valid ON publish are rejected; authorized positive controls pass | `20261201T110118Z_control.json`: all 25 rows PASS. The 12 invalid commands were rejected with the expected reason and `actual` OFF; the duplicate was rejected as `duplicate` with the state unchanged; anonymous and wrong-password logins and the read-only user's valid ON were refused; authorized ON and OFF worked afterwards. **v1.1.0:** first run, unattended (`20261203T101620Z_control.json`, 18:16): 24 of 25; the button-override row needs the operator and was "not observed", so the file says `pass: false` (kept). Repeat with the operator (`20261203T103050Z_control.json`, 18:30): **25 of 25**, with the same 12 rejection reasons and `actual` OFF, the duplicate rejected, the three login/permission probes refused and authorized ON/OFF afterwards | v1.0.0: PASS. **v1.1.0: PASS** (25/25 with the operator; the 24/25 unattended run is kept) |
| B16 | Remote ON, then press UP, then remote ON | LED is ON, OFF, then ON; the states are reported correctly | `20261201T110118Z_control.json`: after remote ON, UP gave commanded ON, requested OFF, actual OFF, source local; the later remote ON was accepted with `actual` ON. Operator confirmed the sequence (`20261201T111052Z_operator_statements.json`, same limitation as B14). **v1.1.0:** in `20261203T103050Z_control.json`, UP (18:30:44) after a remote ON gave commanded ON, requested OFF, actual OFF, source local; the later remote ON was accepted with `actual` ON | PASS (v1.0.0 and v1.1.0) |
| B17 | At least 10 command trials (20 planned) | All succeed. Record min / median / max | `20261201T110133Z_latency.json`: 20 of 20 succeeded, **57.35 / 89.88 / 249.27 ms** (min / median / max); the maximum was trial 1. Measured from the client's publish call to the matching ack of the actual state; it does not include seeing the LED. **v1.1.0:** `20261203T101634Z_latency.json`: 20 of 20 succeeded, **56.81 / 80.44 / 255.12 ms**; the maximum was trial 18 (trial 1: 242.62 ms). Same definition | PASS (v1.0.0 and v1.1.0) |
| B18 | Stop the broker for 30 s and press UP | UP still works; reconnects within 120 s; same boot ID; commands work again | `20261201T110227Z_recovery.json`: every automated check PASS. First telemetry 3.9 s after the broker restarted; same boot ID; new session (`a51afd38-4`); sequence continued with uptime; 6 messages counted as unsent; a command worked afterwards. The serial log shows two UP presses during the outage (pin ON, then OFF). **The LED change during the outage was not confirmed:** the operator saw UP toggle the LED but was not sure when (answer D, `20261201T111052Z_operator_statements.json`). A short repeat is needed; both results will be kept. **v1.1.0:** `20261203T101253Z_recovery.json`: every automated check PASS. First telemetry 4.4 s after the broker restarted; same boot ID (`f96d26d2`), new session (`-1` â†’ `-4`); sequence 88 â†’ 99, matching uptime; unsent counter 2 â†’ 9; a command worked afterwards. UP was pressed three times during the outage (serial: pin ON at 18:12:21, then OFF and ON at 18:12:31). The operator said they checked the LED "with my own eyes", but **did not say what it did** | v1.0.0: PARTIAL (LED observation unconfirmed). **v1.1.0: automated PASS**; LED observation not specific |
| B19 | Run for at least 30 minutes (30.5 planned) | About 366 messages; no reset, at most 1 % missing, stored = received, all sensors valid, no device faults/malformed messages or observer disconnect. Record every gap and fault | `20261201T113342Z_continuity.json` (19:03-19:33, 1,830.7 s): 367 expected by sequence (366 by clock), 367 received, 367 stored; 0 missing, 0 duplicates, 0 malformed, 0 invalid sensor messages; 0 resets, 0 observer disconnects, no faults; every health counter unchanged. Longest time between arrivals **11.02 s** (seq 617 â†’ 618); the serial log shows 618 sent on time, and the cause of the delay was not determined. **Deviation:** the board was not left alone: UP was pressed 6 times (4 at 19:09-19:10, 2 at 19:13) and movement was detected at 19:06 and 19:19 (events 17 and 18). The pass rules do not cover these and were not changed. **v1.1.0:** `20261203T110157Z_continuity.json` (about 18:31-19:02, 1,830.2 s): 367 expected by sequence (366 by clock), 367 received, 367 stored; 0 missing, 0 duplicates, 0 malformed, 0 invalid sensor messages; 0 resets, 0 observer disconnects, no faults; every health counter unchanged (free heap 26,296 B, `stack_min_words` 149, `sensor_late_max_us` 0, 0 I2C errors, 0 Wi-Fi disconnects). Longest time between arrivals **7.05 s**. The board was left alone: the serial log shows no key press, movement or command during the run | v1.0.0: PASS (with the deviation noted). **v1.1.0: PASS** (board untouched) |

### Events after B19 (not part of any test)

Recorded from the serial log, the broker log copy and Windows logs; details and confidence labels
are in `evidence/hardware/p2_hw1_reset_mqtt_investigation.md`. B19 ended before these events, so
its result is unchanged.

| Event | Observed | Cause |
|---|---|---|
| Restarts at about 19:48, 20:13 and 21:49 | Each came with a USB serial disconnect logged by Windows. New boots `1639a7a5`, `0970843c` and `4404cdcd` report `reset=reset-pin`, with no `#FATAL`; the broker log shows at least two more boots at 20:13 that serial missed. At 20:13 and 21:49 a USB hub between the laptop and the board dropped off the bus; at 19:48 only the ST-LINK dropped | Not determined. No watchdog, software, power-on or brown-out reset flag was set. The user has not said whether the cable or RESET was touched |
| MQTT drops, about 21:40-21:46 (boot `0970843c`) | 4 drops and 10 failed connection attempts while the RW007 stayed joined (`wifi_disc=0`); 31 messages counted as unsent and 28 failed publishes (different stages; not to be added). The board recovered by itself, without a restart, and was ready again at 21:45:46 | Not determined. Packets between the board and the broker were lost in both directions |

## Part C: Firmware 1.1.0 (P2-HW2, 2026-12-03)

Batch P2-HW2 ([plan](hardware/p2_hw2_plan.md)) was run on the real board on 2026-12-03. Times are
UTC+8; evidence file names use UTC. **These results apply to firmware v1.1.0 only.**

- **Why v1.1.0:** on 2026-12-02 the laptop restarted and DHCP gave it a new address. Firmware v1.0.0
  had the broker address built in, another device now held the old address, and there was no
  router access, so every remaining board test was blocked. v1.1.0 finds the broker from a signed
  UDP announcement sent by the laptop, and also has the new LCD layout.
- **Approvals:** the user approved A1 (the firewall rule's local address set to Any), A2 (one upload)
  and A3 (repeat control, latency and the 30-minute run).
- **Preflight:** PASS. The 1 MB backup begins with exactly the P2-HW1 BIN (`49f95237â€¦`), and the
  device ID (0x413), flash size (1024 KB) and chip UID are the same as on 2026-12-01
  (`p2_hw2_backup_check.json`). Before the upload the serial log shows v1.0.0 (boot `ec825af6`).
- **Upload:** one upload at 17:58, `Verified OK` (`p2_hw2_upload.log`). ELF SHA-256 `eec4b82eâ€¦`,
  BIN SHA-256 `1694c77bâ€¦`, 125,300 B, sectors 0-4 only (`prepared_P2-HW2.json`).
- **Deviation:** the board was on the user's USB dock, not a laptop port (the laptop's own ports
  are unreliable). The serial capture recorded **0 disconnects** for the whole session.

| # | Check | Pass rule (from the plan) | Observed | Result |
|---|---|---|---|---|
| H2-1 | Boot | `#BOOT,fw=wm-monitor,ver=1.1.0`, or the `#ID` line repeated every 10 s with `ver=1.1.0`. One boot ID, no `#FATAL` | `#BOOT,fw=wm-monitor,ver=1.1.0,â€¦,reset=software,boot_id=45559baa` at 17:58:15, then `#ID` with `ver=1.1.0` every 10 s; no `#FATAL` in the whole capture (`p2_hw2_serial.log`). The later boots came from two RESET presses (Part C events) | PASS |
| H2-2 | Welcome timing | `#UI,welcome_ms` between 2,950 and 3,200, `frames` at least 60 | `#UI,welcome_ms=3014,frames=75` (largest frame 28,482 Âµs). The same 3,014 ms and 75 frames after each RESET press | PASS |
| H2-3 | Discovery | `#BROKER,mode=discover`, then `#BROKER,source=beacon,ip=<laptop address>`, then `#MQTT,ready` within 30 s of the Wi-Fi join | `#BROKER,mode=discover` at start-up; Wi-Fi joined 6.2 s after start-up; `#BROKER,source=beacon` with the laptop's new DHCP address (`accepted=1, stale=0, rejected=0`); `#MQTT,ready` **3.8 s after the Wi-Fi join**. After the second RESET press (boot `f96d26d2`): ready 5.8 s after the join | PASS |
| H2-4 | Telemetry | The first 10 messages match between serial and InfluxDB (the P2-HW1 method) | `p2_hw2_first_telemetry_match.json`: messages 2-11 of boot `45559baa` were in InfluxDB, with `t`, `rh`, `lux`, `prox` and `snd` equal to the serial log (5 values; P2-HW1 compared 6 fields). Message 1 was produced before MQTT was ready and was counted as unsent | PASS |
| H2-5 | Wrong key | One announcement with a wrong MAC: `#BROKER,rejected` count rises and the connection stays | One broadcast at 17:58:53 (`p2_hw2_probe_sent.json`), naming an unused port (1884), so accepting it would have ended the MQTT connection. The board logged `#BROKER,rejected,reason=3,rejected=1` 0.2 s later; session `45559baa-1` stayed connected | PASS |
| H2-6 | Replay | An old, recorded valid announcement: `stale` rises and the address does not change | A correctly signed announcement one hour older, also naming port 1884, at 17:59:05. No `#BROKER` line followed (an address change or a rejection would have been logged), and the MQTT session stayed connected, so the address did not change. **Limitation:** v1.1.0 prints the `stale` counter only when the address changes, so its rise was not seen directly; the firmware counts a signed, older announcement as `stale` and ignores it | PASS (address unchanged; `stale` count not printed) |
| H2-7 | Display load | `lcd_work_max_us` in `#TIMING` stays below 40,000, and the sensor's `late_max_us` stays 0 during and after the welcome | `lcd_work_max_us` **42,022 Âµs** on boot `45559baa` (first report, 10 s after start-up, so it covers the welcome), 42,043 Âµs on boot `f96d26d2`, rising to **43,657 Âµs** (first reported at 19:11:47, after the operator changed LCD pages and pills). Sensor `late_max_us` was 0 in every `#TIMING` line (531). For comparison, v1.0.0 (boot `ec825af6`, same capture, before the upload) reported 12,494 Âµs | **FAIL** against the 40 ms target (no sensor lateness). Recorded; no further upload |

The A3 repeats and the user's retests are in the Part B rows, marked **v1.1.0**: light (B4),
movement (B6), DOWN/Mute (B8), self-test (B9), serial analysis (B11), screenshots (B13), control
(B15, B16), latency (B17), recovery (B18) and the 30-minute run (B19).

**Retest tool fix (no firmware change).** After the second sensor retest (B4, B6), `verify_device.py`
was changed: each step now starts only after steady light or a still board, and only telemetry that
arrives at least 5.5 s after Enter counts. The third retest used the fixed tool. The earlier result
files are kept unchanged.

### Events on 2026-12-03 (not part of any test)

| Event | Observed | Cause |
|---|---|---|
| Two restarts at 18:04:30 and 18:04:37 | New boots `6feefc6d` and `f96d26d2`, `reset=reset-pin`; both welcomes took 3,014 ms. All later v1.1.0 results come from `f96d26d2` | RESET pressed twice by the operator |
| One MQTT drop at 19:09:34, after the 30.5-minute run (which ended at about 19:02) | The broker log reports a keepalive timeout. Serial: `#MQTT,disconnected` at 19:09:35 and `#MQTT,ready` at 19:09:43 (about 8 s). Wi-Fi stayed joined (`wifi_disc=0`); the unsent counter rose from 9 to 11 (2 messages) | Not determined. The same pattern as the drops on 2026-12-01 |
| USB connection | The board was on a USB dock. Over 5 minutes before the upload: no serial disconnect, one boot ID and no Windows USB events. The capture ended with `disconnects=0` | n/a (deviation from the plan, recorded above) |

**Correction to "Events after B19":** the user's genuine power-on on 2026-12-03 (boot `ec825af6`,
v1.0.0, before the upload) also reported `reset=reset-pin`. So `reset-pin` **does not show** that
the 2026-12-01 restarts happened without a power loss. The table above is kept as written; read
its "Cause" column with this correction.

### Remaining board work and status on 2026-12-03

**P2-HW2 is complete.** Before it, every remaining retest was blocked because the laptop's DHCP
address had changed and v1.0.0 had the broker address built in; v1.1.0's broker discovery removed
that block. Cleanup is done: the serial capture was stopped, ingestion `pending` was 0, all services
were stopped, the broker and beacon logs were copied, and the firewall rule was removed. The board
stays on with v1.1.0. **Still open:**

- **H2-7 FAIL** against its own 40 ms target: the LCD's longest redraw was 42.0-43.7 ms. No sensor
  lateness was seen, but the target is not met. No further upload was made.
- **microSD** (no card) and the **IR remote** (no remote) were not tested.
- **U8's model is unconfirmed:** the marking is not visible, so B3 stays PARTIAL.
- **The MQTT drop at 19:09** (and the drops on 2026-12-01): the cause is not determined.
- **B18:** the operator's observation of the LED during the outage was given only as "verified
  with my own eyes", which is not specific.
- **B13:** no alert is recorded in the real-data screenshots.
- **Photos** are private. Before publishing, hide the RW007 label and the LAN address. The photo
  set has no picture of the welcome screen or of the LED OFF.
- The v1.0.0 results for B4, B6, B8, B11 and B13 stay as recorded; they were not repeated on v1.0.0.

### Planned exclusions and limits

| Item | Reason |
|---|---|
| CAN, RS485, USB device port, headphone output | No second device, and no purpose in this application |
| Full microSD test | Needs a card. Without one, record the detection result |
| IR remote | Needs a remote. The board tests its own signal instead. IR never controls the output |
| Writing to external flash | Could erase existing data. Needs separate approval (`wm_storage`) |
| RTC timestamps | No trusted time source. Only checks that the clock runs |
| Wi-Fi router outage | Router changes are outside this batch. B18 tests a broker outage, so **recovery from a Wi-Fi outage will not be tested** unless separately approved |
