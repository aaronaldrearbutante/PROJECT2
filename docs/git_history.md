# Local Git history and audit

The December 4 integration handoff contains **120 meaningful local commits**: 96 imports of existing
integrated files, followed by 24 real review fixes, verification/evidence records and
documentation changes (including this catalog). They use actual commit timestamps.
This is an import and final-review history, not a reconstructed development timeline.

The ordered catalog below records that 120-commit milestone. Later publication preparation
adds the reviewed December 6 final PDF and December 5 demonstration captures; use `git log`
for subsequent commit hashes. Those later additions do not rewrite the earlier history.

Each import commit explicitly says earlier fixes are already included. Dependencies precede
consumers where practical, but intermediate imports are not claimed to build independently.
Shared generated dashboards and the coupled UI/welcome code remain coherent rather than
being split into invented earlier versions. No empty commits or AI co-author trailers were used.

Author **and** committer: `pauul14 <148431467+pauul14@users.noreply.github.com>`.
No remote, push, repository visibility change, collaborator, release tag, board operation,
network configuration change or Project 1 edit was performed in this review.

## Categories

| Category | Commits |
|---|---:|
| Backend, services and Grafana | 9 |
| Board drivers, signal logic and cryptography | 23 |
| Documentation and reviewed visuals | 26 |
| FreeRTOS application, networking and UI | 15 |
| Repository, build and dependencies | 10 |
| Safety, evidence and publication tooling | 5 |
| Tests, evidence and reproduction | 29 |
| Verified review fixes | 3 |
| **Total** | **120** |

## Verification and audit scope

The final workspace and a fresh public-source export each passed 11/11 offline checks,
including 3,259 C assertions, 210 Python tests and a clean synthetic firmware build with
zero warnings. The first export genuinely failed one test that required a private local
record; the failed result, fixture fix and successful retry have separate commits below.
The export uses cached dependencies on this laptop and does not establish a second-machine
deployment or rerun historical live-service/hardware tests.

The committed `evidence/offline/20261204_final_preservation_audit.json` records identity,
timestamp/subject/metadata checks, Git object integrity, unchanged original evidence and
the tested provisioned image. Its explicit audited HEAD predates the audit-record and
catalog commits. The publication scanner checks candidate files, index, every reachable
blob and every historical tree using the actual local secrets; the recorded privacy scan
identifies its own commit count. Both checks are rerun after the catalog is committed.
The final rerun is retained privately so recording it does not recursively create a new
unaudited audit commit. Timestamp checks cannot independently prove wall-clock provenance;
the commit commands removed date overrides and used the current clock.

Raw private photos/logs, credentials/configuration, identifying physical QR labels, firmware
and backups, build artifacts, course PDFs and agent-specific configuration remain excluded.
Two visually reviewed dashboard copies and labelled numerical/text derivatives are included.
Read `submission_readiness.md` for remaining report/evidence packaging and publication actions.

## Ordered commit catalog

Hashes below identify the first 119 commits. The final catalog commit cannot contain its
own hash; obtain that hash with `git log -1 --oneline`. Counts include it.

