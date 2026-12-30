# Architecture

## Problem and purpose

Shared electronics benches have two kinds of problem that people often miss:

- **Conditions:** high temperature or humidity can affect parts and equipment, very dry air
  increases the risk of static discharge, and poor light makes work unsafe.
- **Movement:** an instrument may be knocked, tilted or moved while nobody is watching.

The RT-Spark sits on the bench or is attached to the equipment. It logs conditions and
movement, warns people nearby, and has an indicator that can be controlled remotely, for
example to mark a bench as "reserved" or "do not touch". It is a classroom prototype, not a
safety or security device.

| Measurement | Why it matters here | Condition (on / off, with hysteresis) |
|---|---|---|
| Temperature | Equipment and comfort | high 32 / 31 °C, low 18 / 19 °C |
| Humidity | Moisture, static discharge | high 75 / 72 %RH, low 30 / 33 %RH |
| Light | Safe working light | low 50 / 70 lx |
| Proximity | An object or hand close to the sensor | near 516 / 263 counts |
| Acceleration and rotation | Knocks, movement, tilt | see "Movement detection" |
| Sound level | Activity near the bench | displayed only, no threshold |

The proximity limits come from earlier Lab 4 measurements on this board. The other limits are
design choices and need to be confirmed during the hardware session.

## System diagram

```mermaid
flowchart LR
  subgraph Board["RT-Spark STM32F407, FreeRTOS"]
    S[Sensors] --> ST[sensor task]
    MIC[Microphone] --> SO[sound task] --> ST
    ST -- telemetry mailbox --> NT[net task: lwIP + MQTT]
    ST -- movement events --> CT[control task]
    K[Keys] -- interrupt, queue --> CT
    CT --> LED[LEDs, buzzer, RGB matrix]
    LED -. pin read-back .-> CT
    ST -- live mailbox --> D[display task] --> LCD
    NT -- commands --> CT
    CT -- acks, status requests --> NT
    NT <--> W[RW007 Wi-Fi]
  end
  W <-- "MQTT, password + ACL" --> B[(Mosquitto)]
  B -- telemetry, status, ack --> I[Ingestion service]
  I -- UTC timestamp, line protocol --> DB[(InfluxDB)]
  DB -- Flux, read-only token --> G[Grafana]
  C[Command client] -- "cmd/indicator" --> B
  B -- "ack, status" --> C
```

Mosquitto only passes messages and Grafana only displays data. Commands never go through
Grafana. All services run on one Windows laptop. InfluxDB and Grafana are reachable only from
that laptop. Mosquitto also listens on the laptop's LAN address, but only after `start -Lan`.

## FreeRTOS design

Kernel V10.3.1, preemptive, 1 kHz tick. The 48 KB `heap_4` heap is in CCM RAM, so task stacks
are there too. **DMA cannot access CCM RAM**, so all DMA buffers are static variables in SRAM.

| Task | Priority | Stack (words) | Runs | Responsibility | Why this priority |
|---|---|---|---|---|---|
| sound | 6 | 512 | DMA notification, 16 ms | Reduces audio to a level | Shortest deadline, very little work |
| control | 5 | 640 | Queue event, or every 20 ms | **Only writer of the outputs**; keys, command checks, acks | Fast response; short, event-driven work |
| sensor | 4 | 640 | `vTaskDelayUntil`, 20 ms | All measurements, movement, telemetry sample | Fixed 50 Hz sampling |
| net | 3 | 1024 | Wi-Fi interrupt notification, or 20 ms | **Only user of RW007, lwIP and MQTT** | May wait for seconds, so it must not block the tasks above |
| display | 2 | 640 | `vTaskDelayUntil`, 500 ms | Only user of the LCD | A slow redraw must not delay other work |
| health | 1 | 640 | Every 10 s, or the RIGHT key | Diagnostics and module self-test | Background work |

The kernel also creates the timer service task (priority 6, 256 words, no application timers)
and the idle task (priority 0). The stack sizes are estimates with a safety margin. Stack
overflow checking (method 2) is on, and `#TASK` reports each task's unused stack. Real values
**must be measured on the board**.

| Period | Activity |
|---|---|
| 20 ms | IMU sample and movement detection |
| 200 ms | Live values for the LCD and local alerts |
| 2 s | AP3216C; AHT measurement (start it, then read it 100 ms later) |
| 5 s | One telemetry message |
| 10 s | Re-initialise failed sensors; serial health report |
| 30 s, and on every change | Status message |

