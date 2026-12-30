# IoT-Based Workbench Condition and Equipment Movement Monitor

**BCA182 Embedded Systems Programming, Project 2: Laboratory Report (DRAFT)**

The separately finalized, illustrated submission is
[BCA182_Project2_Lab_Report_Final.pdf](BCA182_Project2_Lab_Report_Final.pdf), dated December 6, 2026.
This Markdown file retains the earlier editable draft and its historical review notes.

| | |
|---|---|
| Members | Maluya, John Paul; Estrada, Charles |
| Subject/section | BCA 182 / B187.1 |
| Submission date | December 6, 2026 |
| GitHub repository | https://github.com/pauul14/BCA182-Project2-IoT-Monitor |

> Technical text and both members' details are complete. Final member review, genuine
> visual evidence packaging and the approved GitHub URL remain before submission.
> The submission date is December 6, 2026. All measurements below retain their firmware
> version and observed limitations.

## 1. Introduction and problem

Shared electronics benches are often unattended. High temperature or humidity can affect parts
and equipment, very dry air increases the risk of static discharge, and poor light makes work
unsafe. Equipment may also be knocked, tilted or moved without anyone noticing.

This project uses one RT-Spark board to:

1. **log** bench conditions and movement in a time-series database;
2. **monitor** current and past conditions on a dashboard; and
3. **control** an indicator remotely, for example to mark a bench as reserved, while people at
   the bench can still change it with a button.

Temperature, humidity, light, proximity and motion each have a clear purpose (section 5). The
microphone provides only a sound level. Nothing is recorded, and no machine learning is used.

## 2. System architecture

The architecture below is the project's data and control flow. Full design details are in `architecture.md`.

```mermaid
flowchart LR
  S[Onboard sensors] --> F[STM32Cube and FreeRTOS tasks]
  K[Local keys] --> F
  F --> L[LEDs buzzer matrix LCD]
  F <-->|RW007 Wi-Fi and MQTT| M[Mosquitto]
  M --> I[Validated ingestion with UTC timestamps]
  I --> D[(InfluxDB)]
  D --> G[Grafana history and current state]
  C[Authorized ON/OFF client] --> M
  M -->|Actual-state acknowledgments| C
```

1. The STM32 reads the sensors using FreeRTOS tasks.
2. The RW007 Wi-Fi module sends JSON messages to the Mosquitto broker.
3. The ingestion service checks each message, adds a UTC timestamp and writes it to InfluxDB.
4. Grafana reads InfluxDB and shows the dashboard and alerts.
5. A separate command client sends ON or OFF through Mosquitto. The board replies with the
   actual state of the output.

The services run on one Windows laptop. Cloud services are not needed. Mosquitto only passes
messages, and Grafana only displays data.

## 3. Board and component inventory

The component and pin inventory below is based on `hardware/inventory.md`, which also
traces each component to the saved board results. Sanitized board photographs remain part
of the final evidence packaging; private originals must not be published.

| Component | Bus/pins and project use |
|---|---|
| AHT2x-compatible environmental sensor | Software I2C PE0/PE1, address 0x38; temperature/humidity with CRC |
| AP3216C | I2C2 PF1/PF0, 0x1E; light and raw proximity |
| ICM-20608-G | I2C2, 0x68; acceleration, rotation, movement and tilt |
| Microphone and ES8388 | I2C2 0x10; I2S3 PC7/PB3/PA15/PB5/PB4, DMA1 streams 2/7; uncalibrated level only |
| Four keys | UP PC5, DOWN PC1, LEFT PC0, RIGHT PC4; indicator, mute, page and self-test |
| Yellow/red LEDs | PF11/PF12 active low; remote/local indicator and motion/fault feedback |
| Buzzer | PB0; local motion chirps |
| 19-LED RGB matrix | PA7 TIM3 DMA, PF2 enable; local status and color self-test |
| ST7789V3 LCD | FSMC NE3 PG10/A18 PD13, reset PD3, backlight PF9; 240×240 status pages |
| RW007 Wi-Fi | SPI2 PB13/PC2/PC3, PF10 CS, PG11 interrupt, PG15 reset; MQTT networking |
| ST-LINK and serial | SWD and USART1 PA9/PA10; upload and diagnostics |
| IR receiver/transmitter | PF8/PB1; own-echo diagnostic, no external remote available |
| W25Q64 flash | SPI2, PB12 CS; read-only ID diagnostic, no write test in this image |
| RTC/LSE and CR1220 holder | Backup domain; counts elapsed time, calendar not used as trusted UTC |
| microSD socket | SDIO PC8–PC12/PD2, PF3 detect; no card available, `NO_CARD` preserved |
| RESET key | NRST; hardware reset, no firmware input function |
| CAN, RS485 | PB8/PB9 and PG14/PG9/PG8; excluded because no peer device/application use |
| USB device, headphone output and expansion headers | PA11/PA12 and codec outputs; excluded because no application use |

