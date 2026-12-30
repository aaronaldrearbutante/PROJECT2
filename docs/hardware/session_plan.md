# Hardware session plan: batch P2-HW1

**Status: APPROVED by the user on 2026-11-30, with conditions. The session tools have NOT
accessed the board.** On 2026-12-01 it was plugged in and powered before the inspection,
provisioning and firewall steps were done, so the session is paused until they are. The upload also requires passing pre-upload checks, a verified private backup, confirmed
sectors 0-4 and a recorded hash of the final image. If a result is unexpected, stop and do not
retry the step.
Allow about 90 minutes, including the 30-minute run.

## 1. What approval would allow

| # | Action | Effect | How to undo it |
|---|---|---|---|
| A | The **user** runs `workbench.ps1 provision` | Saves the Wi-Fi details in `include/wm_secrets.h` on this laptop | Delete the file |
| B | The **user** adds one firewall rule (section 2) | Devices on the home network can reach Mosquitto on TCP 1883 | Remove the rule (section 5) |
| C | `workbench.ps1 start -Lan` | Mosquitto also listens on the laptop's LAN address | `workbench.ps1 stop` |
| D | `probe_readonly.py --i-have-approval` | Connects to the debugger, reads the chip ID and backs up the **whole 1 MB flash**. It does not reset, halt, erase or write. Debug bits stay set until power-off | Power-cycle the board |
| E | **One upload** of the reviewed `wm` image | Erases and writes internal flash sectors 0-4 (128 KB) and resets the board. **This replaces the Project 1 firmware** | Restore the backup (separate approval) |
| F | The firmware runs | Joins Wi-Fi and resets the RW007 module, including during recovery. Uses the LEDs, matrix, buzzer, LCD and microphone level meter | Power off |
| G | The user presses RIGHT (self-test) | Reads the flash ID and SD card information, sends one IR test frame, and may start the RTC oscillator (a small change in the backup domain). Writes nothing to storage | The RTC change lasts until backup power is lost |
| H | The local broker is stopped for 30 s | Tests automatic recovery | Restarted automatically |

**Not included:** router or Wi-Fi changes, any other upload, external flash writes
(`wm_storage`), restoring Project 1, or any Git action.

## 2. Preparation (after approval; no firmware write)

1. First inspect the unpowered board and photograph its revision and AHT package marking.
   Confirm it is the same board used in Project 1. If the fitted sensor is AHT10 rather than
   the previously observed CRC-capable AHT2x, stop for a driver review before any upload.
   After this approved inspection, power the board through the **lower USB-C port (ST-LINK)**. Connect only one ST-LINK, and
   put the laptop on the same 2.4 GHz network that the board will use.
   **Result on 2026-12-01:** version HW V1.1. The user says it is the same board as in Project 1;
   the chip ID still has to be compared. U8 has no visible marking in the photo. Earlier readings
   show that it works with the CRC driver (inventory, note 1), so the AHT10 stop rule was not
   triggered. **Deviation:** in the front photo, the USB-DBG cable is connected and the power
   lights are on, so this inspection was not done unpowered. When checked afterwards, Windows
   showed no ST-LINK port. The photos were not repeated.