Re-initialising a failed IMU delays the sensor task by about 120 ms, at most once every 10 s.
This is visible in `late_max_us`.

### Communication between tasks

| Mechanism | From -> to | Why |
|---|---|---|
| `g_ctl_q`, queue of 8 | key interrupt, net, sensor -> control | One ordered list of requests defines "last action" |
| `g_out_q`, queue of 8 | control, sensor -> net | Other tasks never call the network stack |
| `g_tel_mb`, 1-item mailbox | sensor -> net | `xQueueOverwrite` never blocks; `seq` shows any skipped sample |
| `g_live_mb`, `g_ind_mb`, `g_sound_mb` mailboxes | one writer -> several readers (`xQueuePeek`) | Each reader gets a complete, consistent copy |
| Task notifications | audio DMA -> sound; Wi-Fi interrupt -> net; RIGHT key -> health | Lightest way to signal one task |
| I2C2 mutex | sensor, sound, health | Shared bus. Priority inheritance limits waiting |
| SPI2 mutex | net (RW007), health (flash) | Shared bus |
| Short critical section | `bm_log()` -> UART interrupt | Copies a whole log line. Logging never waits for the UART |

Single-word flags and counters each have one writing task while the scheduler is running. The
exceptions are the drop counters `g_ctl_drops` and `g_out_drops`, which are increased from
several places. If two increases happen at the same moment, one may be lost, so **these two
counters are a lower bound**.

Tasks never wait for space in an application queue. If a queue is full, the message is dropped
and counted. If a command is dropped for this reason, the net task answers `busy`.

**Interrupt priorities** (lower number = more urgent; 5 and above may call FreeRTOS): TIM6 HAL
tick 3, TIM7 IR transmit 4, audio DMA 5, Wi-Fi 6, matrix DMA 6, UART 7, keys and IR receive 8.
TIM6 and TIM7 never call FreeRTOS. SysTick, PendSV and SVC belong to the kernel.

## Movement detection (no machine learning)

1. Estimate gravity with a low-pass filter (time constant 0.5 s).
2. `dyn_g = |acceleration - gravity|` and `gyro = |angular rate|`.
3. **Start:** `dyn_g >= 0.12 g` or `gyro >= 20 deg/s` for 3 samples in a row (60 ms).
4. **End:** `dyn_g < 0.06 g` and `gyro < 10 deg/s` for 2 s.
5. `tilt_deg` is the angle from the direction of gravity recorded after the first 2 s of
   stillness. It is `null` until then.

Subtracting gravity makes detection work in any position and removes constant accelerometer
offset. The gyroscope limits are above its normal offset of a few degrees per second. A very
slow movement may stay below both start limits, but still changes `tilt_deg`. Each telemetry
message includes the highest values in its 5 s window, a window flag and a running event count,
so short events between messages are not lost.

## MQTT

MQTT 3.1.1, QoS 1, clean session, keep-alive 15 s.

| Topic under `bca182/wbmon/rtspark-wb01/` | Direction | Retained | Content |
|---|---|---|---|
| `telemetry` | device -> | no | One sample every 5 s |
| `status` | device -> | **yes** | Online state, firmware, indicator, faults. The broker publishes `offline` as the last will |
| `cmd/indicator` | -> device | **never** | `ON` or `OFF` |
| `ack` | device -> | no | One answer per command |

Tests use `bca182-test/wbmon/sim-wb01/...` instead. Every message contains `v`, `type`,
`device_id`, `src` (`device` or `synthetic`), `boot_id` (new at each boot) and `session` (new
at each connection). Messages are limited to 1,399 bytes; the largest possible telemetry
message is 1,103 bytes. `backend/wm/schema.py` defines every field and its limits.

Example telemetry (illustrative values, not a measurement):