**AHT10 or AHT2x:** the assignment names an AHT10, but earlier work on this board used the
AHT2x protocol, which includes a CRC byte. Fitted part: **AHT2x-compatible, model unconfirmed.**
No marking is visible on U8 in the photo. On the board, the sensor started with status `0x18` and
gave valid CRC-checked readings, so it works with the AHT2x driver. The private photograph
does not resolve its exact model; the report makes no stronger identification.

## 4. FreeRTOS design

| Task | Priority | Period or trigger | Responsibility |
|---|---|---|---|
| sound | 6 | Every 16 ms (DMA) | Sound level only |
| control | 5 | Queue event, or 20 ms | Only task that changes the outputs; keys and commands |
| sensor | 4 | 20 ms | All measurements and movement detection |
| net | 3 | Wi-Fi interrupt, or 20 ms | Only task that uses Wi-Fi and MQTT |
| display | 2 | 500 ms | LCD |
| health | 1 | 10 s | Diagnostics and self-test |

Tasks with short deadlines have higher priority. The network task may wait for several seconds,
so it has a lower priority than sensing and control. The sensor task uses `vTaskDelayUntil`, so
its processing time does not add up as timing drift.

**Synchronization:** one queue keeps button presses and commands in order. One-item mailboxes
pass the latest samples without blocking. Task notifications connect interrupts to tasks, and
mutexes protect the shared I2C2 and SPI2 buses. Each message and mailbox value is copied as a
whole, so a reader never gets a partly updated value. Log messages are sent by a UART
interrupt. If they were sent by waiting, a 100-character message would take about 9 ms, which is
almost half of the 20 ms sensor period.

The final review analysed both full serial logs. The v1.0.0 whole capture fails the single-boot
and no-disconnect checks; the per-task figures below come
from **firmware v1.1.0** (2026-12-03, final boot `f96d26d2`, B11). The tasks, priorities and periods
are the same in both versions; v1.1.0 changed the network and display code.

| Measured on the board | Result |
|---|---|
| Sensor period (minimum, maximum) and largest delay | **v1.1.0:** 19,795-20,205 µs (50.0 Hz); largest delay (`late_max_us`) 0 µs; sensor work at most 1,802 µs. `sensor_late_max_us` also stayed 0 throughout both 30.5-minute runs (v1.0.0 and v1.1.0) |
| Lowest free stack of each task, and lowest free heap | **v1.1.0:** net 661, display 427, sound 412, sensor 403, control 392, health 380, timer service 221, IDLE 149 words (all above the 32-word limit). Free heap 26,296 B on v1.1.0, also the minimum and unchanged during its 30.5-minute run |
| Longest time a command waited in the queue | **v1.1.0:** 51 µs; control work at most 226 µs |
| Longest LCD redraw | **v1.1.0:** 42.0-43.7 ms, above the 40 ms target set for the new layout (H2-7, FAIL). v1.0.0's simpler layout: 12.5 ms. The display task has a lower priority than sensing and control, and the sensor's `late_max_us` stayed 0 |

