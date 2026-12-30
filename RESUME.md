# RESUME: project status

## Final local integration review — completed 2026-12-04

Local Git history is now created using the requested identity; no remote, push or tag.
Read `docs/final_integration_review.md`, `docs/submission_readiness.md`,
`docs/publication_evidence.md` and `docs/git_history.md` for the current outcome.
The final offline run passed 11/11 checks and 210 Python tests, with zero build warnings.
Fresh public-source reproduction also passed 11/11 and 210/210 without private configuration;
the first export's genuine test dependency failure and its fix remain in history and evidence.
The restored assignment has 8 PDF pages. Hardware evidence and the provisioned image are
preserved; the serial-analysis tool now includes the timer service task. The historical
notes below describe their original dates and can contain superseded next steps.

---

Last updated: **2026-12-03, 19:25** (P2-HW2 complete; cleanup done)

## Hardware status recorded on 2026-12-03

**2026-12-03: P2-HW2 COMPLETE. Firmware 1.1.0 runs on the board, and every board check passed
except the LCD redraw-time target (H2-7).**

| Result on firmware 1.1.0 | Evidence (private, `evidence/hardware/`) |
|---|---|
| Upload `Verified OK`, once; backup = tested P2-HW1 image; same chip | `p2_hw2_upload.log`, `p2_hw2_backup_check.json`, `consumed_P2-HW2.json` |
| H2-1 to H2-6 PASS: boot, welcome 3,014 ms / 75 frames, discovery of the new address, 10 of 10 telemetry matches, wrong key rejected, older announcement ignored | serial log, `p2_hw2_first_telemetry_match.json`, `p2_hw2_probe_sent.json` |
| **H2-7 FAIL against its 40 ms target:** LCD redraw max 42.0–43.7 ms; sensor `late_max_us` 0 throughout | `p2_hw2_serial_final_boot.json` |
| **30.5-minute run PASS:** 367 of 367 received and stored, 0 missing/duplicates/resets/faults; longest interval 7.05 s; board untouched; health unchanged | `20261203T110157Z_continuity.json` |
| **Latency 20 of 20:** 56.81 / 80.44 / 255.12 ms (publish to ack of actual state) | `20261203T101634Z_latency.json` |
| **Control 25 of 25** (with the operator; 24 of 25 when run unattended) | `20261203T103050Z_control.json` |
| **Recovery PASS:** 4.4 s; same boot; unsent counted; command works | `20261203T101253Z_recovery.json` |
| **Light 2 of 2 and movement PASS** on the third attempt (5.8→0.0 lux, 5.75→0.0 lux; still baseline, then 2.80 g / 444 °/s). The earlier attempts are kept: NOT VALID or tool-timing FAIL | `20261203T111909Z_sensors_retest.json` (+ two earlier retest files) |
| **DOWN → `MUTED` seen (B8 resolved)** | `20261203T101200Z_sensors_retest.json` |
| Self-test run three times: flash, IR echo, codec and RTC PASS; microSD NO_CARD | serial log 19:11–19:13 |
| Serial, whole log: everything PASS except "one boot ID" (4 boots, all explained). Final boot `f96d26d2` alone: **all PASS**, 50.0 Hz, 0 µs late, minimum free stack 149 words, **0 serial disconnects all session (USB dock)** | `20261203T112045Z_serial.json`, `p2_hw2_serial_final_boot.json` |
| Dashboard screenshots with real data: acks, sensor changes, movement, commanded vs actual | `p2_hw2_dashboard_real_2h.png`, `p2_hw2_dashboard_real_15m.png`, `p2_hw2_dashboard_real_final_retest.png`. No alert firing is recorded in them |
| Photos: overview (LED ON, MUTED, warnings as words), system page, RGB matrix during the self-test (green, blue, and a third photo filed as "cyan" that is most likely the white step looking bluish on camera; the firmware shows red, green, blue, white), 1.0.0 screen before the upload | `private/photos/20261203_*` (**hide the RW007 label and the LAN address before publishing**) |

**Events, recorded but not hidden:**
- One MQTT drop at 19:09:34, after the 30-minute run. The broker reported a keepalive timeout; Wi-Fi stayed joined, the board reconnected in about 8 s, and 2 messages were unsent. The same pattern as on 1 Dec; the cause is not determined.
- RESET was pressed twice, and UP three times during the recovery test.
- The user's own observation of the LED during the outage was given only as "verified with my own eyes".