```json
{"v":1,"type":"telemetry","device_id":"rtspark-wb01","src":"device","boot_id":"0a1b2c3d",
 "session":"0a1b2c3d-1","seq":7,"uptime_ms":35000,"temperature_c":27.32,"humidity_pct":61.20,
 "light_lux":123.5,"proximity_raw":45,"accel_g":[0.0100,-0.0200,1.0000],
 "gyro_dps":[1.50,-1.00,0.50],
 "motion":{"active":false,"event":true,"events":2,"dyn_g":0.0031,"peak_g":0.2500,
           "peak_dps":31.50,"tilt_deg":0.40},
 "sound_dbfs":-52.3,"valid":{"env":true,"light":true,"prox":true,"imu":true,"sound":true},
 "conditions":["object_near"],"faults":[],
 "indicator":{"commanded":"ON","requested":"OFF","actual":"OFF","source":"local"},
 "health":{"heap_free":20000,"heap_min":19000,"stack_min_words":100,"sensor_late_max_us":900,
           "queue_drops":0,"log_drops":0,"i2c_errors":0,"mqtt_reconnects":0,
           "wifi_disconnects":0,"telemetry_unsent":0,"rejected_msgs":0}}
```

If a sensor is not valid, its values are `null`, never an old value or zero.

### Commands

```json
{"v":1,"cmd_id":"4f1c","action":"ON","session":"0a1b2c3d-1","expires_uptime_ms":43000}
{"v":1,"type":"ack",...,"cmd_id":"4f1c","action":"ON","result":"accepted","reason":null,
 "actual":"ON","source":"remote","uptime_ms":35210}
```

The network task accepts only the exact topic and at most 256 bytes. The control task then
checks the message in this order. If a check fails, the output does not change.

1. **Format:** a strict JSON object with exactly these five fields, the right version, a valid
   ID, and `ON` or `OFF`. Reasons: `too_large`, `bad_json`, `unknown_field`, `missing_field`,
   `bad_version`, `bad_cmd_id`, `unsupported_action`.
2. **Duplicate:** the ID is not one of the last 16 applied IDs (`duplicate`).
3. **Session:** it matches the current MQTT connection (`stale_session`).
4. **Expiry:** the device uptime has not passed the limit (`expired`), and the limit is at most
   30 s ahead (`bad_expiry`).
5. **Waiting time:** the command waited at most 2 s inside the board (`stale_queue`).
6. **Result:** set the pin, then **read it back**. If it did not change, the answer is
   `output_fault` with the real state.

A full control queue gives `busy`.

**Why a session and an expiry?** lwIP's MQTT client doesn't tell the application whether a
message was retained, and the board has no trusted clock. The session rejects anything
retained or prepared before a reconnect or reboot. The expiry rejects messages delayed within
one connection. The command client gets both values from a live message, so its first command
may wait for the next telemetry message (about 5 s).

### Who controls the indicator

**The last valid action wins.** Key presses and remote commands enter the same queue, and only
the control task changes the output. A rejected command changes nothing. The UP key toggles the
**actual** state. The indicator is always **OFF** after start-up, and a reconnect never changes
it.

Three states are kept separately: `commanded` (last accepted remote command, or `null`),
`requested` (last valid request from any source) and `actual` (read back from the pin). The
read-back shows the electrical state of the pin. It cannot detect a broken LED, so the operator
must also see the light.

### Security

- Anonymous access is off. Each user has a random 24-byte password, and Mosquitto stores only
  salted hashes.
- The access list is generated from `backend/wm/config.py`. Only `wm-operator` can send real
  commands, ingestion cannot publish anything, and test users cannot use the real topics.
- Passwords are stored only in git-ignored files, and the Wi-Fi password only in
  `include/wm_secrets.h`. **The compiled firmware contains them too,** so never share it.
- InfluxDB uses separate write-only (ingestion) and read-only (Grafana) tokens.
- **Limitation: MQTT is not encrypted.** On the LAN, its password and messages are protected
  only by the Wi-Fi's WPA2 encryption. Someone already on that network may be able to read them
  and send commands. This is acceptable only for a harmless indicator on a trusted home
  network. Never forward the port to the internet. TLS would be the next improvement.
- **Limitation:** the session and expiry values protect against old messages. They are not
  secret and do not replace the password.

### Connection recovery

| Failure | Behaviour |
|---|---|
| Broker unavailable | Each attempt is limited to 10 s per step (connect, subscribe). Retries after 1, 2, 4 ... 30 s, then subscribes again and sends its status |
| Broker stops responding | Detected by the 15 s keep-alive (about 25 s). The broker publishes `offline` |
| Wi-Fi lost | The connection is dropped and Wi-Fi rejoined. Two failed joins in a row restart the RW007 |
| Not connected to MQTT, and no network frames for 60 s | The RW007 is restarted |
| RW007 stops answering | All waits have time limits (Project 1 had one without a limit) |
| During any outage | Sensing, keys, LED, LCD and local alerts continue. Telemetry not given to the MQTT client is counted in `telemetry_unsent` |