## 5. Measurements and timestamps

| Signal | Sensor | Sampled | InfluxDB field (unit) |
|---|---|---|---|
| Temperature | AHT | 2 s | `temperature_c` (°C) |
| Humidity | AHT | 2 s | `humidity_pct` (%RH) |
| Light | AP3216C | 2 s | `light_lux` (lx) |
| Proximity | AP3216C | 2 s | `proximity_raw` (counts, 0-1023) |
| Acceleration | ICM-20608 | 20 ms; latest sent | `accel_x_g`, `accel_y_g`, `accel_z_g` (g) |
| Rotation | ICM-20608 | 20 ms; latest sent | `gyro_x_dps`, `gyro_y_dps`, `gyro_z_dps` (°/s) |
| Movement | from ICM-20608 | 20 ms; highest value in 5 s | `motion_peak_g` (g), `motion_peak_dps` (°/s) |
| Movement event | from ICM-20608 | 20 ms; kept for 5 s | `motion_event` (0/1), `motion_events` (count) |
| Orientation | from ICM-20608 | 20 ms; latest sent | `tilt_deg` (°) |
| Sound level | ES8388 | about 1 s | `sound_dbfs` (dBFS, uncalibrated) |

All signals are sent together every 5 s and stored in `workbench_telemetry`. **Timestamps** use
the laptop's UTC time when the message arrives, because the board has no trusted clock. The
board also sends its uptime, boot ID and a sequence number, which reveal missing messages and
resets. A temperature, humidity, light or proximity value may be about 2 s old when it is sent,
plus a short network delay.

**Movement detection:** movement starts after three samples in a row (60 ms) with at least
0.12 g of acceleration after gravity is removed, or at least 20 °/s of rotation. It ends after
both stay below 0.06 g and 10 °/s for 2 s. Three samples are needed so that a single spike does
not count as movement.

**Invalid data:** the firmware checks communication errors, the AHT CRC, value ranges, frozen
all-zero or all-one IMU data, and old readings. Invalid values are sent as `null` and left out
of the database, so they appear as gaps and not as zero.

## 6. MQTT messages and control

| Topic under `bca182/wbmon/rtspark-wb01/` | Purpose |
|---|---|
| `telemetry` | Measurements and health, every 5 s |
| `status` | Online/offline state, output and faults (retained) |
| `cmd/indicator` | ON or OFF (never retained) |
| `ack` | Accepted or rejected, the reason, and the **actual** state |

Examples and all fields are in `architecture.md`.

The broker requires a password, and only the operator account can send real commands. The board
also rejects commands that are badly formed, unsupported, too large, duplicated, expired, or
from an earlier connection. This prevents an old command from switching the output after a
reconnect. lwIP does not tell the program whether a message was retained, so the board uses a
connection token and a time limit based on its own uptime.

**Priority rule:** the last valid action wins, whether it came from a button or MQTT. One task
handles all requests in order. After each change, the firmware reads the pin and reports that
result. It keeps the commanded, requested and actual states separately. The output is always
OFF after start-up, and reconnecting never changes it.

**Limitation:** MQTT is not encrypted. It relies on the Wi-Fi's WPA2 encryption, which is
suitable only for a harmless indicator on a trusted home network.

**Broker discovery (firmware v1.1.0).** Firmware v1.0.0 had the laptop's address built in. On
2026-12-02 the laptop restarted and DHCP gave it a new address; another device then held the old
one, and there was no router access to reserve it. The board could no longer reach the broker, so
all remaining board tests were blocked, and the board's MQTT login attempts would have gone to the
other device. In v1.1.0 the laptop broadcasts a signed announcement every 2 s
(`WMB1 ip=… port=… t=… mac=…`, an HMAC-SHA256 with a private 32-byte key) to UDP port 41883. The
board accepts only a correctly signed announcement for a private address that is not older than the
newest one it has accepted (`docs/design/broker_discovery.md`). On the board it found the laptop's
new DHCP address without a new image, and MQTT was ready 3.8 s after the Wi-Fi join. A wrong-key
announcement was rejected, and a correctly signed announcement one hour older did not change the
address (H2-3, H2-5, H2-6). **Limits:** just after a reset, before the first real announcement, a
replayed old announcement would be accepted until a newer one arrives (normally announced every
2 s, with no guaranteed UDP delivery bound), and MQTT
itself is still not encrypted.