| # | Commit | Category | Conventional subject |
|---:|---|---|---|
| 1 | `1bf3662` | Repository, build and dependencies | chore(repo): exclude private data and normalize source line endings |
| 2 | `8025c35` | Documentation and reviewed visuals | docs(attribution): identify reused code and third-party licenses |
| 3 | `413f4d0` | Repository, build and dependencies | build(freertos): vendor the Cortex-M4F kernel and heap allocator |
| 4 | `da9f053` | Repository, build and dependencies | build(lwip): vendor IPv4 and MQTT middleware |
| 5 | `15415bf` | Repository, build and dependencies | build(board): define RT-Spark memory layout and target |
| 6 | `09c9ce3` | Repository, build and dependencies | build(hal): configure STM32 peripherals |
| 7 | `13718a1` | Repository, build and dependencies | build(rtos): configure scheduling memory and interrupt priorities |
| 8 | `1b874c3` | Board drivers, signal logic and cryptography | feat(common): add bounded embedded formatting |
| 9 | `c766bc6` | Board drivers, signal logic and cryptography | feat(bsp): define the board pin map and support interface |
| 10 | `d53421b` | Board drivers, signal logic and cryptography | feat(bsp): configure the STM32 system clock |
| 11 | `d3a5e36` | Board drivers, signal logic and cryptography | feat(bsp): separate HAL RTOS and runtime time bases |
| 12 | `844401e` | Board drivers, signal logic and cryptography | feat(bsp): report reset causes and fatal faults |
| 13 | `5668266` | Board drivers, signal logic and cryptography | feat(console): buffer diagnostic output for UART interrupts |
| 14 | `2ca80d0` | Board drivers, signal logic and cryptography | feat(i2c): serialize shared buses and recover stalled transfers |
| 15 | `34a1d56` | Board drivers, signal logic and cryptography | feat(sensors): validate environmental light and inertial measurements |
| 16 | `f87b605` | Board drivers, signal logic and cryptography | feat(io): handle buttons buzzer and LED pin readback |
| 17 | `fd1cfca` | Board drivers, signal logic and cryptography | feat(font): provide the diagnostic bitmap character set |
| 18 | `53f5008` | Board drivers, signal logic and cryptography | feat(lcd): drive the display through FSMC |
| 19 | `d544f45` | Board drivers, signal logic and cryptography | feat(matrix): drive RGB feedback with DMA |
| 20 | `93dc34f` | Board drivers, signal logic and cryptography | feat(audio): acquire microphone levels without recording audio |
| 21 | `8e7bfb7` | Board drivers, signal logic and cryptography | feat(ir): encode and decode NEC frames |
| 22 | `fef6bc1` | Board drivers, signal logic and cryptography | feat(ir): integrate infrared transmit and receive diagnostics |
| 23 | `11f91ea` | Board drivers, signal logic and cryptography | feat(storage): add SPI flash identification and bounded access |
| 24 | `53d4bf6` | Board drivers, signal logic and cryptography | feat(rtc): inspect and read the backup-domain clock |
| 25 | `773c0ef` | Board drivers, signal logic and cryptography | feat(core): define telemetry contracts and reusable signal helpers |
| 26 | `dadf0ae` | Board drivers, signal logic and cryptography | feat(sensing): detect conditions movement and orientation changes |
| 27 | `e073a24` | Board drivers, signal logic and cryptography | feat(control): validate commands and enforce last-valid-action priority |
| 28 | `4952484` | Board drivers, signal logic and cryptography | feat(telemetry): encode samples status and actual-state acknowledgments |
| 29 | `015e72e` | Board drivers, signal logic and cryptography | feat(crypto): implement SHA-256 and HMAC authentication |
| 30 | `f2f21a0` | FreeRTOS application, networking and UI | feat(discovery): validate and select signed broker announcements |
| 31 | `b8d5bde` | FreeRTOS application, networking and UI | feat(wifi): integrate RW007 with bounded command waits |
| 32 | `0bd3469` | FreeRTOS application, networking and UI | feat(network): connect lwIP to the Wi-Fi transport |
| 33 | `2629f57` | FreeRTOS application, networking and UI | feat(mqtt): reconnect resubscribe and rotate connection tokens |
| 34 | `d258345` | Repository, build and dependencies | build(secrets): provide example and synthetic credential headers |
| 35 | `1a4c2f2` | Board drivers, signal logic and cryptography | feat(font): generate original WB Round stroke tables |
| 36 | `1499dea` | FreeRTOS application, networking and UI | feat(graphics): render antialiased LCD primitives |
| 37 | `41e89e7` | FreeRTOS application, networking and UI | feat(ui): render overview system pages and the welcome animation |
| 38 | `21d87ea` | FreeRTOS application, networking and UI | feat(app): define task messages and firmware 1.1.0 configuration |
| 39 | `d63c665` | FreeRTOS application, networking and UI | feat(sensor-task): schedule motion and environmental acquisition |
| 40 | `e79eb2c` | FreeRTOS application, networking and UI | feat(sound-task): publish non-recording RMS sound levels |
| 41 | `0960e1d` | FreeRTOS application, networking and UI | feat(control-task): serialize commands keys and local feedback |
| 42 | `b16ef59` | FreeRTOS application, networking and UI | feat(network-task): discover the broker and exchange MQTT messages |
| 43 | `d6f848f` | FreeRTOS application, networking and UI | feat(display-task): schedule welcome and live LCD rendering |
| 44 | `7ac309b` | FreeRTOS application, networking and UI | feat(health-task): report stacks timing and runtime counters |
| 45 | `f5fdb0c` | FreeRTOS application, networking and UI | feat(diagnostics): check flash RTC infrared codec and SD presence |
| 46 | `654d50a` | FreeRTOS application, networking and UI | feat(app): initialize hardware queues and six FreeRTOS tasks |
| 47 | `49253f1` | Repository, build and dependencies | build(tooling): configure FPU flags and generate HAL settings |
| 48 | `906b28f` | Safety, evidence and publication tooling | feat(upload-guard): restrict uploads to reviewed single-use batches |
| 49 | `0457be8` | Safety, evidence and publication tooling | feat(image-review): pin prepared firmware hashes and erase spans |
| 50 | `2081dd3` | Repository, build and dependencies | build(platformio): wire firmware and guarded diagnostic environments |
| 51 | `8189b62` | Backend, services and Grafana | feat(backend): define namespaces permissions and pinned dependencies |
| 52 | `ee9785f` | Backend, services and Grafana | feat(schema): reject malformed and cross-namespace telemetry |
| 53 | `71f212e` | Backend, services and Grafana | feat(influx): map fields and buffer database writes |
| 54 | `99ab143` | Backend, services and Grafana | feat(ingestion): validate timestamp deduplicate and persist MQTT data |
| 55 | `af5cc28` | Backend, services and Grafana | feat(client): issue commands and validate acknowledgments |
| 56 | `33a7514` | Repository, build and dependencies | build(services): verify and install pinned backend packages |
| 57 | `5724eda` | Backend, services and Grafana | feat(beacon): announce the authenticated broker address |
| 58 | `9207207` | Backend, services and Grafana | feat(workbench): provision credentials and manage local services |
| 59 | `b9d6a75` | Backend, services and Grafana | feat(grafana): generate matching real and synthetic dashboard panels |
| 60 | `e0835a0` | Backend, services and Grafana | feat(grafana): provision the data source dashboards and alert rules |
| 61 | `b68cc4b` | Tests, evidence and reproduction | test(host): compile portable firmware test programs |
| 62 | `162f08c` | Tests, evidence and reproduction | test(core): cover parsing output priority and telemetry encoding |
| 63 | `5d99194` | Tests, evidence and reproduction | test(drivers): simulate sensor and I2C fault conditions |
| 64 | `69157e6` | Tests, evidence and reproduction | test(discovery): cover HMAC vectors and broker selection |
| 65 | `fd4e73a` | Tests, evidence and reproduction | test(ui): verify rendering bounds states and welcome timing |
| 66 | `d0a94a8` | Tests, evidence and reproduction | test(mqtt): run firmware protocol logic in an isolated mock device |
| 67 | `62ab986` | Tests, evidence and reproduction | test(schema): exercise valid and invalid message contracts |
| 68 | `2ed4a9a` | Tests, evidence and reproduction | test(ingestion): verify timestamps gaps storage and buffering |
| 69 | `ed4616f` | Tests, evidence and reproduction | test(beacon): verify address validation and announcement signing |
| 70 | `66dfcf1` | Tests, evidence and reproduction | test(dashboard): preserve queries thresholds and design tokens |
| 71 | `46b9f54` | Tests, evidence and reproduction | test(tooling): verify privacy guards and evidence analysis |
| 72 | `7debbaa` | Tests, evidence and reproduction | test(offline): orchestrate host builds static analysis and checks |
| 73 | `d0d3c37` | Tests, evidence and reproduction | test(integration): exercise synthetic commands outages and persistence |
| 74 | `198af3e` | Tests, evidence and reproduction | test(dashboard): capture rendered Grafana evidence |
| 75 | `0e283a4` | Safety, evidence and publication tooling | feat(hardware-tools): inspect target identity and back up flash |
| 76 | `d4dbab7` | Safety, evidence and publication tooling | feat(serial-capture): preserve timestamped diagnostic sessions |
| 77 | `0d1f9f3` | Tests, evidence and reproduction | test(hardware): guide and retain real-device verification attempts |
| 78 | `574d03b` | Documentation and reviewed visuals | docs(ui): provide explicitly simulated LCD previews |
| 79 | `41b997e` | Documentation and reviewed visuals | docs(design): define shared LCD and Grafana visual tokens |
| 80 | `32470dd` | Documentation and reviewed visuals | docs(discovery): explain broker authentication and replay limits |
| 81 | `c8f966f` | Documentation and reviewed visuals | docs(grafana): record the dashboard design and synthetic preview |
| 82 | `a0598f9` | Documentation and reviewed visuals | docs(architecture): explain tasks data flow and control behavior |
| 83 | `3874633` | Documentation and reviewed visuals | docs(hardware): inventory fitted components and limitations |
| 84 | `18c9e35` | Documentation and reviewed visuals | docs(hardware): preserve the original board-session procedure |
| 85 | `a76f21b` | Documentation and reviewed visuals | docs(hardware): record the firmware 1.1.0 verification plan |
| 86 | `2bb4dc8` | Documentation and reviewed visuals | docs(requirements): map implementation to assignment criteria |
| 87 | `991601c` | Documentation and reviewed visuals | docs(verification): retain passed failed and partial board results |
| 88 | `f256216` | Documentation and reviewed visuals | docs(report): assemble the measured laboratory report draft |
| 89 | `e24f71c` | Documentation and reviewed visuals | docs(review): retain earlier independent integration findings |
| 90 | `b3ddd96` | Documentation and reviewed visuals | docs(readme): explain build setup and demonstration procedures |
| 91 | `2092f09` | Documentation and reviewed visuals | docs(status): preserve dated integration and hardware milestones |
| 92 | `8b04480` | Tests, evidence and reproduction | test(evidence): preserve the original synthetic milestone |
| 93 | `6bca084` | Tests, evidence and reproduction | test(evidence): preserve prior offline checks and unsuccessful attempts |
| 94 | `44610dd` | Documentation and reviewed visuals | docs(evidence): distinguish private hardware records |
| 95 | `b1c4134` | Tests, evidence and reproduction | test(review): repeat offline checks without replacing historical evidence |
| 96 | `ee2854c` | Safety, evidence and publication tooling | feat(security): audit candidate index and historical Git content |
| 97 | `82a6702` | Verified review fixes | fix(verification): include timer service task in serial stack checks |
| 98 | `ee30ce5` | Verified review fixes | fix(security): scan public evidence and compare complete private addresses |
| 99 | `87de612` | Tests, evidence and reproduction | test(review): record Python test counts in preserved offline results |
| 100 | `9a52eff` | Tests, evidence and reproduction | test(evidence): independently reanalyse saved serial and latency results |
| 101 | `7c5b5ff` | Tests, evidence and reproduction | test(evidence): publish provenance-labelled saved output excerpts |
| 102 | `808d664` | Tests, evidence and reproduction | test(evidence): retain reviewed firmware 1.0 hardware outcomes |
| 103 | `7af5c17` | Tests, evidence and reproduction | test(evidence): retain failed and partial firmware 1.1 attempts |
| 104 | `34433b2` | Tests, evidence and reproduction | test(evidence): record firmware 1.1 control latency recovery and continuity |
| 105 | `7be296f` | Tests, evidence and reproduction | test(evidence): preserve historical whole-capture analysis failure |
| 106 | `8234487` | Documentation and reviewed visuals | docs(evidence): publish inspected real dashboard captures with limits |
| 107 | `3458b20` | Documentation and reviewed visuals | docs(setup): explain current firmware status and evidence-preserving checks |
| 108 | `e5c086c` | Documentation and reviewed visuals | docs(attribution): clarify adapted sensor and LCD code and review assistance |
| 109 | `da19d7f` | Documentation and reviewed visuals | docs(discovery): distinguish completed hardware work from the original plan |
| 110 | `1bf67f4` | Documentation and reviewed visuals | docs(requirements): reconcile the restored eight-page assignment and coverage |
| 111 | `f9983b9` | Documentation and reviewed visuals | docs(verification): distinguish final reanalysis from historical results |
| 112 | `d3b2c7b` | Documentation and reviewed visuals | docs(report): complete member details inventory discussion and conclusion |
| 113 | `1ea6fd6` | Tests, evidence and reproduction | test(review): retain successful final offline regression results |
| 114 | `d19e1c0` | Documentation and reviewed visuals | docs(review): record final rubric audit and genuine submission actions |
| 115 | `ee0f11c` | Tests, evidence and reproduction | test(reproducibility): retain the first public-export regression failure |
| 116 | `0c0170e` | Verified review fixes | fix(tests): isolate upload-batch regression from private hardware records |
| 117 | `5f04295` | Documentation and reviewed visuals | docs(config): point firmware provisioning comments to the actual command |
| 118 | `5bc1344` | Tests, evidence and reproduction | test(reproducibility): record successful public-source checks and their scope |
| 119 | `4faedb2` | Tests, evidence and reproduction | test(audit): verify preserved originals firmware and local Git metadata |
| 120 | This catalog commit | Documentation and reviewed visuals | docs(history): catalog the completed local integration review |
