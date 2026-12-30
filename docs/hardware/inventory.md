# Onboard hardware inventory: RT-Spark (Spark-1, HW1.1)

**Project 2 firmware v1.0.0 ran on this board from 2026-12-01 (batch P2-HW1), and firmware v1.1.0
has run on it since 2026-12-03 (batch P2-HW2).** The "Project 2" column records only what was
observed on the board, with the test number from [`verification_matrix.md`](../verification_matrix.md)
Part B (B numbers) or Part C (H2 numbers). Results from 2026-12-03 are marked **v1.1.0**; the
others are v1.0.0. Anything not observed stays *pending*. "Earlier evidence" lists what the same author's earlier projects recorded for this
board. It supports the driver choice, but **does not** count as a Project 2 result.

Sources: vendor schematic `SCH_Spark-1_V1_0.pdf` (Rev HW1.1), Project 1
`docs/hardware/inventory.md`, and Lab 4 (`RT-Spark-Smart-Item-Guardian`, commit `dd82fd1`).
Pin definitions are in `src/bsp/board_pins.h`.

## Sensors (all are read by the firmware)

| Component | Bus and pins | Use | Earlier evidence | Project 2 |
|---|---|---|---|---|
| **AHT2x-compatible** temperature/humidity (see note 1) | Software I2C: PE0 SCL, PE1 SDA; address 0x38 | °C and %RH every 2 s, CRC checked | Read with a valid CRC (Lab 4) | Works: `aht=1`, status `0x18`. Breath raised 31.36 → 34.01 °C and 84.41 → 100.0 %RH (B3). No invalid reading in the 30.5-minute run (B19). **v1.1.0:** no invalid reading in its 30.5-minute run either (B19). **Model unconfirmed** (note 1) |
| **AP3216C** light/proximity | I2C2: PF1 SCL, PF0 SDA; 0x1E (INT PG13 unused) | Lux and raw proximity counts every 2 s | Lab 4: proximity 0-10 with nothing near, about 1023 with a hand near | Proximity works: 1 → 1023 and 4 → 1023 counts (B5). Light: run 2 fell 6.57 → 0.0 lux; run 1 had a 0 lux baseline and is not valid (B4). **v1.1.0: light works:** 5.8 → 0.0 lux and 5.75 → 0.0 lux on the third attempt; the earlier attempts were NOT VALID or doubtful and are kept (B4) |
| **ICM-20608-G** accelerometer/gyroscope | I2C2; 0x68 (INT PG12 unused) | 6 axes at 50 Hz, movement event, tilt | WHO_AM_I 0xAF | Detected (`whoami=0xaf`, `cfg_ok=1`). Tilt works: 1.06 g axis change, up to 92.75° (B6). A movement event was detected (1.87 g, 482.6 °/s), but the baseline was not still, so the v1.0.0 movement test failed (B6). **v1.1.0: movement test PASS** on the third attempt: still baseline, then 2.80 g and 444.4 °/s (B6) |
| **Microphone M1** through the **ES8388** codec | I2C2 0x10. I2S3: PC7 MCLK, PB3 CK, PA15 WS, PB5 SD, PB4 ext_SD. DMA1 streams 2 and 7 | 1 s sound level (dBFS). Nothing is recorded or classified | Responded to tones and claps (Project 1 HW-05) | Works: claps raised the level −48.67 → −22.9 dBFS (B7). Codec self-test PASS (B9; three more times on v1.1.0) |

**Note 1, AHT10 versus AHT2x.** The assignment names an AHT10. Earlier work on this board
measured a part that uses the **AHT2x protocol with a CRC byte**, so that driver is kept. A real
AHT10 has no CRC byte and is not supported by this seven-byte CRC driver. A CRC failure
does not by itself identify the fitted part.
**To confirm on the board:** read the package marking, take a photo, and check that
`#SENS,...aht=1` is followed by valid readings. If the part is an AHT10, the driver needs a mode
without CRC.

**Inspection on 2026-12-01 (private photos):** the back of the board reads **HW V1.1**. In the
photo, no part number can be seen on U8's metal lid, so **its exact model is unconfirmed**. Earlier
evidence shows that it works with the CRC driver. In Project 1's hardware logs, all 6,746 unique
`#READ` lines are marked `ok`, meaning a reading had passed the CRC check within the previous 6 s.
They are not 6,746 separate CRC checks. Temperatures ranged from 28.90 to 35.45 °C (611 different
values). All four recorded `#SENS` lines show status `0x18`, which has the calibration bit that
Project 2 also requires. Record the part as "AHT2x-compatible, marking not visible". This earlier
evidence is not a Project 2 result.