## 7. Data storage and dashboard

The ingestion service rejects invalid messages and duplicates, and counts missing sequence
numbers. If InfluxDB stops, it keeps up to 10,000 points in memory with their original
timestamps. Stopping the ingestion service loses any points still waiting. Messages sent while
it cannot reach the broker are also lost and appear as gaps.

Real and synthetic data use separate topics, buckets, tags and dashboards. The dashboard shows
environmental data, light and proximity, movement and orientation, connection status, time since
the last message, commanded and actual states, acknowledgments, missing messages and system
health. Dashed lines show the limits. Four alert rules cover high temperature, movement, missing
telemetry, and sensor or module faults.

The first real-data screenshot is the dashboard after the first real telemetry on v1.0.0
(`evidence/hardware/dashboard_real_first_telemetry.png`). On v1.1.0, three more were taken
(`p2_hw2_dashboard_real_15m.png`, `p2_hw2_dashboard_real_2h.png` and
`p2_hw2_dashboard_real_final_retest.png`); they are recorded as showing acks, sensor changes,
movement, and commanded versus actual state. Two checked, metadata-free real screenshots are included in `docs/images/`; see
`publication_evidence.md` for exactly what each shows. An alert-firing screenshot is absent
(B13); visible thresholds/events meet page 5's alternative minimum.

![Real board data, two-hour view including acknowledgments](images/p2_hw2_dashboard_real_2h.png)

![Real board data, final light and movement retest](images/p2_hw2_dashboard_real_final_retest.png)

**LCD (firmware v1.1.0).** The LCD was redesigned with the same colours as the restyled Grafana
dashboard (`docs/design/visual_identity.md`): a welcome animation at start-up, an overview page and
a system page. The buzzer state is always shown as a `SOUND`/`MUTED` pill and the output as an `LED`
pill, because on v1.0.0 the operator did not see Mute change (B8). On the board the welcome screen
took **3,014 ms** (75 frames) every time, within the 2,950-3,200 ms target, and the operator saw
DOWN change `SOUND` to `MUTED`. The new layout costs more drawing time: see H2-7 in section 8.3.
The existing private LCD photographs confirm those states, but expose printed identifiers
and a LAN address. They remain excluded until a properly redacted genuine copy is packaged.

## 8. Testing

### 8.1 Offline and synthetic tests (not board results)

The final 2026-12-04 offline review passed 11/11 checks: 3,259 C assertions, 210 Python tests,
mock namespace refusal, generator consistency, PowerShell parsing, Cppcheck and a clean synthetic
`wm_check` build with zero warnings. It is recorded in
`evidence/offline/20261204T094326873157Z_final_review.json`. The earlier sandbox build failure
is retained separately. The provisioned image was not rebuilt and no board operation occurred.

A fresh public-source export initially failed one test that mistakenly depended on an ignored
local hardware record; that failure is preserved. After the test was isolated with temporary
batch records, a second export passed 11/11 checks and 210/210 Python tests without private
configuration. It used the same machine's installed dependencies, so it does not establish
first-time setup on another computer. Both records are named `*_public_source_reproduction.json`.

Selected saved hardware output is available in
[`saved_transcripts.public.md`](../evidence/hardware/saved_transcripts.public.md), with original
line numbers, source hashes and redactions. It includes the upload success, sensor readings,
commands, diagnostics, continuity totals and later MQTT drop. These are text excerpts from
existing logs, not newly captured screenshots. The separate control JSON includes actual-state
acknowledgments; the first-telemetry comparison and continuity JSON record database checks.

