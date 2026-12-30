# Final integration review — firmware 1.1.0

Reviewed on 2026-12-03 and completed on 2026-12-04 (UTC+8). The prototype has substantial real-board evidence, but the
submission package still needs the actions in [submission_readiness.md](submission_readiness.md).
No new hardware run, upload, reset, network change, service start, remote repository or tag was
performed in this review. Firmware behavior remains the tested 1.1.0 implementation.

## Assignment and coverage

The restored `BCA182 - Project 2.pdf` in the student's Downloads has **8 physical pages**.
Pages 1–6 define the functions and deliverables, page 7 contains the 100-point rubric, and
page 8 contains implementation rules. Earlier documents called the available assignment seven
pages; this review uses the restored eight-page copy. The course PDF is excluded from Git.
The following is evidence coverage, not a predicted score.

| Rubric criterion | Weight | Independently reviewed coverage | Remaining limits |
|---|---:|---|---|
| Concept and architecture | 10 | Original workbench scenario, justified signals, data/control diagram, full fitted-component inventory and traceability | Exact AHT model cannot be read from available photos; no calibrated accuracy claim |
| Onboard peripheral integration | 20 | Sensor drivers, local keys/LEDs/buzzer/matrix/LCD, microphone level, RW007, IR echo, flash and RTC diagnostics; original and repeat sensor results checked | microSD has no card; no external IR remote; exclusions documented. Temperature, humidity, proximity, tilt and sound demonstrations are v1.0.0 evidence, not newly repeated v1.1.0 tests |
| STM32Cube/FreeRTOS design | 20 | Correct platform/framework, custom STM32F407 target/linker, CM4F port, six application tasks, queues, mailboxes, notifications, mutexes, checked init/read results and timing | H2-7 remains FAIL: 43.657 ms maximum LCD redraw against 40 ms. Sensor 50.0 Hz and 0 us reported lateness. Diagnostic counters are not an atomic whole-system snapshot |
| MQTT and remote control | 15 | Strict command parser, authentication/ACLs, ON/OFF, actual pin readback, local priority, replay/session limits, reconnect and signed broker discovery; 25/25 operator-assisted control checks | MQTT is plaintext; physical LED behavior specifically during the outage remains ambiguous. Pin readback alone cannot prove light emission |
| InfluxDB and Grafana | 15 | Validated timestamped ingestion, real/synthetic separation, field/unit mappings, 24 query panels, selectable range, visible limits/events, acknowledgments and commanded/actual state | Alert-firing screenshot absent. Page 5 allows a threshold/event indicator **or** alert: the saved limits/events satisfy that minimum. Live service integration was not rerun |
| Testing and reliability | 10 | 20 latency trials, 30.5-minute continuity, broker outage/recovery, failures and retests retained; host and Python checks rerun | Unexplained post-run MQTT keepalive timeout; router-outage recovery not retested in Project 2. Neither issue invalidates the bounded continuity run |
| Documentation and repository | 10 | Local conventional commits, exact requested identity, setup/configuration, source and evidence audits, attribution, revised report and evidence index | GitHub publication, member review and final visual packaging remain student actions; submission date is intentionally blank; no independent second-machine deployment claim |

## Implementation findings

The sensor task schedules motion every 20 ms, slow sensors every 100 ticks (2 s), live mailboxes
every 200 ms, and telemetry every 5 s. AHT reads require a successful trigger, calibration and
CRC; invalid/stale measurements become nulls. The motion detector uses hysteresis and a window
peak/event flag. Audio is reduced to a level without stored recordings. DMA buffers are static
SRAM objects; the FreeRTOS heap/stacks use CCM. Interrupt priorities and queue usage agree with
the documented task model. Fault recovery can delay the affected sensor task; this is not a
guarantee of zero lateness under injected hardware faults.

Only the network task calls lwIP/RW007; callbacks copy data and defer actions. Wi-Fi command
waits and MQTT setup have bounds. The control task owns outputs, validates queued commands and
acknowledges the read-back state. Broker authentication, least-privilege topic permissions and
separate test namespaces are implemented in the backend. Signed discovery authenticates an
address announcement, not the subsequent plaintext MQTT connection. The display's broker-address
string is copied without a mailbox and could transiently show mixed text during an address
change; it is not used by the command or connection logic. Multi-writer drop counters can
undercount, as already documented. No runtime firmware change was introduced without board validation.

The timer service task was missing from historical serial summaries because `analyse_serial`
matched only task names without spaces. The parser now accepts comma-delimited names, and a
regression proves a low-stack `Tmr Svc` fails the check. Reanalysis includes its **221 free words**.
All original JSON files remain unchanged. This is a test-tool fix, not a new firmware result.

## Saved hardware evidence checks

[final_review.public.json](../evidence/hardware/final_review.public.json) records the calculations
and source hashes. Public derivatives keep original pass flags and separate interpretive notes.

- Both latency tables recompute exactly: v1.0.0 **57.35 / 89.88 / 249.27 ms** and v1.1.0
  **56.81 / 80.44 / 255.12 ms**, each 20/20 successful. This is publish-to-ack time, not visual latency.
