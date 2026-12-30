# P2-HW2 plan and completed session: broker discovery and LCD design

**Status: DONE (2026-12-03).** The user approved A1, A2 and A3. The board now runs firmware 1.1.0.

- **Results:**
  - H2-1 to H2-6 passed.
  - **H2-7 failed against its own 40 ms target** (42.0–43.7 ms, with no sensor lateness).
  - 30.5-minute run: 367 of 367. Latency: 20 of 20. Control: 25 of 25. Recovery: passed.
  - Light (2 runs), movement and DOWN passed after retests.
  - All results are in `RESUME.md`.
- **Deviation:** the board was on the user's USB dock, not a laptop port (the laptop's own ports are
  unreliable). There were no serial disconnects during the whole session.
- **Cleanup:** the services are stopped and the firewall rule is removed.
- **The plan as approved follows.** It is kept unchanged except for H2-1, which also accepts the `#ID` line.

## Why a new image is needed

On 2026-12-02 the laptop restarted, and DHCP gave it `<broker-LAN-address>`. Firmware 1.0.0 can reach the
broker only at `.102`, which another device now uses. The user has no router access, so
`.102` cannot be reserved or freed. Every remaining board test needs MQTT, so they are blocked. The
user asked to combine the fix with the planned LCD design, so only one upload is needed.

## What changes (firmware 1.1.0)

| Area | Change | Offline evidence |
|---|---|---|
| Broker address | `WM_MQTT_HOST "auto"`. The board waits for the laptop's signed UDP announcement, and follows the newest one (`docs/design/broker_discovery.md`). | `tests/host/test_beacon.c` (188 checks, including SHA-256/HMAC test vectors, tampering, replay and fuzzing), `tests/python/test_beacon.py` (C and Python produce the identical announcement) |
| Laptop | `workbench.ps1 start -Lan` detects the current LAN address, and starts `wm.beacon` | `tests/python/test_beacon.py` |
| LCD | New design: welcome screen (3.0 s), overview and system pages, larger `MUTED` and `LED` pills | `tests/host/test_ui.c` (299 checks with previews) and `docs/design/lcd_*_SIMULATED.png` |
| Grafana | Restyled with the same colours, and the same queries and alerts | `tests/python/test_dashboard_design.py` and `docs/design/grafana_redesign_SYNTHETIC.png` |

Unchanged:

- The sensor, control and sound tasks (`task_sensor.c`, `task_control.c`, `task_sound.c`).
- `wm_control.c`, `wm_sense.c` and `wm_json.c`.
- The MQTT topics, message schema and ACL.

Hashes of the earlier source are in `private/snapshots/source_20261203_pre_ui_broker.manifest.json`.

**Prepared image** (`evidence/hardware/prepared_P2-HW2.json`):

- ELF `eec4b82e90a629f6ffa9af0648f6d931973c7d673424718c05f37d09729232b4`
- BIN `1694c77b52bf906362c2a11d58ad04355860e5b2a23a963ee741dd9356f57809`
- Size: 125,300 B, loaded at `0x08000000–0x0801E973`
- **Sectors 0–4 only** (erase span `0x08000000–0x0801FFFF`), the same scope as P2-HW1

Offline checks: 18 of 18 passed, and all three firmware builds have 0 warnings.

## Approvals needed (each one separately)

| # | What | Why |
|---|---|---|
| **A1** | Change the existing firewall rule `BCA182 P2 Mosquitto`: set the local address from `.102` to **Any**. Keep TCP 1883, the remote addresses `<home-LAN-subnet>`, the Wi-Fi interface, the Public profile and Project 2's `mosquitto.exe`. It needs one administrator prompt. | Then a new DHCP address needs no further firewall change. The announcements go out from the laptop, so they need no inbound rule. |
| **A2** | **One** guarded upload of batch P2-HW2 (the ELF above, sectors 0–4). It replaces the tested firmware 1.0.0. A new read-only preflight backs up the whole flash first. | It enables broker discovery and the new LCD. |
| A3 (recommended) | Repeat the automated control (25 checks) and latency (20 trials) tests, and a new 30-minute run, on 1.1.0. | The network task changed, so the results for 1.0.0 do not prove 1.1.0. The 367/367 result for 1.0.0 stays as it is. |

If A2 is not approved: firmware 1.0.0 stays, the pending retests are recorded as **blocked**, and the
submission reports the results for 1.0.0 with this limitation.

## Session order (fewest physical steps)

**Before the user touches anything:**