The offline tests and the historical synthetic end-to-end test are listed in `verification_matrix.md`,
with evidence in `evidence/offline/`. The mock device uses the firmware's real MQTT, command
and movement code and lwIP's real MQTT client. Its sensor values are made up, and Windows
provides the TCP connection. **These tests therefore do not check the board's sensors, Wi-Fi
module, real-time timing, or actual LED.**

### 8.2 Board results, firmware v1.0.0 (2026-12-01)

The board tests were run on 2026-12-01 (times UTC+8) with firmware **v1.0.0** (ELF SHA-256
`d0b49d2a…`, BIN SHA-256 `49f95237…`). All results below come from boot `a51afd38`. Details and
evidence files are in `verification_matrix.md`, Part B. These results apply to v1.0.0 only. The
board has run firmware v1.1.0 since 2026-12-03; those results are in section 8.3 and do not replace
the ones below.

| Test | Result |
|---|---|
| Upload and start-up | **PASS (B1, B2).** One upload at 18:24:55, `Verified OK`. Start-up showed all three sensor chips and the LCD (ID `81b3`); Wi-Fi joined in 4.3 s and MQTT was ready about 0.1 s later. MCU ID 0x413, 1024 KB flash, chip ID matching the Project 1 records |
| Change in each sensor (light and proximity twice) | Temperature 31.36 → 34.01 °C and humidity 84.41 → 100.0 %RH: **PASS** (B3; AHT model unconfirmed). Proximity 1 → 1023 and 4 → 1023 counts: **PASS** (B5). Light: run 1 **NOT VALID** (0 lux baseline), run 2 6.57 → 0.0 lux PASS; retested on v1.1.0 (section 8.3) (B4). Tilt 1.06 g, up to 92.75°: **PASS**; movement event detected but the baseline was not still: **FAIL**; retested on v1.1.0 (section 8.3) (B6). Microphone −48.67 → −22.9 dBFS: **PASS** (B7) |
| Keys, LEDs, buzzer, matrix, LCD, IR, flash, RTC and microSD | UP, LEFT, RIGHT, both LEDs, buzzer, matrix and LCD pages confirmed by the operator. **DOWN/Mute unresolved:** the operator did not see Mute change, but the serial log shows four presses each switching mute; retested on v1.1.0 (section 8.3) (B8). Self-test twice: flash, IR echo, codec and RTC PASS; microSD `NO_CARD` (no card, not tested) (B9). Indicator OFF after start-up (B10) |
| Tasks running together, with timing | **Not analysed for v1.0.0** (boot `a51afd38`). The analysis was done on v1.1.0 (section 8.3, B11) |
| Real telemetry in InfluxDB and Grafana | **PASS (B12):** the first 14 messages matched in the serial log and InfluxDB (6 fields, 0 mismatches) and in a Grafana query. Dashboard review and alert: not done on v1.0.0; v1.1.0 screenshots in section 8.3 (B13) |
| ON, OFF, invalid commands, acks and button priority | **PASS: 25 of 25 checks** (B15), including 12 invalid commands, one duplicate and the login/permission checks. Acks reported the actual state, UP overrode the remote ON, and a later remote ON won (B16). The operator saw the remote LED sequence (B14) |
| Command time, at least 10 trials: minimum / median / maximum | **20 of 20: 57.35 / 89.88 / 249.27 ms** (B17) |
| Broker stopped for 30 s: recovery time, reset, missing messages | **Automated checks PASS (B18):** first telemetry 3.9 s after the broker restarted, same boot ID (no reset), new session, 6 messages counted as unsent, commands worked afterwards. UP worked during the outage according to the serial log, but **the visible LED change during the outage was not confirmed**; repeated on v1.1.0 (section 8.3) |
| 30-minute run: expected / received / stored / missing, resets, disconnections, faults | **PASS (B19), 1,830.7 s:** 367 expected by sequence (366 by clock) / 367 received / 367 stored / 0 missing; 0 duplicates or malformed messages; 0 resets, 0 disconnections, no faults; health counters unchanged. Longest time between arrivals 11.02 s (cause not determined) |