- Final v1.1.0 boot: 50.0 Hz; 0 us maximum reported lateness; minimum stack 149 words (idle),
  timer task 221 words; welcome 3,014 ms/75 frames; maximum redraw 43,657 us, **FAIL**.
- Whole P2-HW2 capture remains **FAIL** for multiple boots; the final segment passes. Whole
  P2-HW1 capture is now also analysed and fails multiple-boot and serial-disconnect checks.
  Whole-capture timing is mixed across boots and is not used to claim single-boot reliability.
- Saved v1.1.0 continuity result and its console transcript agree on 367 expected/received/stored,
  no missing/duplicate/invalid messages, unchanged health and 7.05 s maximum arrival interval.
  A separate serial window inferred from result-save time contains 366 contiguous messages and
  no key presses. The tool waits for database drainage before saving and does not record exact
  observer boundaries, so that approximate window cannot reproduce the precise 367-message
  membership. No database requery or fabricated raw observer trace is claimed.
- The saved first-telemetry comparison contains 10/10 matching messages and five fields each.
  The comparison record was verified; the original database query was not rerun.
- Third light/movement retest passes; zero-baseline attempts remain NOT VALID, the doubtful
  second light pass remains inconclusive for repeatability, and failed movement attempts remain
  recorded. Unattended control remains 24/25 before the separate operator-assisted 25/25 run.
- The existing `wm` ELF/BIN hashes still match prepared P2-HW2; its upload log says `Verified OK`.
  Hardware evidence, backups and raw photographs are hash-checked for preservation.

## Offline verification

The final 2026-12-04 run passed **11/11 offline checks**, including **210 Python tests** and
**2,764 core + 30 sensor-driver + 187 beacon + 278 UI C checks**, mock rejection
of the real namespace, Python tests, dashboard generator consistency, PowerShell parsing and
Cppcheck. The parser/privacy regression checks are included in the final Python result.
The first placeholder build failed because the sandbox denied PlatformIO's package lock; that
attempt is preserved. A retry with package-cache access built `wm_check` successfully with zero
warnings: FLASH 125,292 B, RAM 59,184 B including linker reservation, CCM 49,152 B.
The final clean retry is saved independently in
`evidence/offline/20261204T094326873157Z_final_review.json`: zero warnings, placeholder BIN
125,284 bytes, SHA-256 recorded there. The preceding size figures describe the earlier retry,
not a board measurement or a claim that ELF section totals equal BIN file length.
Provisioned `wm`/`wm_storage` were not rebuilt. Historical 138/138 synthetic end-to-end results
remain historical and were not presented as a fresh run.

The repeatable command is `.venv\Scripts\python tools\review_offline.py`. It creates a new
timestamped record and does not replace the old offline report. `tools/review_saved_evidence.py`
requires private originals and writes derivatives exclusively, refusing existing output files.

### Public-source reproduction

A fresh `git archive` of commit `d19e1c0` built successfully but its Python suite was
209/210: one test wrongly required the ignored real `consumed_P2-HW1.json`. The complete
failed attempt is preserved in `20261204T094820478659Z_public_source_reproduction.json`.
The test now creates both batch records in a temporary directory and checks that the old
record stays byte-identical and cannot be consumed twice. No real approval record was touched.

A second fresh export of `0c0170e`, containing no private credentials/configuration or
local hardware records, passed **11/11 checks and 210 Python tests**, including the clean
`wm_check` build with zero warnings. Its record is
`20261204T095043786067Z_public_source_reproduction.json`. Both exports used this laptop's
existing Python environment and cached toolchains; this is not a second-machine deployment,
service setup/download test, or a new hardware test. Hardware operations remain outside this review.

## Security, attribution and history

Real credentials remain only in ignored private settings and provisioned firmware. Candidate,
index and full reachable-history scans check actual private values, private keys/token patterns,
local profile paths, known hardware-session LAN addresses and forbidden file types/paths.
Images require visual inspection separately; the two approved dashboard captures contain only
PNG IHDR/IDAT/IEND chunks and no metadata. Raw board photographs with printed identifiers stay private.

The initial scan missed the new DHCP address because it was absent from stale private setup
settings. Two occurrences were removed from the newly created local history before delivery,
and historical objects were pruned. The scan now also collects actual addresses from private
hardware logs, compares whole IPv4 tokens, and includes re-included public hardware results.
No credential value is printed in audit diagnostics. These checks are not a software CVE audit.

Third-party license files remain intact. Sensor/LCD adaptations are now described accurately;
the AI-use disclosure stays in attribution, while commit metadata has no AI co-author trailers.
All import commits use real commit times and explicitly describe importing already integrated
files. Earlier development fixes were not reconstructed. Modules precede consumers where
practical, but partial imports are not claimed to build independently. Generated dashboard panels
and the shared UI/welcome implementation are kept coherent with their generators instead of
inventing temporary versions to inflate the history. See [git_history.md](git_history.md).
