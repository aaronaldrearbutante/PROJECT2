"""Generate the two provisioned Grafana dashboards and the alert rules.

    python backend/grafana/generate.py            write the files
    python backend/grafana/generate.py --check    fail if the committed files are out of date

Both dashboards come from the same code and differ only in bucket, data_source tag, title and
banner, so the synthetic dashboard can never show real data or the other way round.
Each chart has ONE vertical axis: quantities with different units get their own panel.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
DS = {"type": "influxdb", "uid": "wm-influxdb"}

# Colour tokens from docs/design/visual_identity.md (shared with the LCD). Grafana's own dark theme
# draws the page and the cards; its built-in colours are close to `canvas` and `card`.
CANVAS, CARD, RAISED, HAIRLINE = "#0E1013", "#17191D", "#22252B", "#2E3238"
TEXT, TEXT2, TEXT3 = "#F2F3F5", "#9AA1AB", "#5F6670"
ACCENT = "#3FC8B8"                      # brand accent: every single-series chart
GOOD, WARN, BAD, LED = "#3CC47C", "#F2A93B", "#F2555A", "#FFC93C"   # reserved: always with a word
# Categorical colours for charts with several series (fixed order, never cycled). Slot 1 is the
# accent hue stepped into the dark chart band. Checked with the dataviz palette validator against
# `card` in dark mode, all pairs: lightness band, chroma, CVD and normal-vision separation, contrast.
SERIES = ("#229E8F", "#4F74E8", "#C67CD4")
# "No data" colour of the stat tiles. tests/python/test_tools.py pins this exact grey: a tile
# without data must never look healthy.
NO_DATA = "#8e8e8e"
STALE_S = 15                # three telemetry periods

VARIANTS = {
    "real": dict(uid="wm-real", title="Workbench Monitor", bucket="workbench", src="device", device="rtspark-wb01",
                 file="workbench.json"),
    "test": dict(uid="wm-synthetic", title="SYNTHETIC TEST DATA - Workbench Monitor", bucket="workbench_test",
                 src="synthetic", device="sim-wb01", file="workbench_synthetic_test.json"),
}


class Board:
    def __init__(self, v: dict):
        self.v, self.panels, self.y = v, [], 0

    # ---- queries
    def flux(self, meas: str, fields: list[str], tail: str, window: str = "v.timeRangeStart, stop: v.timeRangeStop") -> str:
        flt = " or ".join(f'r._field == "{f}"' for f in fields)
        return (f'from(bucket: "{self.v["bucket"]}")\n  |> range(start: {window})\n'
                f'  |> filter(fn: (r) => r._measurement == "workbench_{meas}" and r.data_source == "{self.v["src"]}"'
                f' and r.device_id == "{self.v["device"]}")\n  |> filter(fn: (r) => {flt})\n{tail}')

    def series(self, fields: list[str], fn: str = "mean", meas: str = "telemetry") -> str:
        # createEmpty keeps an outage visible as a gap. The window must never be shorter than the
        # 5 s telemetry period: otherwise every point would stand between empty windows and Grafana
        # would draw no line at all. 10 s always contains at least one message.
        every = "if int(v: v.windowPeriod) > 10000000000 then v.windowPeriod else 10s"
        return self.flux(meas, fields, f'  |> aggregateWindow(every: {every}, fn: {fn}, createEmpty: true)\n'
                                       '  |> keep(columns: ["_time", "_value", "_field"])')

    def latest(self, meas: str, field: str, extra: str = "") -> str:
        return self.flux(meas, [field], f'  |> last()\n{extra}  |> keep(columns: ["_time", "_value"])', "-30d")

    # ---- panels
    def add(self, kind: str, title: str, flux: str | None, x: int, w: int, h: int, desc: str, defaults: dict,
            options: dict, overrides: list | None = None, transparent: bool = False) -> None:
        p = {"id": len(self.panels) + 1, "type": kind, "title": title, "description": desc,
             "gridPos": {"x": x, "y": self.y, "w": w, "h": h}, "options": options,
             "fieldConfig": {"defaults": defaults, "overrides": overrides or []}}
        if transparent:
            p["transparent"] = True
        if flux:
            p["datasource"] = DS
            p["targets"] = [{"refId": "A", "datasource": DS, "query": flux}]
        self.panels.append(p)

    def section(self, title: str, desc: str) -> None:
        """A thin, always-open row header in capitals. Open rows keep every panel at the top level."""
        self.panels.append({"id": len(self.panels) + 1, "type": "row", "title": title, "description": desc,
                            "collapsed": False, "gridPos": {"x": 0, "y": self.y, "w": 24, "h": 1}, "panels": []})
        self.y += 1

    def stat(self, title, flux, x, w, desc, unit=None, mappings=None, steps=None, color_mode="value",
             no_value="no data", decimals=None, size=34):
        d = {"noValue": no_value, "mappings": mappings or [], "color": {"mode": "thresholds"},
             "thresholds": {"mode": "absolute", "steps": steps or [{"color": NO_DATA, "value": None}]}}
        if unit:
            d["unit"] = unit
        if decimals is not None:
            d["decimals"] = decimals
        self.add("stat", title, flux, x, w, 4, desc, d, {
            "colorMode": color_mode, "graphMode": "none", "textMode": "value", "justifyMode": "center",
            "orientation": "auto", "wideLayout": True, "showPercentChange": False, "text": {"valueSize": size},
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}})

    def chart(self, title, flux, x, w, desc, unit, names: dict[str, tuple[str, str]], thresholds=None, lo=None,
              hi=None, h=8, bars=()):
        # A faint fill under one line; not for negative scales, where it would fill up to zero.
        fill = len(names) == 1 and not bars and (lo is None or lo >= 0)
        custom = {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 12 if fill else 0,
                  "gradientMode": "opacity" if fill else "none",
                  "showPoints": "auto", "pointSize": 6, "spanNulls": False,
                  "axisPlacement": "left", "axisBorderShow": False, "axisLabel": "",
                  "axisSoftMin": lo, "axisSoftMax": hi, "thresholdsStyle": {"mode": "dashed" if thresholds else "off"}}
        # Dashed reference lines are neutral: a limit is not a state, so it gets no status colour.
        steps = [{"color": "transparent", "value": None}] + [{"color": TEXT3, "value": t} for t in thresholds or []]
        over = []
        for field, (label, color) in names.items():
            props = [{"id": "displayName", "value": label},
                     {"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]
            if field in bars:
                props += [{"id": "custom.drawStyle", "value": "bars"}, {"id": "custom.fillOpacity", "value": 70},
                          {"id": "custom.lineWidth", "value": 0}]
            over.append({"matcher": {"id": "byRegexp", "options": f"/(^|\\s){field}(\\s|$|\\{{)/"}, "properties": props})
        self.add("timeseries", title, flux, x, w, h, desc,
                 {"unit": unit, "custom": {k: v for k, v in custom.items() if v is not None},
                  "color": {"mode": "fixed", "fixedColor": ACCENT}, "thresholds": {"mode": "absolute", "steps": steps},
                  "noValue": "no data in this time range"},
                 {"tooltip": {"mode": "multi", "sort": "none"},
                  "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom", "calcs": ["lastNotNull"]}
                  if len(names) > 2 else {"showLegend": True, "displayMode": "table", "placement": "bottom",
                                          "calcs": ["lastNotNull", "min", "max"]}}, over)

    def row(self, h: int) -> None:
        self.y += h


def columns(order: dict[str, str]) -> list:
    """Grafana sorts Flux columns alphabetically; put them in this order with these names."""
    return [{"id": "organize", "options": {"indexByName": {k: i for i, k in enumerate(order)},
                                           "renameByName": order, "excludeByName": {}}}]


def value_map(pairs: dict[str, tuple[str, str]]) -> list:
    """Every mapped value has a word AND a colour, so a state is never shown by colour alone."""
    return [{"type": "value", "options": {k: {"text": t, "color": c, "index": i}
                                          for i, (k, (t, c)) in enumerate(pairs.items())}}]


ONOFF = value_map({"0": ("OFF", TEXT2), "1": ("ON", LED), "-1": ("NONE SINCE BOOT", TEXT3)})
# The state timeline fills whole bars: OFF stays dark so only ON stands out.
ONOFF_BARS = value_map({"0": ("OFF", RAISED), "1": ("ON", LED), "-1": ("NONE SINCE BOOT", HAIRLINE)})
COLOR_TEXT = {"id": "custom.cellOptions", "value": {"type": "color-text"}}


def build(v: dict) -> dict:
    b = Board(v)
    synthetic = v["src"] == "synthetic"
    text = ("### Workbench Monitor &middot; SYNTHETIC TEST DATA\n"
            "Software mock device `sim-wb01`, bucket `workbench_test`. **These values are not measurements "
            "from the RT-Spark board.**" if synthetic else
            "### Workbench Monitor\n"
            "Real board data from the RT-Spark (`rtspark-wb01`), bucket `workbench`. "
            "A missing reading is a gap, never zero.")
    b.add("text", "", None, 0, 24, 3, "", {}, {"mode": "markdown", "content": text}, transparent=True)
    b.row(3)

    # ---- current state: one number or one word per tile
    age = ('  |> map(fn: (r) => ({r with _value: float(v: int(v: now()) - int(v: r._time)) / 1000000000.0}))\n')
    b.stat("DEVICE", b.latest("status", "online"), 0, 3,
           "Last status message. The broker publishes OFFLINE (last will) when the connection is lost. "
           "Compare it with DATA AGE, which also detects a stopped ingestion service.",
           mappings=value_map({"0": ("OFFLINE", BAD), "1": ("ONLINE", GOOD)}))
    b.stat("DATA AGE", b.latest("telemetry", "seq", age), 3, 3,
           f"Time since the last telemetry message. Expected below 5-6 s; orange above {STALE_S} s means no current "
           "data, red above 60 s.",
           unit="s", decimals=0, steps=[{"color": NO_DATA, "value": None}, {"color": GOOD, "value": 0},
                                        {"color": WARN, "value": STALE_S}, {"color": BAD, "value": 60}])
    b.stat("LAST TELEMETRY",
           b.latest("telemetry", "seq", "  |> map(fn: (r) => ({r with _value: int(v: r._time) / 1000000}))\n"), 6, 4,
           "Arrival time assigned by the ingestion service (UTC in the database, shown in your time zone).",
           unit="dateTimeAsIso", color_mode="none", size=20)
    b.stat("MOVEMENT", b.latest("telemetry", "motion_active"), 10, 3, "State in the last telemetry message.",
           mappings=value_map({"0": ("STILL", GOOD), "1": ("MOVING", BAD)}))
    b.stat("FAULTS", b.latest("telemetry", "fault_count"), 13, 3,
           "Number of sensors or modules reporting a fault. Names: 'Event log' and the telemetry field 'faults'.",
           decimals=0, steps=[{"color": NO_DATA, "value": None}, {"color": GOOD, "value": 0},
                              {"color": BAD, "value": 1}])
    b.stat("LED COMMANDED", b.latest("telemetry", "indicator_commanded"), 16, 4,
           "Last accepted remote (MQTT) command since the board started.", mappings=ONOFF, size=28)
    b.stat("LED ACTUAL", b.latest("telemetry", "indicator_actual"), 20, 4,
           "Level read back from the indicator pin. It may differ from LED COMMANDED after a button press.",
           mappings=ONOFF, size=28)
    b.row(4)

    # ---- environment
    b.section("ENVIRONMENT", "Bench conditions from the AHT, AP3216C and microphone sensors.")
    b.chart("Temperature", b.series(["temperature_c"]), 0, 8, "AHT sensor, sampled every 2 s. Dashed lines: 18 and 32 C.",
            "celsius", {"temperature_c": ("Temperature", ACCENT)}, [18, 32], 15, 35)
    b.chart("Relative humidity", b.series(["humidity_pct"]), 8, 8,
            "AHT sensor, sampled every 2 s. Dashed lines: 30 and 75 %RH.", "percent",
            {"humidity_pct": ("Humidity", ACCENT)}, [30, 75], 20, 85)
    b.chart("Ambient light", b.series(["light_lux"]), 16, 8,
            "AP3216C, sampled every 2 s. Dashed line: below 50 lx the bench is too dark.", "lux",
            {"light_lux": ("Light", ACCENT)}, [50], 0)
    b.row(8)
    b.chart("Sound level", b.series(["sound_dbfs"], "max"), 0, 12,
            "Onboard microphone, 1 s RMS relative to digital full scale. Uncalibrated: not dB SPL. No audio is recorded.",
            "dB", {"sound_dbfs": ("Level (dBFS)", ACCENT)}, None, -80, 0, h=7)
    b.chart("Proximity", b.series(["proximity_raw"], "max"), 12, 12,
            "AP3216C raw counts (0-1023, larger = closer; not a distance). Dashed line: 516 = object near.", "none",
            {"proximity_raw": ("Proximity (raw counts)", ACCENT)}, [516], 0, 1023, h=7)
    b.row(7)

    # ---- movement
    b.section("MOVEMENT", "IMU peaks, events and orientation. Red markers on these charts: movement detected.")
    b.chart("Movement: peak dynamic acceleration", b.series(["motion_peak_g"], "max"), 0, 8,
            "Largest |acceleration - gravity| in each 5 s window (50 Hz samples). Dashed line: 0.12 g start threshold. "
            "An event needs 3 consecutive samples, so a single spike can cross the line without an event.", "accG",
            {"motion_peak_g": ("Peak", ACCENT)}, [0.12], 0, 0.3)
    b.chart("Movement: peak rotation rate", b.series(["motion_peak_dps"], "max"), 8, 8,
            "Largest |angular rate| in each 5 s window. Dashed line: 20 deg/s start threshold.", "rotdegs",
            {"motion_peak_dps": ("Peak", ACCENT)}, [20], 0, 40)
    b.chart("Orientation change", b.series(["tilt_deg"], "max"), 16, 8,
            "Angle between gravity now and the reference taken after the first 2 s of stillness after start-up.",
            "degree", {"tilt_deg": ("Tilt from reference", ACCENT)}, None, 0, 10)
    b.row(8)
    b.chart("Movement events", b.series(["motion_event"], "max"), 0, 8,
            "1 = movement was detected in that time step.", "none",
            {"motion_event": ("Movement detected (1 = yes)", BAD)}, None, 0, 1, bars=("motion_event",))
    b.chart("Accelerometer axes", b.series(["accel_x_g", "accel_y_g", "accel_z_g"]), 8, 8,
            "Instantaneous value at each 5 s sample.", "accG",
            {"accel_x_g": ("X", SERIES[0]), "accel_y_g": ("Y", SERIES[1]), "accel_z_g": ("Z", SERIES[2])})
    b.chart("Gyroscope axes", b.series(["gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]), 16, 8,
            "Instantaneous value at each 5 s sample. A constant offset of a few deg/s is normal.", "rotdegs",
            {"gyro_x_dps": ("X", SERIES[0]), "gyro_y_dps": ("Y", SERIES[1]), "gyro_z_dps": ("Z", SERIES[2])})
    b.row(8)

    # ---- control
    b.section("CONTROL", "Remote commands, their acknowledgments and the yellow LED they drive.")
    timeline = {"showValue": "auto", "rowHeight": 0.7, "mergeValues": True, "alignValue": "center",
                "tooltip": {"mode": "single"}, "legend": {"showLegend": False}}
    names = [{"matcher": {"id": "byRegexp", "options": f"/{f}/"},
              "properties": [{"id": "displayName", "value": n}]}
             for f, n in (("indicator_commanded", "Commanded (remote)"), ("indicator_actual", "Actual output"))]
    b.add("state-timeline", "Commanded versus actual indicator state",
          b.series(["indicator_commanded", "indicator_actual"], "last"), 0, 12, 8,
          "A difference is normal after a local button press: the last valid action wins.",
          {"mappings": ONOFF_BARS, "color": {"mode": "fixed", "fixedColor": TEXT3},
           "custom": {"fillOpacity": 90, "lineWidth": 0}}, timeline, names)
    table = {"showHeader": True, "cellHeight": "sm"}
    acks = b.flux("ack", ["cmd_id", "action", "result", "reason", "actual", "source"],
                  '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
                  '  |> group()\n  |> sort(columns: ["_time"], desc: true)\n  |> limit(n: 50)\n'
                  '  |> keep(columns: ["_time", "action", "result", "reason", "actual", "source", "cmd_id"])')
    b.add("table", "Command acknowledgments (latest 50)", acks, 12, 12, 8,
          "Every accepted or rejected command with the actual resulting state.", {}, table,
          [{"matcher": {"id": "byName", "options": "Actual state"},
            "properties": [{"id": "mappings", "value": ONOFF}, {"id": "custom.align", "value": "left"}, COLOR_TEXT]},
           {"matcher": {"id": "byName", "options": "Time"}, "properties": [{"id": "custom.width", "value": 195}]}])
    b.panels[-1]["transformations"] = columns({"_time": "Time", "action": "Action", "result": "Result",
                                               "reason": "Reason", "actual": "Actual state", "source": "Last source",
                                               "cmd_id": "Command ID"})
    b.row(8)

    # ---- reliability
    b.section("RELIABILITY", "Delivery, memory and the status-change log.")
    b.chart("Missing telemetry messages", b.series(["seq_gap"], "sum"), 0, 12,
            "Sequence numbers that never arrived. Gaps after a reboot cannot be counted.", "none",
            {"seq_gap": ("Missing messages", WARN)}, None, 0, 5, h=8, bars=("seq_gap",))
    b.chart("Free RTOS heap", b.series(["health_heap_free", "health_heap_min"], "min"), 12, 12,
            "A falling line would show a memory leak. 'Minimum' is the lowest value since start-up.", "bytes",
            {"health_heap_free": ("Free now", SERIES[0]), "health_heap_min": ("Minimum", SERIES[1])}, None, 0, h=8)
    b.row(8)
    events = b.flux("status", ["online", "moving", "faults", "indicator_source", "motion_events"],
                    '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
                    '  |> group()\n  |> sort(columns: ["_time"], desc: true)\n  |> limit(n: 50)\n'
                    '  |> keep(columns: ["_time", "online", "moving", "motion_events", "faults", "indicator_source"])')
    b.add("table", "Event log: status changes (latest 50)", events, 0, 24, 8,
          "Sent on every change (connection, movement, fault, indicator) and every 30 s.", {}, table,
          [{"matcher": {"id": "byName", "options": name},
            "properties": [{"id": "mappings", "value": value_map(m)}, {"id": "custom.align", "value": "left"},
                           COLOR_TEXT]}
           for name, m in (("Connection", {"0": ("offline", BAD), "1": ("online", GOOD)}),
                           ("Movement", {"0": ("still", TEXT2), "1": ("MOVING", BAD)}))] +
          [{"matcher": {"id": "byName", "options": "Time"}, "properties": [{"id": "custom.width", "value": 195}]}])
    b.panels[-1]["transformations"] = columns({"_time": "Time", "online": "Connection", "moving": "Movement",
                                               "faults": "Faults", "indicator_source": "LED source",
                                               "motion_events": "Total events"})
    b.row(8)

    moves = b.flux("telemetry", ["motion_events"],
                   '  |> difference(nonNegative: true)\n  |> filter(fn: (r) => r._value > 0)\n'
                   '  |> map(fn: (r) => ({_time: r._time, _value: r._value, text: "Movement detected"}))')
    return {
        "uid": v["uid"], "title": v["title"], "tags": ["bca182", v["src"]], "schemaVersion": 41, "version": 1,
        "editable": True, "style": "dark", "timezone": "browser", "refresh": "5s", "graphTooltip": 1,
        "time": {"from": "now-15m", "to": "now"},
        "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m"]},
        "annotations": {"list": [{
            "name": "Movement events", "enable": True, "iconColor": BAD, "datasource": DS,
            "filter": {"exclude": False, "ids": [p["id"] for p in b.panels if p["title"].startswith("Movement: ")
                                                 or p["title"] == "Orientation change"]},
            "target": {"refId": "Anno", "query": moves},
            "mappings": {"time": {"source": "field", "value": "_time"}, "text": {"source": "field", "value": "text"}}}]},
        "templating": {"list": []}, "links": [], "panels": b.panels,
    }


# ---- alert rules (real data only; shown in Grafana, no external notification) --------------------
def rule(uid: str, title: str, flux: str, op: str, limit: float, hold: str, no_data: str, summary: str) -> dict:
    expr = {"type": "__expr__", "uid": "__expr__"}
    return {
        "uid": uid, "title": title, "condition": "C", "for": hold, "noDataState": no_data, "execErrState": "Error",
        "annotations": {"summary": summary}, "labels": {"project": "bca182-workbench"}, "isPaused": False,
        "data": [
            {"refId": "A", "relativeTimeRange": {"from": 120, "to": 0}, "datasourceUid": DS["uid"],
             "model": {"refId": "A", "query": flux, "intervalMs": 1000, "maxDataPoints": 100}},
            {"refId": "B", "relativeTimeRange": {"from": 120, "to": 0}, "datasourceUid": "__expr__",
             "model": {"refId": "B", "type": "reduce", "expression": "A", "reducer": "last", "datasource": expr,
                       "settings": {"mode": "dropNN"}}},
            {"refId": "C", "relativeTimeRange": {"from": 120, "to": 0}, "datasourceUid": "__expr__",
             "model": {"refId": "C", "type": "threshold", "expression": "B", "datasource": expr,
                       "conditions": [{"evaluator": {"type": op, "params": [limit]}}]}}]}


def alerts() -> dict:
    b = Board(VARIANTS["real"])

    def recent(field: str, fn: str, window: str = "-2m") -> str:
        return b.flux("telemetry", [field], f'  |> {fn}()\n  |> keep(columns: ["_value"])', window)

    return {"apiVersion": 1, "groups": [{
        "orgId": 1, "name": "workbench", "folder": "Workbench", "interval": "10s", "rules": [
            rule("wm-temp-high", "Bench temperature high", recent("temperature_c", "last"), "gt", 32, "30s", "OK",
                 "The bench temperature is above 32 C."),
            rule("wm-movement", "Equipment movement detected", recent("motion_event", "max", "-30s"), "gt", 0, "0s",
                 "OK", "Movement was detected in the last 30 s."),
            rule("wm-stale", "No current telemetry", recent("seq", "count", "-30s"), "lt", 1, "0s", "Alerting",
                 "No telemetry arrived in the last 30 s: check the board, Wi-Fi, broker and ingestion service."),
            rule("wm-fault", "Sensor or module fault", recent("fault_count", "last"), "gt", 0, "10s", "OK",
                 "The board reports at least one sensor or module fault."),
        ]}]}


def outputs() -> dict[pathlib.Path, str]:
    files = {HERE / "dashboards" / v["file"]: build(v) for v in VARIANTS.values()}
    files[HERE / "provisioning" / "alerting" / "rules.json"] = alerts()
    return {p: json.dumps(obj, indent=1) + "\n" for p, obj in files.items()}


def main() -> int:
    stale = [p for p, text in outputs().items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    if "--check" in sys.argv:
        for p in stale:
            print("out of date:", p.name)
        return 1 if stale else 0
    for p, text in outputs().items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", p.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