**Deviations and events outside the tests:**

- During the 30.5-minute run the board was not left alone: UP was pressed six times and movement
  was detected twice. The pass rules do not cover this and were not changed.
- During that run, the light check in the test tool was corrected to need a baseline of at least
  2 lux, because light run 1 had passed with a 0 lux baseline. The firmware did not change.
- After the run, the board restarted at about 19:48, 20:13 (at least three boots) and 21:49. Each
  restart came with a USB disconnect logged by Windows (a USB hub dropping at 20:13 and 21:49) and
  reported `reset=reset-pin`, with no firmware fault. From about 21:40 to 21:46 MQTT dropped
  repeatedly while Wi-Fi stayed joined; the board recovered without a restart. **The causes of both
  are not determined.** These events came after the 30.5-minute run, so its result is unchanged.
- On 2026-12-03 the retests were at first blocked: the laptop's address had changed and the old
  address was used by another device. Firmware v1.1.0, which finds the broker itself, was approved
  and uploaded that day (section 8.3).
- **Correction (2026-12-03):** the user's genuine power-on before the v1.1.0 upload also reported
  `reset=reset-pin`. So `reset-pin` does not show that the restarts above happened without a power
  loss.

### 8.3 Board results, firmware v1.1.0 (2026-12-03)

Batch P2-HW2 was run on 2026-12-03 (times UTC+8) after the user approved the firewall change, one
upload and the repeats. The 1 MB backup taken first began with exactly the tested v1.0.0 image, and
the chip ID matched 2026-12-01. One upload at 17:58, `Verified OK` (ELF SHA-256 `eec4b82e…`).
Unless stated otherwise, the results come from boot `f96d26d2`. Details are in
`verification_matrix.md`, Part C and the rows marked v1.1.0 in Part B. **These results apply to
v1.1.0 only.**

| Test | Result |
|---|---|
| Start-up, welcome screen and broker discovery | **PASS (H2-1 to H2-6).** `ver=1.1.0`, no `#FATAL`. Welcome 3,014 ms, 75 frames. The board found the laptop's new DHCP address from the signed announcement, and MQTT was ready 3.8 s after the Wi-Fi join. The first 10 messages matched between serial and InfluxDB (5 values). A wrong-key announcement was rejected; an older signed announcement did not change the address (the `stale` counter itself is not printed) |
| LCD redraw time | **FAIL against its own 40 ms target (H2-7):** longest redraw 42.0-43.7 ms. The sensor's `late_max_us` stayed 0 |
| Light, covered twice | **PASS on the third attempt (B4):** 5.8 → 0.0 lux and 5.75 → 0.0 lux. Earlier attempts kept: three runs NOT VALID (0 lux baselines), one run PASS by the rule but doubtful (the reading fell before the timed cover) |
| Movement event | **PASS on the third attempt (B6):** still baseline, then 2.80 g and 444.4 °/s. Attempt 1 FAIL (not still); attempt 2 FAIL by the tool, but the stored data show the board was still (a tool-timing error) |
| DOWN / Mute | **PASS (B8):** the operator saw `SOUND` change to `MUTED` |
| Self-test, three times | Flash, IR echo, codec and RTC PASS; microSD `NO_CARD` (B9) |
| Tasks running together | **PASS (B11, final boot):** 50.0 Hz, 0 µs late, every task at least 149 free stack words, longest command queue wait 51 µs. The whole log fails only "one boot ID" (4 boots, all explained) |
| ON, OFF, invalid commands, acks and button priority | **25 of 25** with the operator (B15, B16). The first, unattended run was 24 of 25 because the button check needs the operator; it is kept |
| Command time: minimum / median / maximum | **20 of 20: 56.81 / 80.44 / 255.12 ms** (B17) |
| Broker stopped for 30 s | **Automated checks PASS (B18):** first telemetry 4.4 s after the broker restarted, same boot ID, unsent messages counted, a command worked afterwards. UP was pressed three times during the outage; the operator said they checked the LED "with my own eyes", without saying what it did |
| 30-minute run | **PASS (B19), 1,830.2 s:** 367 expected / 367 received / 367 stored / 0 missing; 0 duplicates, malformed or invalid messages; 0 resets, 0 disconnections, no faults; health unchanged. Longest time between arrivals 7.05 s. The board was left alone |
| Dashboard screenshots | Real data with acks, sensor changes, movement and commanded versus actual state. **An alert is not recorded (B13)** |