1. Check the laptop's Wi-Fi address, and that `.venv`, the services, the firewall rule (after A1) and
   the `prepared_P2-HW2.json` hash all match.
2. Start the services with `workbench.ps1 start -Lan`, and check that `status` includes `beacon`.
3. Start a **new** serial capture, `evidence/hardware/p2_hw2_serial.log`. It must never append to the P2-HW1 log.

**User, step 1 (one message):**

- Plug the RT-Spark **directly into a laptop USB port, not through the hub**. The investigation of the
  restarts on 1 Dec found that a USB hub dropped off the bus at the same moments.
- Take a photo of the LCD **before** the upload, showing the 1.0.0 page.

**Agent, without physical steps:**

1. Run the read-only preflight: `probe_readonly.py`. It backs up the 1 MB flash.
2. Check that the backup begins with the exact P2-HW1 BIN (`49f95237…`), which proves the tested
   image was on the board.
3. Ask for the final **"YES, upload P2-HW2"**.
4. Do **one** upload with `WM_APPROVED_BATCH=P2-HW2`, and record the log and the consumed marker.

**Automatic checks after the upload, read from the serial log, MQTT and InfluxDB:**

| Check | Pass rule |
|---|---|
| H2-1 Boot | `#BOOT,fw=wm-monitor,ver=1.1.0`, or the `#ID` line repeated every 10 s with `ver=1.1.0` (a `#BOOT` line printed while USB is reconnecting is lost, as on 1 Dec). One boot ID, no `#FATAL` |
| H2-2 Welcome timing | `#UI,welcome_ms` between 2,950 and 3,200, `frames` at least 60 |
| H2-3 Discovery | `#BROKER,mode=discover`, then `#BROKER,source=beacon,ip=<laptop address>`, then `#MQTT,ready` within 30 s of the Wi-Fi join |
| H2-4 Telemetry | The first 10 messages match between serial and InfluxDB (the P2-HW1 method) |
| H2-5 Wrong key | The agent broadcasts one announcement with a wrong MAC. The board's `#BROKER,rejected` count rises and the connection stays |
| H2-6 Replay | The agent sends an old, recorded valid announcement. `stale` rises and the address does not change |
| H2-7 Display load | `lcd_work_max_us` in `#TIMING` stays below 40,000, and the sensor's `late_max_us` stays 0 during and after the welcome |

H2-5 and H2-6 send only to UDP port 41883 on the LAN. They contain no credentials.

**User, step 2 (one message, about 10 minutes, a terminal prompts each step):**

1. **Welcome:** watch the welcome screen once after a RESET press, and film it if possible. Answer:
   did the bench draw, did the dot drop, did the arcs and the name appear, and did it then show the
   dashboard?
2. **Light (2 runs) and movement:** the retest commands from `RESUME.md`. They are unchanged: the light
   baseline must be at least 2 lux, and the board must be left still for 10 s first.
3. **DOWN:** the `SOUND` pill should change to an amber `MUTED` pill. The operator answers only what they saw.
4. **Recovery, 30 s:** press UP once during the outage, and write down what the LED did.
5. **Photos:** LED on and off; both LCD pages; the `MUTED` pill; the RGB matrix; the welcome screen.

**Agent:**

1. Repeat control and latency (A3).
2. Take the dashboard screenshots. They must show real data, acks, a sensor change, movement and
   an alert.
3. Start the 30-minute run on 1.1.0 with the board untouched. The user can be away.

**Cleanup:**

1. Create the `STOP` file to end the capture, and run the serial analysis on the P2-HW2 log.
2. Check that ingestion `pending` is 0, then run `workbench.ps1 stop`.
3. Remove the firewall rule (one administrator prompt).
4. Update the matrix, README, report and RESUME, and add the change list to `private/git_handoff.md`.

## Risks and how they are handled

- **The new image does not reach MQTT.** The board then shows `SEARCHING` on the LCD and in serial.
  Diagnose the cause from the serial log and the beacon status. Restoring 1.0.0 would need a new
  approval. A rollback image exists: `prepared_wm_d0b49d2a444b.*` and the full 1 MB backup.
- **The broadcast does not reach the board** (the router or Wi-Fi module filters broadcasts). The
  `#BROKER,source=beacon` line would be missing. DHCP, which also uses broadcast, already worked on
  this board, but that does not prove the module passes broadcasts to UDP port 41883. This is
  **untested on hardware**.
- **Another USB hub drop.** It is visible as a serial `# disconnected` line and a new boot ID. Count
  it as a deviation, never hide it.
