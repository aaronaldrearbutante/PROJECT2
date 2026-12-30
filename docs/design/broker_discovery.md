# Broker discovery (firmware 1.1.0)

## Problem

Firmware 1.0.0 had the laptop's address built in as `WM_MQTT_HOST`. When DHCP gave the laptop a new
address, the board could no longer reach the broker. Fixing that needed a new image, a router
reservation or a fixed address on the laptop. Worse, whichever device took the old address would
receive the board's MQTT login attempts.

## Design

| Part | Behaviour |
|---|---|
| Laptop: `backend/wm/beacon.py` | Started by `workbench.ps1 start -Lan`. Every 2 s it broadcasts `WMB1 ip=<LAN IPv4> port=1883 t=<Unix time> mac=<16-byte HMAC-SHA256, hex>` to UDP port 41883. It sends from the address the broker's LAN listener uses. It stops announcing if the laptop no longer owns that address. |
| Key | 32 random bytes made once by `make_secrets()`. They are stored privately in `secrets/backend.local.json` and in `include/wm_secrets.h` as `WM_BEACON_KEY`. Neither file is published. |
| Board: `src/core/wm_beacon.c` | Checks the exact format, the address (private IPv4 only) and the port, then the MAC in constant time. Within one boot it accepts only an announcement that is not older than the newest it has accepted. A recorded older one is counted as `stale` and ignored. |
| Board: `task_net.c` | A UDP receive callback that only copies the datagram; the check runs in the network task. On a new address, `ml_set_broker()` ends the current connection and connects at once. Every change is logged (`#BROKER,source=beacon,...`), and rejections at most once per 10 s. |
| Provisioning | `workbench.ps1 provision` writes `WM_MQTT_HOST "auto"` and the key. `provision --broker-auto` changes an existing header without asking again for the Wi-Fi password. It keeps the Wi-Fi lines byte for byte. |

Announcements are **sent** by the laptop, so Windows needs no inbound firewall exception for them.
During P2-HW2, approval A1 changed the broker rule's local address to *Any*. The rule was
removed at session cleanup. A future LAN demonstration needs its own reviewed firewall setup.

## Security properties and limits

- A device on the LAN without the key cannot redirect the board, because a forged or changed
  announcement fails the MAC check.
- Replaying an **older** announcement cannot move the board back once it has heard a newer one.
  **Limit:** in the first seconds after a reset, before the first real announcement arrives, a replayed
  old announcement would be accepted. The board would then send its MQTT login to that address until
  a newer genuine announcement moves it back. Announcements are normally sent every 2 s,
  but UDP delivery is not guaranteed, so recovery within 2 s is not guaranteed. MQTT on this LAN is not encrypted in any
  case (no TLS); this was already a known limitation of 1.0.0.
- The laptop's clock provides `t`. If the clock went backwards, the board would ignore announcements
  until `t` passed the last accepted value or the board restarted. **Untested on hardware.**
- No DNS or mDNS is used. lwIP keeps `LWIP_DNS 0` and `LWIP_IGMP 0`, and only one extra UDP PCB is needed.

## Verification status

| Level | Status |
|---|---|
| Host C tests | **Passed:** 187 checks. SHA-256 (FIPS 180-4 examples), HMAC (RFC 4231 cases 1, 2 and 6), round trip, tampering of every signed digit, malformed input, 20,000-case fuzz, replay rules |
| Python | **Passed:** the announcement is byte-identical to the C output; key handling, header switch, address detection, no sending after the address is lost |
| Firmware build | **Passed:** 0 warnings, 125,300 B |
| On the board (2026-12-03, firmware 1.1.0) | **Passed** (H2-3, H2-5, H2-6). The board found the laptop's new DHCP address without a new image; MQTT was ready 3.8 s after the Wi-Fi join. A wrong-key announcement was rejected (`#BROKER,rejected,reason=3`), and a correctly signed announcement one hour older was ignored. Both probes named an unused port, so wrongly accepting them would have been visible |