**Retest history.** The light and movement retests needed three attempts, and every attempt is
kept. Attempt 1: both light baselines were 0 lux (NOT VALID), and the board was not still before the
movement step. Attempt 2: light run 1 was NOT VALID (the torch went off during the baseline), and
light run 2 passed by the rule although the reading began to fall about 6 s before the timed cover.
The movement step failed by the tool, but the stored data show that the board was still from
18:28:57 to 18:30:02. The tool's start check had passed before the message reporting the earlier
movement (18:28:45) arrived, so the failure came from the tool's timing, not the board. The tool
was then fixed, without a firmware change: each step starts only after steady light or a still
board, and only telemetry arriving at least 5.5 s after Enter counts. Attempt 3, with the fixed
tool, passed. The attempt-2 light run is retained as a tool PASS but treated as inconclusive for controlled
repeatability; only attempt 3 supports the repeatability claim.

**Deviations and events:**

- The board was on the user's USB dock instead of a laptop port, because the laptop's own ports are
  unreliable. There were **0 serial disconnects** during the whole session, and no restarts other
  than the two RESET presses at 18:04.
- One MQTT drop at 19:09:34, after the 30.5-minute run had ended: the broker reported a keepalive
  timeout, Wi-Fi stayed joined, the board reconnected in about 8 s, and 2 messages were counted as
  unsent. It is the same pattern as on 2026-12-01, and **the cause is not determined**.
- During the recovery test's outage UP was pressed three times (the plan asked for one press).

**Command time** is measured from just before the command client publishes a command until it
receives the matching acknowledgment of the actual state. It includes the laptop, broker, Wi-Fi
and board in both directions. It does not include a person noticing the LED. Failed trials are
reported, not replaced.

**Expected messages** in the 30-minute run come from the board's sequence numbers, checked
against the elapsed time divided by 5 s. This also reveals messages missing at the start or end.

## 9. Discussion

On firmware v1.0.0 the board met the main measured targets: 20 of 20 commands with a median of
89.88 ms, no missing or unstored messages in 30.5 minutes, recovery 3.9 s after a broker outage
without a reset, and every invalid or unauthorized command rejected. Firmware v1.1.0 repeated
these results: 20 of 20 commands with a median of 80.44 ms, 367 of 367 messages in 30.5 minutes
with the board untouched, recovery 4.4 s after a broker outage, and 25 of 25 control checks. The
two versions differ in the network and display code, so each result is reported with its version.
The open points on v1.0.0 and how v1.1.0 settled them:

- **Light run 1** was not valid because its baseline was 0 lux, so covering the sensor could not
  lower the reading. The check was made stricter (at least 2 lux). On v1.1.0 the light test passed
  twice on the third attempt; the first two attempts are kept (NOT VALID or doubtful).
- **Movement** was detected on v1.0.0, but a movement event was recorded shortly before the step,
  so "still before" was not met. On v1.1.0 it passed on the third attempt. The second attempt's
  failure came from the test tool's timing, which the stored data disproved; the tool was fixed.
  This shows that a test tool can fail for its own reasons, and that keeping the raw data made the
  failure checkable.
- **DOWN/Mute:** on v1.0.0 the log showed mute switching, but the operator did not see it on the
  LCD. On v1.1.0, with a larger `MUTED` pill, the operator saw it change. Why it was not seen on
  v1.0.0 is not known.
