# Grafana redesign notes

**What changed.** Both dashboards still come from `backend/grafana/generate.py`; the JSON files are regenerated from it.
- Header: one transparent markdown panel, "Workbench Monitor" and a single subtitle line (no HTML).
  The synthetic header adds `SYNTHETIC TEST DATA` and "not measurements from the RT-Spark board".
- Top row: seven stat tiles: DEVICE, DATA AGE, LAST TELEMETRY, MOVEMENT, FAULTS, LED COMMANDED, LED ACTUAL.
  Each shows one large value. Its colour is in the value text, not the tile background, and the label is in capitals.
- Open rows in capitals: ENVIRONMENT, MOVEMENT, CONTROL and RELIABILITY. Charts sit three or two per row.
  Sound level moved to ENVIRONMENT and the event log now spans the full width.
- Single-series charts use `accent` with a faint opacity fill (no fill on negative scales), and there is one y-axis per chart (always on the left).
  Dashed reference lines use `text-3`, because a limit is not a state. The crosshair is shared across charts.

**Token mapping**
| Use | Token |
|---|---|
| Single-series lines | `accent` #3FC8B8 |
| ONLINE, STILL, fresh data, 0 faults | `good` |
| DATA AGE over 15 s, missing-message bars | `warning` |
| OFFLINE, MOVING, faults, movement bars and markers | `critical` |
| LED ON | `led` |
| OFF and "still" | `text-2` |
| NONE SINCE BOOT | `text-3` |
| Timeline OFF and NONE bars | `card-raised` and `hairline` |
| Multi-series charts (X/Y/Z axes, heap) | `#229E8F`, `#4F74E8`, `#C67CD4` |

The categorical set starts with the accent hue, stepped down into the dark chart band; the raw `accent` itself fails that band. The dataviz validator checked it in dark mode against `card` #17191D with `--pairs all` and every check passed: L 0.48-0.70, chroma >= 0.1, worst CVD dE 8.5 and normal-vision dE 18.2, contrast >= 3:1.

**Kept.** All 24 queries and the annotation query are byte-identical. Data sources, units, decimals, threshold values, axis limits, value-mapping words, table transformations, uids, tags, refresh and time settings are unchanged, and so are the alert rules (`rules.json` is identical). The real and synthetic namespaces stay separate. The chart titles that `run_e2e.py` looks up are unchanged.

**Tests.** `tests/python/test_dashboard_design.py` has 15 tests. They check that the generator output equals the committed files and that the query, unit and threshold digests match a pre-redesign baseline. They also check namespace separation, a markdown-only header, token colours only, status colours always with a word, one axis per chart, no overlapping panels and the e2e titles. The full run gave 182 passed and 1 failed. The failure is the existing `test_no_secret_value_or_private_path_is_publishable` failure in `tests/host/test_beacon.c`, a file outside this work.

**Screenshot.** `docs/design/grafana_redesign_SYNTHETIC.png` shows the mock device on the `workbench_test` bucket (synthetic data only).

**Limitations**
- The page and card colours, the corner radius, the font and the unit colour come from Grafana's built-in dark theme. The dashboard JSON cannot set them; Grafana's #111217 and #181B1F are close to `canvas` and `card`.
- The "no data" grey of the stat tiles stays #8e8e8e, because `tests/python/test_tools.py` pins that value.
- Chart titles stay in sentence case because `tests/integration/run_e2e.py` matches them exactly. Only the tile and row labels are in capitals.
- DATA AGE and FAULTS are numbers coloured by threshold. Their unit and label stand in for a status word.