2. In your own terminal:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\workbench.ps1 provision
   ```

   Enter the laptop's **Wi-Fi** IPv4 address from `ipconfig`, not the Radmin VPN address
   (26.x.x.x). Never paste the Wi-Fi password into a chat. If the laptop's address changes
   later, provision and build again. Uploading that new image needs a new review.
3. Build the image and record exactly what will be uploaded:

   ```powershell
   & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e wm
   .venv\Scripts\python tools\build\prepare_image.py --batch P2-HW1 --env wm --max-sector 4
   ```

   Check that it is about 106 KB (a 55 KB image has **no Wi-Fi details**) and uses sectors 0-4.
   Review `prepared_P2-HW1.json`: full ELF/BIN SHA-256, load range and erase span must agree.
   Sectors 0-3 are 16 KB each and sector 4 is 64 KB: the affected erase range is
   **0x08000000-0x0801FFFF (128 KB)**. The final provisioned image, rather than the synthetic
   build, determines its exact load end. A larger image is outside this approval.
   **Don't run `workbench.ps1 test` after this:** it rebuilds the image, and the upload guard
   would then refuse it.
4. **Create the firewall rule before starting Mosquitto with `-Lan`.** In PowerShell as
   administrator, opened in the project folder:

   ```powershell
   $ip  = "<laptop Wi-Fi IPv4>"          # example: 192.168.77.104
   $net = "<home network>"               # example: 192.168.0.0/24
   $exe = (Get-ChildItem .tools\mosquitto -Recurse -Filter mosquitto.exe)[0].FullName
   $fwProfile = (Get-NetConnectionProfile -InterfaceAlias "Wi-Fi").NetworkCategory.ToString()
   New-NetFirewallRule -DisplayName "BCA182 P2 Mosquitto" -Direction Inbound -Action Allow `
     -Protocol TCP -LocalPort 1883 -LocalAddress $ip -RemoteAddress $net `
     -InterfaceAlias "Wi-Fi" -Profile $fwProfile -Program $exe
   ```

   Keep `.ToString()`. Without it, PowerShell passes the category as a number: *Public* becomes
   *Any*, and *Private* becomes *Domain*. Check that the rule shows the expected profile.
   **Result on 2026-12-01:** the earlier command had this mistake, so the rule was created with
   profile *Any*. The user noticed before any service was started. Its other limits were
   correct. With the user's approval, only its profile was changed, and a check confirmed *Public*.

   The rule allows only this program, port, adapter, laptop address and home network. If Windows
   still asks whether to allow Mosquitto, **stop before choosing**. Choosing *Cancel* can create
   a block rule that overrides this one, and *Allow* may give wider access than needed.
5. Start the services. All of them must be healthy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\workbench.ps1 start -Lan
   powershell -ExecutionPolicy Bypass -File .\workbench.ps1 status
   ```

## 3. Back up and upload

Use the normal (not administrator) PowerShell window in the project folder.
Before the probe, capture the existing Project 1 console for 20 seconds with
`serial_capture.py --auto --seconds 20 --out evidence/hardware/project1_identity.log`.
The operator must confirm the expected Project 1 firmware identity from its `#ID`/boot
diagnostics and the prior Project 1 record. **Expected: PCM R2 (ELF `b69914bd...`, build
`Nov 26 2026 18:40:55`), a Project 1 microphone diagnostic uploaded on 2026-11-26.** The backup
will hold this build, not the finished baby monitor (HW-04, `63b2be03...`), which is stored
privately in Project 1. Until the upload, do not press the board's keys: LEFT + UP starts
microphone recording in PCM R2. Missing or unexpected identity means STOP;
MCU model and flash size alone do not identify the installed application. Do not reset
just to obtain a boot message. This log is private and must not be pasted unreviewed.
`$py` is the project Python, which includes the serial library:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py tools\hw\probe_readonly.py --i-have-approval     # stop unless every line says PASS
```

Inspect only the probe metadata: MCU ID, 96-bit UID, plausible vector table, full backup
size (1,048,576 bytes) and SHA-256. Keep the same board and ST-LINK connected until upload;
compare the UID with previous board records if available. The probe does not establish
Project 1's application identity by itself. The upload guard rechecks the private backup
file's size and SHA-256 immediately before upload. Never open, decode, attach or publish
the backup; it can contain credentials. `evidence/hardware/images/` is always excluded
from publication, including filenames ending in `.public.json`.

In a **second** terminal, start the serial log **before** the upload so it includes the
start-up messages. Leave it running until the end of section 4:

```powershell
.venv\Scripts\python tools\hw\serial_capture.py --auto --seconds 7200 `
  --stop-file evidence\hardware\STOP --out evidence\hardware\p2_hw1_serial.log
```

Within 20 minutes of the PASS, in the first terminal:

```powershell
try {
  $env:WM_APPROVED_BATCH = "P2-HW1"
  & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e wm -t upload 2>&1 |
    Tee-Object evidence\hardware\p2_hw1_upload.log
  if ($LASTEXITCODE -ne 0) { throw "Upload failed: stop; do not retry." }
} finally {
  Remove-Item Env:WM_APPROVED_BATCH -ErrorAction SilentlyContinue
}
```

The guard consumes the batch before invoking the uploader, even if that attempt fails.
Never delete `consumed_P2-HW1.json` to retry. A second attempt needs a new review and explicit
approval. `program`, `erase` and `uploadfs` are always refused; do not use `pio debug` or
invoke OpenOCD directly to bypass the reviewed upload.

**Continue only if** the log shows `#BOOT,fw=wm-monitor`, `#SENS` with `icm=1`, `ap3216c=1` and
`aht=1`, `#LCD,present=1`, and `#MQTT,ready`. Also check that the yellow LED is off.