**Project 2 on the board (2026-12-01):** `#SENS` showed `aht=1, aht_status=0x18`, and the
temperature and humidity changes in B3 passed with valid, CRC-checked readings. This confirms that
the fitted part works with the AHT2x CRC driver, but **not its exact model**, because the marking
is still not visible. B3 is therefore PARTIAL. The P2-HW2 session on 2026-12-03 did not change
this: U8's model is still unconfirmed.

**Note 2, microphone.** The level is uncalibrated and relative to digital full scale. It is not
dB SPL. I2S3 reuses the JTAG-only pins (PA15, PB3, PB4). SWD flashing is not affected.

## Inputs, indicators and display

| Component | Pins | Use | Earlier evidence | Project 2 |
|---|---|---|---|---|
| LED D4, **yellow** | PF11, active low | **Remote/local controlled indicator.** Off at start-up. The actual state is read back from the pin | Seen as yellow (Project 1 HW-03). The schematic net is named `GPIO_LED_B` | Works: OFF after start-up (B10); toggled by UP and by MQTT ON/OFF, seen by the operator (B8, B14, B16). The change while the broker was stopped is **not confirmed** (B18). **v1.1.0:** remote ON/OFF acks report the actual state, and UP overrides a remote ON (B15-B17); a private photo shows the LED ON. During the broker outage the operator said they checked it "with my own eyes", without saying what it did (B18: not specific) |
| LED D4, **red** | PF12, active low | On while moving, blinks on a fault | Seen as red (HW-03) | On while moving, seen by the operator (B8). Fault blinking not observed (no fault occurred) |
| Keys UP / DOWN / LEFT / RIGHT | PC5 / PC1 / PC0 / PC4 to GND (interrupts, both edges) | Toggle indicator / buzzer mute / LCD page / self-test | All four verified | UP, LEFT and RIGHT confirmed by the operator (B8). DOWN: the serial log shows each press switching mute, but the operator did not see Mute change on the LCD, so DOWN was unresolved on v1.0.0 (B8). **v1.1.0: DOWN works:** the operator saw the pill change from `SOUND` to `MUTED` (B8). All four keys were logged during the v1.1.0 session; RIGHT started the self-test three times (B9) |
| RESET key | NRST | Hardware reset (firmware cannot read it) | n/a | n/a |
| Active buzzer | PB0, active high | Two chirps when movement starts, at most every 10 s | Heard (Lab 4) | Two chirps heard at movement start (B8) |
| **RGB matrix**, 19 x SK6805 | PA7 (TIM3_CH2, DMA1 stream 5), enable PF2 | Status colour at low brightness | Driven in Lab 4, but **nobody recorded seeing it work** | Seen working: red while moving; red, green, blue and white with RIGHT (B8). **v1.1.0:** private photos from 2026-12-03 show the matrix lit in three colours, filed as green, blue and cyan (described here from the file names). The self-test shows red, green, blue and white in turn, so the colour filed as cyan does not match a firmware colour exactly and is recorded as photographed |
| **LCD** ST7789V3, 240x240 | FSMC 8-bit, NE3 PG10, A18 PD13, reset PD3, backlight PF9 | Two pages: readings and system | ID 0x81B3 read; text seen | Works: `#LCD,present=1,id=81b3`; LEFT changes pages; shows MOVING; readings agree with Grafana (B8). The Mute line was not seen to change on v1.0.0 (B8). **v1.1.0 (new layout):** welcome screen 3,014 ms, 75 frames, at every start (H2-2); the `MUTED` pill was seen (B8); private photos show the overview page (LED ON, `MUTED`, warnings as words) and the system page. Longest redraw 42.0-43.7 ms, above the 40 ms target (H2-7 FAIL); sensing was never late |
| **IR receiver / IR LED** | PF8 / PB1 (TIM8_CH3N, TIM7) | Diagnostics only: logs NEC frames and tests its own echo. IR never controls an output because it has no authentication | Own echo decoded (Lab 4); no remote was available | Own echo PASS twice (B9), and three more times on v1.1.0. **No remote tested** |

## Communication, time and storage