- **LED during the broker outage:** on v1.0.0 the operator could not say when the LED changed. On
  v1.1.0 the operator said they checked it "with my own eyes", but not what it did, so the visible
  change is still not specifically confirmed. The serial log shows the pin changing both times.
- **LCD redraw time (H2-7):** the new layout takes 42.0-43.7 ms per redraw, above the 40 ms target
  set for it (v1.0.0's layout: 12.5 ms). Because the display task has a lower priority than the
  sensor and control tasks, the sensor was never late (0 µs); no effect on sensing was measured. The target was not changed and the result is reported as a FAIL.
- **Broker discovery** removed the dependence on a fixed laptop address, which had blocked all board
  tests after a DHCP change.
- The **restarts and MQTT drops after the 30.5-minute run on v1.0.0** show that the system depends
  on the USB connection and the network path. On v1.1.0, with the board on a USB dock, there were
  no serial disconnects and no unexplained restarts, but one MQTT drop still happened after the
  run (19:09, reconnected in about 8 s). The cause of the MQTT drops is not determined.
- The tests support integration and repeatable behavior over the measured intervals. They do not
  establish calibrated accuracy, continuous operation beyond those intervals, or recovery from
  every possible network fault. Keeping failed attempts separates evidence of improvement from
  claims that the system has never failed.

Known limitations:

- The limits for temperature, humidity, light and movement need to be confirmed on the board.
  Very slow movement may be missed by the movement event, but still changes the tilt value.
- Proximity is not a distance, and sound level is not dB SPL.
- The pin read-back shows the output's electrical state, but cannot detect a broken LED.
- Telemetry is not saved while the board is offline. Missing messages are counted.
- If the microphone codec fails at start-up, it is reported but not tried again until a restart.
- A fatal firmware error turns on the red LED and stops the board. There is no watchdog, so the
  board must be restarted manually.
- MQTT is not encrypted (section 6).
- The AHT part's exact model is unconfirmed (no visible marking). microSD was not tested (no
  card), and the IR receiver was tested only with the board's own signal.
- Command time is measured to the acknowledgment, not to the LED being seen. The light baselines
  in the light test were low (v1.0.0: 0 and 6.57 lux; v1.1.0 passing runs: 5.8 and 5.75 lux).
- Recovery from a Wi-Fi router outage was not tested; only a broker outage was.
- The LCD redraw time on v1.1.0 (42.0-43.7 ms) is above its 40 ms target (H2-7).
- No alert screenshot with real data is recorded (B13).
- The cause of the MQTT drops (2026-12-01 and 19:09 on 2026-12-03) is not determined.
- Broker discovery depends on UDP broadcasts reaching the board, and briefly trusts an old signed
  announcement right after a reset (section 6).
- Board results are labelled with their firmware version: v1.0.0 (2026-12-01) or v1.1.0
  (2026-12-03). A v1.1.0 result does not prove v1.0.0, and the reverse.

## 10. Conclusion

The prototype integrates onboard sensing, MQTT control, timestamped InfluxDB logging and
Grafana monitoring using STM32Cube, FreeRTOS and PlatformIO. Firmware 1.1.0 demonstrated
20 successful command-response trials, 25 of 25 operator-assisted control checks, 367 of 367
messages received and stored during a 30.5-minute run, and recovery after a broker outage
without reflashing. Signed discovery also restored operation after the broker laptop changed address.

These results have limits: LCD redraw exceeded its 40 ms project target, the exact AHT model is
unconfirmed, microSD and an external IR remote were unavailable, and an unexplained MQTT drop
occurred after the sustained run. Earlier failed and invalid attempts remain part of the record.
The work demonstrates the required logging, monitoring and control functions; the final
submission still needs the approved publication destination and complete genuine visual evidence.
Both members must review and be able to explain this report and implementation.

## References and acknowledgments

See `ATTRIBUTION.md` for the reused code, libraries, licences, datasheets and use of AI
assistance. Both members must review that disclosure and be able to explain the design.
