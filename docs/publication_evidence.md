# Reviewed publication evidence

These are local publication candidates, not an uploaded submission. Raw hardware files remain
private and unchanged. Each `evidence/hardware/*.public.json` derivative identifies its source
and SHA-256; original numerical results and pass flags are preserved. Boot/session/command ID
fields are omitted from copies, with interpretation separately labelled. Failed and partial
attempts are included, not replaced by later passes.

| Evidence | Meaning and limits |
|---|---|
| `20261201*.public.json` | Original 1.0.0 sensor, control, latency, recovery, continuity and operator-statement records; light run 1 NOT VALID and movement FAIL remain visible |
| `20261203*.public.json` | 1.1.0 failed/partial retests, unattended and operator-assisted controls, latency, recovery, continuity and historical whole-log analysis |
| `final_review.public.json` | Recomputed latency, corrected whole-log/final-boot serial analysis including timer task, approximate continuity serial crosscheck and tested-image hash verification |
| `saved_transcripts.public.md` | Selected real boot, task, timing, sensor, command, module, MQTT, upload and continuity output, with original line numbers/source hashes and explicit redactions; text excerpts, not screenshots |
| `docs/images/p2_hw2_dashboard_real_2h.png` | Original unaltered real dashboard capture: sensor history, axes, limits, events, acknowledgment rows, LED states and post-run gaps |
| `docs/images/p2_hw2_dashboard_real_final_retest.png` | Original unaltered real dashboard capture: final light/movement repeats and local LED override; acknowledgment table has no data in this selected window |
| `docs/design/lcd_*_SIMULATED.png` | Explicitly simulated LCD rendering, never a photograph or evidence of board timing |
| `evidence/offline/` | Original, failed and repeated offline/synthetic checks, labelled independently of hardware results |
| `docs/BCA182_Project2_Lab_Report_Final.pdf` | Reviewed 19-page final report dated December 6, 2026, including an architecture diagram, redacted December 1 board photographs and the December 5 demo captures |
| `docs/images/demo-20261205/grafana-sensor-dashboard-after-shutdown.webp` | Stored demo readings after shutdown; last telemetry 22:10:50 UTC+8, device offline. This is not a screenshot of a currently live feed |
| `docs/images/demo-20261205/grafana-led-control-and-off-ack.webp` | ON-to-OFF timeline and accepted remote OFF acknowledgment at 22:08:20 UTC+8; the selected window does not show the earlier ON acknowledgment |
| `docs/images/demo-20261205/grafana-connection-event-log.webp` | Status rows and offline event at 22:11:12 UTC+8 after the demo |

The December 5 WebP files are byte-identical copies from the locally supplied extracted package.
They were inspected for credentials, private addresses, identifying QR labels and image metadata.
The final PDF was opened, all pages rendered, its test claims compared with saved results, and
its embedded photo pixels extracted for inspection. The identifying module labels are redacted
inside those image pixels; no unredacted label is recoverable by removing a page overlay.
Raw photos, the extracted package, ZIPs, the earlier PDF and the course PDF remain excluded.
The final PDF is a separately finalized version; `report_draft.md` remains the editable earlier draft.

The two real dashboard captures were inspected panel by panel. They show the expected 24 data
panels, readable units/legends/axes, live-status tiles, movement markers, limits, control timeline,
missing-message bars and heap. The two-hour capture contains accepted/rejected acknowledgments;
the final-retest capture does not. Neither shows an alert firing. Both PNGs contain only
IHDR/IDAT/IEND chunks: no textual, EXIF or location metadata, credentials, browser address bar,
personal profile, physical QR labels or LAN address. They are byte-identical copies of the originals.

The LCD overview and system-page photographs were inspected privately. They show matching cards,
status words/colors, `LED ON`, `MUTED`, the local-versus-commanded output and firmware 1.1.0.
They also expose a physical identifying label/QR; the system page exposes the LAN address.
They are excluded, along with every raw board photo. No generative image editing was used to
create or alter evidence. No synthetic frame is represented as a missing real photograph.

The visual match is semantic rather than pixel-identical: Grafana's built-in dark theme and font
differ from the embedded font and RGB565 display. Shared accent/status colors, clear state words,
rounded cards and sensor grouping remain consistent. LCD warning words are visible in the real
overview photo. The known redraw-time failure is a performance limitation, not a visual pass.