**Cleanup done:** serial capture stopped (SHA-256 `60c9eb26…`), ingestion `pending` 0, all services stopped, broker and beacon logs copied, and the firewall rule **removed**. Wi-Fi is still automatic (DHCP). The board stays on with 1.1.0.

**Session details (in time order):**

- **A1:** the firewall rule's local address is now Any; nothing else changed (`p2_hw2_firewall.log`).
- **Dock:** the board is on the USB dock (the user's laptop ports are unreliable). Over 5 minutes before the upload: no serial disconnect, one boot ID and no Windows USB events. No disconnect since then either.
- **Preflight:** PASS. The 1 MB backup starts with exactly the P2-HW1 BIN, and the chip UID is the same as on 1 Dec (`p2_hw2_backup_check.json`).
- **Upload:** ONE upload at 17:58, `Verified OK`, ELF `eec4b82e…` (`p2_hw2_upload.log`). P2-HW2 is now consumed.
- **Boot and discovery:**
  - H2-1 PASS: 1.1.0, boot `45559baa`.
  - H2-2 PASS: welcome 3,014 ms, 75 frames.
  - H2-3 PASS: the board accepted the signed announcement for `.103`, and MQTT was ready 3.8 s after the Wi-Fi join.
  - H2-4 PASS: 10 of 10 messages match between serial and InfluxDB.
  - H2-5 PASS: a wrong key is rejected.
  - H2-6 PASS: an older announcement is ignored. The probes named an unused port (1884), so wrongly accepting them would have been visible.
  - **H2-7 FAIL against its own 40 ms target:** `lcd_work_max_us` 42,022, while the sensor's `late_max_us` stayed 0. It is recorded; no further upload.
- **User batch 1** (`20261203T101200Z_sensors_retest.json`, `20261203T101253Z_recovery.json`):
  - DOWN `SOUND`→`MUTED`: **yes**, so B8 is resolved on 1.1.0.
  - Recovery **PASS**: 4.4 s; UP was pressed three times during the outage. The user said they checked the LED "with my own eyes", without saying what it did.
  - Light: both runs had 0 lux baselines, so they are NOT VALID.
  - Movement: the baseline was not still.
  - RESET was pressed twice (boots `6feefc6d` and `f96d26d2`), and both welcomes took 3,014 ms.
- **A3:** latency **PASS, 20 of 20: 56.81 / 80.44 / 255.12 ms**. Control first ran 24 of 25 unattended (the button-override check needs the operator), then **PASS 25 of 25** with the operator (`20261203T103050Z_control.json`).
- **Retest 2** (`20261203T103026Z_sensors_retest.json`):
  - Light run 1 NOT VALID: the torch went off 9 s into the baseline.
  - Light run 2 **PASS** by the rule (22,937 → 0.7 lux), but the fall began about 6 s before the timed cover.
  - Movement FAIL by the tool: the stored data show the board **was still** from 18:28:57 to 18:30:02 (UTC+8). The start check had passed before the message reporting the 18:28:45 movement arrived.
  - **Tool fixes (no firmware change):** the steps now start only after steady light or a still board, and only telemetry that arrives at least 5.5 s after Enter counts.
- **Reset reason, correction:** the user's genuine power-on today (boot `ec825af6`) also reported `reset=reset-pin`. So `reset-pin` **does not show** that the 1 Dec restarts happened without a power loss.
- **Photos:** none at first (the user checked the board by eye). Five 1.1.0 photos were saved later in the session (see the table above).

**Earlier on 2026-12-03: board tests were blocked, and firmware 1.1.0 was prepared, waiting for approval.**

- **What blocks the tests:** the laptop restarted on 2026-12-02, and DHCP gave it `.103`. Firmware 1.0.0
  connects only to `.102`, which another device now uses (it answered a ping). The user has no router
  access. The approved script that would have set `.102` stopped itself, so nothing changed
  (`evidence/hardware/p2_hw1_static_ip.log`).
- **Investigation:** `evidence/hardware/p2_hw1_reset_mqtt_investigation.md` used existing evidence
  only. Each restart on 1 Dec happened together with a USB disconnect, and a USB hub dropped at 20:13
  and 21:49. The MQTT drops from 21:41 to 21:46 were lost packets while the board, broker and laptop
  stayed up. Neither cause is proven.
- **Offline work done (user request, 2026-12-03):**
  - Signed broker discovery (`docs/design/broker_discovery.md`).
  - New LCD design with a 3 s welcome screen (`docs/design/visual_identity.md` and `lcd_*_SIMULATED.png`).
  - Restyled Grafana (`docs/design/grafana_notes.md`).
  - Regression tests for all three.
  - **The full offline suite passes 18 of 18** (`evidence/offline/offline_checks.json`; the earlier
    result is in `evidence/offline/archive/`).
- **The P2-HW2 image is prepared, NOT uploaded:** ELF `eec4b82e…`, sectors 0–4.
  `docs/hardware/p2_hw2_plan.md` lists the approvals needed: **A1**, the firewall rule's local address
  set to Any; **A2**, one upload; and A3, recommended repeats.
- **Preserved:**
  - The tested P2-HW1 image (`evidence/hardware/images/prepared_wm_d0b49d2a444b.*`) and the 1 MB backup.
  - All evidence from 1 Dec, unchanged.
  - The source as it was before today: `private/snapshots/source_20261203_pre_ui_broker.zip`, with a
    hash manifest.
  - The private settings file of 1.0.0: `private/snapshots/wm_secrets_P2-HW1_tested.h`.
  - `include/wm_secrets.h` now uses `WM_MQTT_HOST "auto"` and a beacon key. Its Wi-Fi lines are byte for
    byte unchanged.
- **Services:** all stopped. The firewall rule is still in place, unchanged and enabled; it is removed
  at final cleanup. **Don't run `workbench.ps1 test`:** it rebuilds the firmware, which changes the
  ELF, so the P2-HW2 record would no longer match.

**The offline implementation is complete, and Project 2 has been running on the board since
2026-12-01.** It replaced PCM R2 with the one approved upload. The older notes below are in date order.
Project 1 was only read. No Git operations were done during this review, and Project 2 is not a Git
repository yet.

**Review verdict: READY for the proposed P2-HW1 hardware session after explicit approval and
its pre-upload checks.** See `docs/codex_review.md` for findings, corrections and remaining
hardware uncertainties.

**P2-HW1 was approved by the user on 2026-11-30, with conditions. It is waiting for the user's
first steps.** On 2026-12-01 the board was plugged in and powered (USB serial port COM3) before
the unpowered inspection. At that check there were no photos, Wi-Fi details or firewall rule. The
U8 marking, whether it is the same board, and approval to replace PCM R2 were still unanswered.
The session tools have not opened the serial port or debugger. Checks done before it was
plugged in:

- The laptop is on 2.4 GHz Wi-Fi, all services are stopped, and their ports are free.
- OpenOCD and the serial library are installed, and no ST-LINK is connected. Without approval or
  Wi-Fi details, the tools refuse to continue. The one approved upload is unused.
- Windows allows local firewall rules on every profile. No existing Mosquitto rule matches
  Project 2's copy, and the temporary rule has not been added.
- **Expected installed firmware: PCM R2 (`b69914bd`)**, a Project 1 microphone diagnostic.
  Project 1's own upload log ends with HW-04, but its status notes and the upload log of 26
  November both name PCM R2. The backup will therefore hold PCM R2, not the finished baby
  monitor. Details, including the recorded chip ID, are in the private file
  `evidence/hardware/expected_identity.json`.

**Rechecked on 2026-12-01 at about 18:00 (UTC+8), with no ST-LINK connected.** The laptop was still
on 2.4 GHz WPA2 Wi-Fi with the same address, and its DHCP lease runs until 2026-12-02 11:46. The
services were stopped and their ports free. Photos, Wi-Fi details and the firewall rule were still
missing. Sleep was set to never, and the laptop was on mains power.

`upload_guard.py` and `prepare_image.py` were saved about a minute after the last recorded offline
run, so they were tested again. All 165 Python tests passed. With the dummy image, the guard
refused both disallowed uploads and allowed only the harmless echo. This was a targeted check, so
it did not rerun the full suite or replace its evidence. The one approved upload is still unused.

**Later on 2026-12-01:** the photos were received and saved in `private/photos/`. They show HW V1.1
and a CR1220 battery. U8's marking is not visible. Earlier CRC-checked readings show that it works
with the driver, but its exact model is unconfirmed (inventory, note 1). The user says it is the
same board as in Project 1; the chip ID has not been compared yet. The front photo was taken with
the power on, a deviation recorded in the session plan. The user has not yet approved replacing PCM R2.

**Setup before connecting the board (2026-12-01, about 18:15 UTC+8) is complete:**

- Wi-Fi details were provisioned. The firewall rule was first created with profile *Any* because
  of a mistake in the planned command. The user noticed before any service started. Only the
  profile was changed, and it was then confirmed as *Public* (session plan, preparation step 4).
- **Final `wm` image built and pinned:** 0 warnings, BIN 106,316 B, load range
  `0x08000000-0x08019F4B`, sectors 0-4. ELF SHA-256
  `d0b49d2a444b9a95f847c42050494677f4c0d71a423aa7fae17f624bb429f3af`, BIN SHA-256
  `49f95237d7a15640e4bddd97944daf80f4708d5e2899a81d983a545970ffe607`. A separate check
  confirmed the hashes, the private copies, and that the image has the provisioned values and not
  the placeholder passwords. **Don't run `workbench.ps1 test` or rebuild `wm`.**
- All four services are healthy. Mosquitto listens on `127.0.0.1` and the laptop's Wi-Fi address.
  InfluxDB and Grafana listen only on `127.0.0.1`. No Block rule names Project 2's Mosquitto.
- With the Wi-Fi details present, the secret scan first failed. A value-free check found only
  chance matches of the short Wi-Fi name in unmodified `lib/` code. No passwords, private keys or
  user paths matched. The test now skips short Wi-Fi names only in `lib/`, and its failure message
  no longer shows any part of a match. All 166 Python tests pass, including a new one for this rule.

**Upload done (2026-12-01 18:24:55 UTC+8). The one approved upload is USED. Project 2 is now
running on the board.** Before it, the serial identity matched PCM R2, every probe check passed,
the chip ID matched the Project 1 records, and the 1 MB backup (SHA-256 `ffa96bce...8b8c`) was
found to begin with the exact PCM R2 image. The user then replied: "YES, replace PCM R2 with
Project 2". Result: `Verified OK`. Any other upload, or restoring PCM R2, needs new approval.

**First results from the real board** (boot ID `a51afd38`, with one boot message and no `#FATAL`
when checked): `#SENS` shows `icm=1, ap3216c=1, aht=1`. The LCD ID is `81b3`. Wi-Fi joined
4.3 s after startup, and MQTT was ready about 0.1 s later. The first 14 telemetry messages were
in both the serial log and InfluxDB, and the six values compared in each one matched. A live
Grafana query returned the newest one. Evidence (private): `*_first_telemetry_match.json`,
`dashboard_real_first_telemetry.png`, `p2_hw1_upload.log` and `p2_hw1_serial.log`.

**Guided tests, 18:38-19:02 (UTC+8). These results are from the real board. Files are private, in
`evidence/hardware/`:**

| Test | Result |
|---|---|
| Sensors (`20261201T110058Z_sensors.json`) | **Overall FAIL; the file is kept unchanged.** Passed: temperature, humidity, light run 2, both proximity runs, orientation and microphone. **Not valid:** light run 1. The tool marked it PASS, but its baseline was 0 lux. **FAIL:** movement. The movement was detected (event 12, 1.87 g and 483 dps peaks), but the earlier baseline was not still: stored data shows event 11 at 18:52:40. **Unresolved:** the user answered *no* to "DOWN changes Mute on the LCD". The serial log shows four DOWN presses, and each one switched mute. The LCD code redraws that line every 0.5 s |
| Control (`20261201T110118Z_control.json`) | **25 of 25 passed:** the button override, later remote command, 12 invalid commands, one duplicate and the security checks. Afterwards, the user was asked whether the LED went ON, OFF, ON, then OFF after UP, then ON. Answer: "Yes, the remote LED control sequence worked" (`*_operator_statements.json`) |
| Latency (`20261201T110133Z_latency.json`) | **20 of 20: 57.35 / 89.88 / 249.27 ms** (min / median / max), recalculated from the saved trials |
| Recovery (`20261201T110227Z_recovery.json`) | **PASS.** After the 30 s outage, the first telemetry arrived 3.9 s after the broker restarted. Same boot ID, new session and 6 messages counted as unsent. The test command also worked. During the outage, UP was pressed twice, and the pin went ON, then OFF. **The LED observation during the outage is unconfirmed.** The user saw UP turn the LED on and off but is not sure when, and UP was also pressed four times at 19:09-19:10. The log shows that the pin changed during the outage. Seeing the LED change needs a short repeat with the retests, and both recovery results must be kept |
| Self-test (serial log) | Run twice. Both times: flash, IR echo, codec and RTC PASS, and microSD `NO_CARD` |

**30.5-minute run (B19): PASS on the real board** (`20261201T113342Z_continuity.json`, 1,830.7 s).
All 367 messages expected by sequence number were received and stored. None were missing or
duplicated. There were no resets, MQTT client disconnections, invalid readings, device faults or
malformed messages, and every health counter in the result stayed the same. A separate check,
starting about 5 s earlier, found the same 368 sequence numbers in the serial log and InfluxDB,
with no temperature mismatches. The time between arrivals was at most 11.02 s (sequence 617 to
618). The device uptime steps were exactly 5,000 ms, and the serial log shows 618 on time, so the
delay came after that log entry; its cause was not found. **Deviation:** the board was not left
alone. UP was pressed six times (four at 19:09-19:10 and two at 19:13), and movement was detected
at 19:06 and 19:19 (events 17 and 18). The planned pass rules do not cover key presses or movement
and were not changed. During the run, the light
check in `verify_device.py` was corrected: the baseline must now be at least 2 lux. `--only` was
added to save selected retests separately as `sensors_retest`. Two tests were added, and the
related tests passed. After the run, all 168 Python tests passed. The firmware did not change.

**Next:** ask the user to repeat light, movement, DOWN and the 30 s
recovery test (watching the LED when UP is pressed), and to take the photos. Run the serial analysis and fill in Part B. **Still to do at the end:** stop the services and remove the firewall rule.

**Paused on 2026-12-01 at about 22:11 (UTC+8).** The user said they would turn the board off for
now and continue later. No retest results or new photos had been saved. The board was still sending
data at the last check. The services and the firewall rule were left in place for the restart.

- **First serial capture closed:** `p2_hw1_serial.log` ended through the stop file (SHA-256
  `7d67ef3a7797eb0fd04b88960aa6f02edd50f6c661b6c8391c47052d752ed61a`). **Do not append to it.**
  Before the retests, start a new capture with a different file name (the capture tool removes
  the old `STOP` file itself).
- **Restarts after the 30.5-minute run**, at about 19:48, 20:13 and 21:49. The broker log shows that
  at 20:13 there were **at least three boots**, and the serial log caught only the last one. Each came with a
  USB serial disconnect. Boot IDs: `a51afd38` (the upload, all saved tests and B19), then
  `1639a7a5`, `0970843c` and `4404cdcd`. The three later boots report `reset=reset-pin`, and no
  `#FATAL` line was captured. `fault.c` checks the watchdog, software, power-on and brown-out
  flags before the reset-pin flag, so none of those flags was set. The cause is **not known**: the
  user has not said whether the cable or RESET was touched. Output during the USB gaps was not captured.
- **MQTT drops from about 21:40 to 21:46** (boot `0970843c`; the first missed PUBACK was at about 21:40, and the first logged drop at 21:41): 4 drops and 10 failed connection attempts,
  with 31 messages counted as unsent and 28 failed publishes. Those two counters can describe
  different stages, so **do not add them together**. The board recovered without a restart and was
  ready again at 21:45:46. Its Wi-Fi counters showed no disconnects or RW007 resets. The broker log
  recorded "exceeded timeout" twice and "connection closed by client" twice before the available
  text ended. The **cause is not known**. By the pause, the ingestion gap count had risen from 7
  (after the recovery test) to 59. That total was not matched to individual events.
  A partial private copy of the broker log is in `p2_hw1_mosquitto_partial_20261201T1412Z.log`.
- **Effect on results:** B19 ended before the first of these restarts, so its result is unchanged.
  The restarts and MQTT drops must still be reported. On the whole log, the planned serial check
  fails "capture without a serial disconnect", and "one boot id" is also expected to fail. Any
  analysis of boot `a51afd38` alone must be labelled that way and list the later restarts.
- **To continue:** check the laptop's address (the lease ends 2026-12-02 11:46) and
  `workbench.ps1 status`, start the new capture, have the user power the board, and check the new
  boot ID and telemetry. Then give the user the retest steps. Turning the board off and on does not need an
  upload. **The P2-HW1 upload is already used.**

Before publishing the photos, hide the RW007 label (its printed IDs and QR code). Check the
back-of-board QR code too.

| Area | Status |
|---|---|
| Firmware (6 FreeRTOS tasks, all sensors, control, LCD, Wi-Fi, MQTT) | Builds with 0 warnings. **Not run on the STM32** |
| Backend (Mosquitto 2.1.4, InfluxDB 2.10.1, Grafana 12.4.16, ingestion, command client) | Works on this laptop |
| Offline checks | **16 of 16 passed**, none skipped (2,764 + 30 C checks and 165 Python tests) |
| Synthetic end-to-end test | **138 of 138 passed** with a mock device |
| Dashboard | Checked visually with synthetic data. Display problems were found and fixed |
| Board tests (B1-B19) | **In progress.** Upload and first telemetry done. Part B of the matrix has not been filled in yet |

The synthetic command time (11.85 / 15.68 / 17.11 ms, min / median / max) was measured on one
laptop, without Wi-Fi or the board. **Don't use it as the project's required result.**

## Evidence

| File | Content |
|---|---|
| `evidence/offline/offline_checks.json` | Tests, builds, sizes, hashes and upload guard |
| `evidence/offline/e2e_synthetic.json` | All 138 end-to-end checks |
| `evidence/offline/dashboard_synthetic.png` | Dashboard with synthetic data |
| `docs/verification_matrix.md` | Results, problems fixed, and pending board tests |
| `docs/codex_review.md` | Independent review and complete correction list |
| `evidence/offline/pre_codex_review/` | Preserved original milestone evidence |
| `evidence/offline/codex_artifacts.json` | Synthetic ELF inspection and stopped-service evidence |

## Main decisions

- **MQTT:** lwIP 2.2.1's own MQTT client, used only by the network task. It fits Project 1's
  `NO_SYS` network design.
- **Old commands:** rejected using a connection token, a time limit based on the board's uptime,
  and a list of recent IDs. lwIP doesn't report whether a message was retained.
- **Control:** one queue and one task. The last valid action wins, and acks use the state read
  back from the pin. The indicator is OFF at start-up.
- **Timestamps:** UTC on arrival. `seq`, uptime and boot ID reveal gaps and resets. Telemetry
  is not stored while the board is offline.
- **Real and synthetic data:** separate topics, users, buckets, tags and dashboards, enforced by
  the broker's access list and by ingestion.
- **Local services:** run without an installer, after their SHA-256 hashes are checked. They
  can only be reached from this laptop unless Mosquitto is started with `-Lan`.

## Known limitations

1. **AHT10 or AHT2x:** earlier work found an AHT2x-type sensor. A real AHT10 is not supported
   by this CRC driver. Confirm the part before the one intended upload.
2. **MQTT is not encrypted.** Use it only on a trusted home network with a harmless output.
3. Task stack sizes are estimates, and most condition limits are design choices. Both need to be
   checked on the board.
4. `wm` is only 55 KB without Wi-Fi details. With them, expect about 106 KB, like `wm_check`.
5. There is no watchdog. A fatal error stops the board and turns on the red LED. A failed
   microphone codec is not tried again until a restart.
6. Sequence gaps are the reliable count of missing telemetry. `telemetry_unsent` can be lower.
   The two queue-drop counters may also be slightly low.
7. `workbench.ps1 stop` loses points still waiting for InfluxDB. Check that `pending` is 0 in
   `workbench.ps1 status` first.
8. Recovery from a Wi-Fi router outage is not in the board-test plan (B18 tests the broker).
9. Nobody else has followed the README from the beginning on another laptop.

## Next actions

1. **User decides on A1 and A2** (`docs/hardware/p2_hw2_plan.md`). Without A2, firmware 1.0.0 stays, the
   retests are recorded as blocked, and the report describes that limitation.
2. **With approval:** follow that plan. Plug the board directly into the laptop, not through the hub.
   Back up first, then do the one upload, then the automatic checks H2-1 to H2-7. Then the
   user's single batch: welcome, light, movement, DOWN, recovery and photos. Then control, latency and
   screenshots, the 30-minute run on 1.1.0, and cleanup.
3. **Codex, with approval:** follow `private/git_handoff.md`. It suggests small commits, including the
   2026-12-03 items. Repeat the secret check. Use real dates and no AI co-author trailers. Claude does
   no Git work.
4. **Student:** personal details; review the AI-assisted work, including the design and the discovery
   protocol, so you can explain it; the final report.

## Quick reference

```powershell
powershell -ExecutionPolicy Bypass -File .\workbench.ps1 start    # also: status, stop, test, smoke
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e wm_check
```

`prepared_P2-HW2.json` records the image. **Don't run `test` after that:** it rebuilds the firmware, so
the upload guard would refuse the upload. If the source changes, rebuild, run the suite, then
prepare again (`tools/build/prepare_image.py --batch P2-HW2 --env wm`).
