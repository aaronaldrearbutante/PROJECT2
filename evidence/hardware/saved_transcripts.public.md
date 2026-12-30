# Saved hardware output excerpts

Selected original output, not new measurements or screenshots. Line numbers refer to the
unchanged private source. Known private values and ephemeral identifier fields are redacted.
Selection does not establish behavior outside each displayed interval; full-capture failures
and failed/partial attempts remain in the public result JSON and final review.

## Final 1.1.0 boot and display

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L1087: 2026-12-03T10:04:37.272+00:00	[       2] #BOOT,fw=wm-monitor,ver=1.1.0,build=Dec  3 2026 16:35:07,reset=reset-pin,csr=04000000,boot_id=<ephemeral-id>
L1092: 2026-12-03T10:04:37.487+00:00	[     136] #SENS,icm=1,whoami=0xaf,cfg_ok=1,ap3216c=1,aht=1,aht_status=0x18
L1093: 2026-12-03T10:04:37.487+00:00	[     273] #LCD,present=1,id=81b3
L1094: 2026-12-03T10:04:40.526+00:00	[    3287] #UI,welcome_ms=3014,frames=75,frame_work_max_us=28483
```

## Task stack diagnostics

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L1099: 2026-12-03T10:04:47.222+00:00	[   10000] #TASK,health,prio=1,stack_free_words=418,cpu_permille=0
L1100: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,IDLE,prio=0,stack_free_words=149,cpu_permille=805
L1101: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,sensor,prio=4,stack_free_words=412,cpu_permille=21
L1102: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,control,prio=5,stack_free_words=398,cpu_permille=1
L1103: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,display,prio=2,stack_free_words=432,cpu_permille=157
L1104: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,sound,prio=6,stack_free_words=412,cpu_permille=10
L1105: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,net,prio=3,stack_free_words=722,cpu_permille=1
L1106: 2026-12-03T10:04:47.265+00:00	[   10000] #TASK,Tmr Svc,prio=6,stack_free_words=221,cpu_permille=2
```

## Final timing report (the LCD target failure is retained)

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L7648: 2026-12-03T11:20:37.508+00:00	[ 4560000] #TIMING,sensor_loops=227993,period_us=19795..20205,late_max_us=0,work_max_us=1802,ctl_period_max_us=20211,ctl_work_max_us=226,cmd_wait_max_us=51,lcd_work_max_us=43657
```

## Telemetry and command output samples

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L1096: 2026-12-03T10:04:43.160+00:00	[    5767] #TEL,seq=1,len=820,sent=0,t=30.09,rh=88.05,lux=0.0,prox=0,peak_g=0.040,snd=-48.3,valid=11111,faults=00
L1110: 2026-12-03T10:04:47.578+00:00	[   10154] #TEL,seq=2,len=822,sent=0,t=30.11,rh=88.06,lux=0.0,prox=0,peak_g=0.017,snd=-48.2,valid=11111,faults=00
L1113: 2026-12-03T10:04:52.445+00:00	[   15153] #TEL,seq=3,len=832,sent=1,t=30.11,rh=87.96,lux=0.0,prox=1,peak_g=0.048,snd=-48.0,valid=11111,faults=00
L1812: 2026-12-03T10:12:52.765+00:00	[  495426] #CMD,id=<ephemeral-id>,result=accepted,reason=none,actual=1,wait_us=50
L1813: 2026-12-03T10:12:53.169+00:00	[  495746] #CMD,id=<ephemeral-id>,result=accepted,reason=none,actual=0,wait_us=50
L2094: 2026-12-03T10:16:12.447+00:00	[  695153] #CMD,id=<ephemeral-id>,result=accepted,reason=none,actual=1,wait_us=50
```

## Final module diagnostics (including NO_CARD)

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L7041: 2026-12-03T11:13:44.360+00:00	[ 4146904] #DIAG,start
L7042: 2026-12-03T11:13:44.360+00:00	[ 4146904] #DIAG,flash,PASS,jedec=ef4017,bytes=8388608,head=00000000
L7043: 2026-12-03T11:13:44.360+00:00	[ 4146907] #DIAG,sd,NO_CARD,cd=1,hal_error=00000004
L7045: 2026-12-03T11:13:44.767+00:00	[ 4147307] #DIAG,ir,PASS,queued=1,sent=1,echoes=1,edges=262
L7046: 2026-12-03T11:13:44.767+00:00	[ 4147307] #DIAG,codec,PASS,reg00=12
L7048: 2026-12-03T11:13:46.992+00:00	[ 4149407] #DIAG,rtc,PASS,src=LSE,was_running=1,advance_s=2,calendar_not_set=19:15:02
L7049: 2026-12-03T11:13:46.992+00:00	[ 4149407] #DIAG,matrix_leds_lcd_buzzer,OBSERVE,confirm_visually
L7050: 2026-12-03T11:13:46.993+00:00	[ 4149407] #DIAG,end
```

## MQTT events, including the later disconnect

Source: `p2_hw2_serial.log`; SHA-256 `60c9eb26add97282d519fb7ef699c681cbb6613d4d084e380735c61a351f1e52`.

```text
L1727: 2026-12-03T10:12:02.177+00:00	[  444854] #MQTT,disconnected,code=256,session=<ephemeral-id>
L1743: 2026-12-03T10:12:13.262+00:00	[  455869] #MQTT,timeout,code=1,session=<ephemeral-id>
L1760: 2026-12-03T10:12:24.209+00:00	[  466881] #MQTT,timeout,code=1,session=<ephemeral-id>
L1781: 2026-12-03T10:12:35.385+00:00	[  478068] #MQTT,ready,code=4,session=<ephemeral-id>
L6658: 2026-12-03T11:09:35.177+00:00	[ 3897599] #MQTT,disconnected,code=256,session=<ephemeral-id>
L6673: 2026-12-03T11:09:43.540+00:00	[ 3906040] #MQTT,ready,code=5,session=<ephemeral-id>
```

## Saved upload result (2026-12-03; no new upload)

Source: `p2_hw2_upload.log`; SHA-256 `42b68480f02f69be289fd29302a1b4c981a7c33826b4bbf549c1e0532d86fd73`.

```text
L50: ** Verified OK **
L53: ========================= [SUCCESS] Took 23.52 seconds =========================
```

## Saved continuity console result

Source: `p2_hw2_continuity_console.log`; SHA-256 `71f7d588904c6ab0438e54a325b3248a419a58c8f1a481b9861b610de8a10bf3`.

```text
L33:  "duration_s": 1830.2,
L35:  "expected_by_sequence": 367,
L37:  "received_unique": 367,
L38:  "duplicates": 0,
L39:  "missing": 0,
L41:  "missing_percent": 0.0,
L45:  "stored_in_influxdb": 367,
L58:   "at most 1 % missing by sequence": true,
L59:   "at most 1 % (+1) missing by clock": true,
L66:  "pass": true,
L70: PASS  -> evidence\hardware\20261203T110157Z_continuity.json
```