QoS 1 messages being sent when the connection drops are not sent again by lwIP. **Gaps in
`seq` are the reliable count of missing telemetry. `telemetry_unsent` can be lower:** before a
frozen connection is detected (up to about 25 s), some messages have already been given to the
MQTT client. In the first synthetic test, such a gap had 23 messages, but only 12 were counted. Status is sent again after reconnecting. An ack can be lost, so the
client reports **unknown**, never success. It can retry with the same `cmd_id`: if the board
had already applied it, the answer is `duplicate` with the actual state.

## Ingestion and InfluxDB

`backend/wm/ingest.py` checks every message against a strict schema. A message is rejected if
its `src` doesn't match the topic. **This keeps synthetic data out of the real bucket.**

**Timestamp:** UTC time on the laptop when the message arrives. The measurement is slightly
older because of network delay. AHT and AP3216C values may be up to about 2 s older because
they are sampled every 2 s. A timestamp is adjusted by 1 ns if two messages would otherwise
overwrite each other. Device `uptime_ms`, `seq` and `boot_id` are stored too.

| Failure | Behaviour |
|---|---|
| Broker unavailable | Reconnects after 1-30 s and subscribes again. Messages sent meanwhile are missed, because storing them later would give them the wrong time |
| InfluxDB unavailable, or 401/403/404/408/429/5xx response | Keeps up to 10,000 points in memory and retries after 1-30 s with the original timestamps. When full, the oldest points are dropped and counted |
| Other 4xx response (bad data) | Sends the points one by one and drops only the rejected ones |
| Service stopped | Tries to save waiting points only if it is stopped with Ctrl+C. `workbench.ps1 stop` ends it at once, so any waiting points are lost |

| Bucket | Data | Tag `data_source` |
|---|---|---|
| `workbench` | Real board only | `device` |
| `workbench_test` | Mock device only | `synthetic` |

All measurements have the tags `device_id` and `data_source`. `boot_id` is a field, so reboots
do not create new series.

| Measurement | Fields |
|---|---|
| `workbench_telemetry` | `temperature_c`, `humidity_pct`, `light_lux`, `proximity_raw`, `accel_{x,y,z}_g`, `gyro_{x,y,z}_dps`, `motion_{dyn_g,peak_g,peak_dps,active,event,events}`, `tilt_deg`, `sound_dbfs`, `valid_*`, `cond_*`, `fault_count`, `faults`, `indicator_{commanded,requested,actual,source}`, `health_*`, `seq`, `seq_gap`, `uptime_ms`, `boot_id`, `session` |
| `workbench_status` | `online`, `retained`, `reason`, `uptime_ms`, `fw`, `build`, `reset`, `modules`, `moving`, `motion_events`, `fault_count`, `faults`, `indicator_*`, `cmd_*`, `boot_id`, `session` |
| `workbench_ack` | `cmd_id`, `action`, `result`, `reason`, `accepted`, `actual`, `source`, `uptime_ms`, `boot_id`, `session` |

States are stored as 1 (ON/true) and 0 (OFF/false). For `indicator_commanded`, -1 means there
has been no remote command since boot. A missing measurement is left out, never stored as zero.

## Grafana

`backend/grafana/generate.py` creates two dashboards from the same code:
**Workbench Monitor** (real data) and **SYNTHETIC TEST DATA - Workbench Monitor**. Both have a
time-range picker and refresh every 5 s.

| Required view | Panels |
|---|---|
| Temperature and humidity | Temperature; Relative humidity (limits shown) |
| Light and proximity | Ambient light; Proximity (limits shown) |
| Movement and orientation | Peak acceleration; Peak rotation; Movement events; Orientation change; Axes; event markers on the movement charts |
| Connection and last data | Device status; Data age; Last telemetry |
| Commanded versus actual | Two state panels, a timeline and an acknowledgment table |
| Limits and alerts | Limit lines, and four alert rules: high temperature, movement, no telemetry for 30 s, and sensor/module fault |

Each chart shows one unit. **Device status** shows the last status received, so check **Data
age** too: if ingestion stops, the status cannot update. Alerts are shown only in Grafana and
are not emailed. They use real data only, so "No current telemetry" is active whenever the
board is off.