**Stop if you see:** `UPLOAD REFUSED`, a verification error, `#FATAL`, repeated `#BOOT` lines,
`#NET,not_provisioned`, no `#MQTT,ready` within 2 minutes, any smell or heat, or a buzzer that
stays on (unplug the board). If a sensor shows `0`, record it before deciding what to do.
`#MQTT,connect_failed,code=5` (or `4`) means the login was refused. Other failures before
`#MQTT,ready` usually point to the laptop's address, the firewall rule or Wi-Fi.

## 4. Tests

Keep Grafana's **Workbench Monitor** dashboard open. `workbench.ps1 password` shows its
password in your own terminal.

| # | Command or action | Evidence |
|---|---|---|
| 1 | `& $py tools\hw\verify_device.py sensors --i-have-approval`, then answer its questions | Sensor changes (light and proximity twice), keys, LEDs, buzzer, matrix and LCD |
| 2 | Press RIGHT, with a white card 2-5 cm above the IR LED and receiver | `#DIAG` lines for flash, SD, IR, codec and RTC |
| 3 | `& $py tools\hw\verify_device.py control --i-have-approval` (press UP when asked) | Valid/malformed/duplicate commands, anonymous and wrong-password refusal, read-only user's valid ON rejected by ACL, acks and priority |
| 4 | `& $py tools\hw\verify_device.py latency --trials 20 --i-have-approval` | Minimum, median and maximum command time |
| 5 | `& $py tools\hw\verify_device.py recovery --seconds 30 --i-have-approval`; press UP during the outage and record the visible LED change | Recovery without a reset or new upload; local response must also be observed in the serial log |
| 6 | `& $py tools\hw\verify_device.py continuity --i-have-approval`. Leave the board alone for 30.5 minutes | Expected, received and stored messages, gaps, resets and faults |
| 7 | Stop the serial log: `New-Item evidence\hardware\STOP`. Then run `& $py tools\hw\verify_device.py serial evidence\hardware\p2_hw1_serial.log` | Tasks, stack use, timing, errors and resets |

**Photos and screenshots:** the board and each module; the AHT part's marking; LED on and off;
both LCD pages; the matrix; the build and upload output; the serial log; telemetry and acks
from `workbench.ps1 command watch`; an InfluxDB query result; and each dashboard section,
including a sensor change, a movement event, commanded ON with actual OFF, and an alert. Check
that no password, Wi-Fi name or private path is visible.

Do not delete or repeat a failed test to hide it. Record every attempt. If a test is repeated
after a fix, keep both results.

At a 5-second telemetry period, 30 minutes gives about **360 messages**, and the planned
30.5 minutes gives about **366**. Phase at the observation boundaries permits one message
of tolerance. Report sequence-based gaps and the independent elapsed-time estimate, so
losses at either end are not hidden. The project acceptance threshold is at most 1% loss
(plus one boundary message for the clock estimate), exact storage of every received unique
message, no reboot, no observer disconnect, no invalid sensor readings or device faults,
and no malformed device messages. The assignment itself specifies measurement and reporting;
the 1% limit is this project's chosen target, not a claimed instructor requirement.

Latency is client publish-call to correlated acknowledgment receipt, including both network
directions and device processing. It is not direct optical LED latency. All 20 attempts
remain in the evidence; failed attempts are never replaced. Observe the LED separately.
Serial analysis measures sensor Hz from firmware timestamps and loop counts; review timing
extremes, log/queue drops and per-task stack minima as well as the overall pass flag.

## 5. Finish

1. Run `workbench.ps1 status`; wait until ingestion `pending` is 0 and the final telemetry
   is visible in InfluxDB. Then run `workbench.ps1 stop`. The board may stay on: it keeps sensing and tries to reconnect.
2. As administrator: `Remove-NetFirewallRule -DisplayName "BCA182 P2 Mosquitto"`.
3. Fill in the observed results in `docs/verification_matrix.md`, the report and `RESUME.md`.
4. Review each result for private data before renaming it to `*.public.json`.
   **Never publish** `evidence/hardware/images/`: it contains passwords.

**To restore the previous firmware (needs separate approval):** check that the backup's SHA-256
matches `preflight_latest.json`. Then use OpenOCD to write that 1 MB file to `0x08000000` and
verify it. This erases the entire internal flash first. Don't rebuild Project 1: the
backup is the exact image that was installed.