| Component | Pins | Use | Earlier evidence | Project 2 |
|---|---|---|---|---|
| **RW007 Wi-Fi** (2.4 GHz, WPA2) | SPI2: PB13, PC2, PC3. CS PF10, INT PG11, reset PG15 | Network interface. TCP/IP and MQTT run on the STM32 | Joined, used DHCP and recovered from a router outage with HTTPS (Project 1). **MQTT has not been tested on the board** | Works: joined Wi-Fi 4.3 s after start-up; MQTT over it in all tests; 0 Wi-Fi disconnects in B19; recovered from a 30 s broker outage (B18). Unexplained MQTT drops 21:40-21:46 with Wi-Fi still joined; recovered without a restart. Router outage not tested. **v1.1.0:** received the laptop's signed UDP broadcast and found the broker at the laptop's new DHCP address; MQTT ready 3.8 s after the Wi-Fi join (H2-3); 0 Wi-Fi disconnects all session; broker outage recovery 4.4 s (B18); 367 of 367 in 30.5 minutes (B19). One MQTT drop at 19:09 with Wi-Fi still joined, reconnected in about 8 s; cause not determined |
| ST-LINK/V2-1 | SWD; USART1 PA9/PA10 at 115200 baud | Upload (approval required) and serial diagnostics | Used in both projects | One upload `Verified OK` (B1); probe PASS (B2); serial log captured. Three USB disconnects after B19 came with board restarts (`reset-pin`); cause not determined (`evidence/hardware/p2_hw1_reset_mqtt_investigation.md`). **v1.1.0:** preflight backup and one upload `Verified OK`; same chip ID. Connected through a USB dock: **0 serial disconnects** all session. A genuine power-on also reported `reset-pin`, so that flag does not rule out a power loss |
| **W25Q64 SPI flash** | SPI2, CS PB12 | Self-test reads its ID and first bytes. It is never written by default | ID EF4017 (8 MB; the schematic says W25Q128) | Read-only self-test PASS twice: JEDEC `ef4017`, 8 MB (B9), and three more times on v1.1.0. Not written |
| **RTC**, LSE crystal | Backup domain, CR1220 holder | Self-test checks that it counts. Its time is never set | Worked in Lab 4. A CR1220 is fitted (seen 2026-12-01), but its voltage was not measured | Self-test PASS twice: LSE running, advanced 2 s (B9), and three more times on v1.1.0. Calendar not set (by design) |
| **microSD socket** | SDIO PC8-PC12, PD2; card detect PF3 | Self-test reads the detect pin and identifies a card. It never writes | No card was available | `NO_CARD` twice (B9) and three times on v1.1.0. No card available, so **still not tested** beyond card detection |
| CAN (TJA1042) | PB8, PB9 | Not used | Internal loop-back only (Lab 4) | excluded |
| RS485 (SP3485) | PG14, PG9, enable PG8 | Not used. PG8 is kept low, so it never drives the bus | n/a | excluded |
| USB device port, headphone output, expansion headers | PA11/PA12; ES8388 outputs; headers | Not used | n/a | excluded |

## Limitations and reasons for exclusion

- **Timestamps:** the RTC battery's charge is unknown, and there is no trusted time source. Wrong timestamps
  would be worse than none, so the ingestion service assigns UTC time on arrival. The board
  sends its uptime and a sequence number.
- **Storage:** data missed while offline appears as a counted gap and is not buffered. Writing
  to the external flash could erase data already on it. The opt-in `wm_storage` build writes
  only to the last 4 KB sector, only if that sector is completely blank, and then erases it
  again. It needs separate approval. If power fails during the test, that sector may be left
  with test data.
- **microSD and IR remote:** a full test needs a card and a remote. Without them, record
  `#DIAG,sd,NO_CARD` and the IR echo result as the tested limitation.
- **CAN, RS485, USB device, headphones:** there is no second device to connect, and they have
  no purpose in this application.
- **Proximity** is a raw count that depends on colour and surface. It is not a distance.
- **Power:** lower USB-C port (ST-LINK). Nothing external is attached.

## To confirm in the hardware session

1. Photo of the board, its revision marking, and each fitted module. *Mostly done:* private
   photos show HW V1.1 and the CR1220 (2026-12-01), and on v1.1.0 the LCD overview with the LED ON
   and `MUTED`, the system page and the RGB matrix (2026-12-03). No photo of the welcome screen or
   of the LED OFF. Hide the RW007 label and the LAN address before publishing.
2. Temperature/humidity sensor marking (note 1). *Not visible; model unconfirmed.*
3. MCU ID and flash size (`tools/hw/probe_readonly.py`). *Done: 0x413, 1024 KB (B2); same chip ID
   on 2026-12-03.*
4. `#BOOT`, `#SENS` and `#LCD` start-up lines, and the `#DIAG` lines after pressing RIGHT.
   *Done (B1, B9; again on v1.1.0, H2-1 and B9).*
5. The sensor changes and operator observations in `verify_device.py sensors`. *Done on v1.0.0;
   light, movement and DOWN/Mute passed on v1.1.0 after retests (B4, B6, B8).*
6. microSD with a card and IR with a remote. *Not done: no card and no remote.*
