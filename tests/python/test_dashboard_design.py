"""Design checks for the generated Grafana dashboards (docs/design/visual_identity.md).

The restyle may move, regroup, retitle and recolour panels, but never change what is queried or how
a value is interpreted. FUNCTION_BASELINE holds digests of every query together with its data source,
unit, decimals, threshold values, axis limits, value-mapping words and table transformations, taken
from the dashboards before the redesign.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GRAFANA = ROOT / "backend" / "grafana"
FILES = {"wm-real": "workbench.json", "wm-synthetic": "workbench_synthetic_test.json"}

TOKENS = {"#0E1013", "#17191D", "#22252B", "#2E3238", "#F2F3F5", "#9AA1AB", "#5F6670", "#3FC8B8",
          "#3CC47C", "#F2A93B", "#F2555A", "#FFC93C"}
SERIES = {"#229E8F", "#4F74E8", "#C67CD4"}            # validated categorical palette (dark, on `card`)
STATUS = {"#3CC47C", "#F2A93B", "#F2555A", "#FFC93C"}
NO_DATA = "#8e8e8e"                                  # pinned by tests/python/test_tools.py

FUNCTION_BASELINE = {
    "wm-real": [
        "0b7b17bd1a4d32b1", "19b2e7aaa62664bd", "1c968e6fa71f162e", "1cc8fa8fdb220bc1",
        "46820ab4b5d274d4", "51756b27ae8eef21", "51da691094d0f2d1", "54b190790a4681e4",
        "562b9abac8cfb25b", "61c34733f3066f08", "653f656fcee8283a", "6ad906f82955662c",
        "72571a43bf4dae86", "747b7101e6cf10f2", "7dac5df151b348b5", "8299ab3cd263a29d",
        "8d3c0633f5b56f88", "9a31f03f384e7d0a", "9fee7be7d7d26ddb", "anno:0e2bc370b576a266",
        "b33d371ae462e21d", "ca595f499cf27a6c", "db1cd607571096c4", "fb2b582d7724a56f"],
    "wm-synthetic": [
        "028bd9b8a1f5ed9c", "2d7ba50d0f638694", "2f25956d09527c7e", "3345ac38a9628546",
        "49905de045d10da7", "5a6301e30a3bf4e2", "5c76f360f0a3abb7", "5c964c833095030e",
        "66cedade0d83a136", "69a4a2de9ce50b76", "74f554d5cfece600", "87d62dff673cd640",
        "8ae4c5bb8dda109e", "8e5d7dd4164b7193", "8fe6af107a089596", "a0d4c5a46869e92c",
        "a5baff7c0bb138fa", "anno:6c874263c180e273", "b43bf2555a883d25", "bc3b3a6548230f73",
        "ca9b89f00fed12ff", "d95fc1137bbb907e", "e345485f0af8a888", "f633d6fc0e512b66"],
}
BASE_SETTINGS = {"schemaVersion": 41, "version": 1, "editable": True, "style": "dark", "timezone": "browser",
                 "refresh": "5s", "time": {"from": "now-15m", "to": "now"},
                 "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m"]}, "templating": {"list": []},
                 "links": []}


def load(uid: str) -> dict:
    return json.loads((GRAFANA / "dashboards" / FILES[uid]).read_text(encoding="utf-8"))


def mapping_words(maps: list) -> list:
    return sorted((k, o["text"]) for m in maps for k, o in m.get("options", {}).items())


def function_digests(dash: dict) -> list[str]:
    """One digest per query: what is asked, where, and how the answer is read (not how it looks)."""
    out = []
    for p in dash["panels"]:
        d = p.get("fieldConfig", {}).get("defaults", {})
        custom = d.get("custom", {})
        maps = mapping_words(d.get("mappings", []))
        for o in p.get("fieldConfig", {}).get("overrides", []):
            for prop in o["properties"]:
                if prop["id"] == "mappings":
                    maps += [(o["matcher"]["options"],) + w for w in mapping_words(prop["value"])]
        for t in p.get("targets", []):
            sig = {"type": p["type"], "panel_ds": p.get("datasource"), "target": t, "unit": d.get("unit"),
                   "decimals": d.get("decimals"), "noValue": d.get("noValue"),
                   "thresholds": [s["value"] for s in d.get("thresholds", {}).get("steps", [])],
                   "axis": [custom.get("axisSoftMin"), custom.get("axisSoftMax")], "mappings": sorted(maps),
                   "transformations": p.get("transformations")}
            out.append(hashlib.sha256(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:16])
    for a in dash["annotations"]["list"]:
        sig = {k: a[k] for k in ("name", "enable", "datasource", "target", "mappings")}
        out.append("anno:" + hashlib.sha256(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:16])
    return sorted(out)


def colours(obj, path=()):
    """Yield (path, colour) for every colour string in the dashboard."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from colours(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from colours(v, path + (i,))
    elif isinstance(obj, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", obj):
        yield path, obj


@pytest.fixture(scope="module")
def generator():
    spec = importlib.util.spec_from_file_location("wm_grafana_generate", GRAFANA / "generate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generator_output_equals_committed_files(generator):
    for path, text in generator.outputs().items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name}: run python backend/grafana/generate.py"


@pytest.mark.parametrize("uid", FILES)
def test_queries_units_thresholds_and_settings_are_unchanged(uid):
    dash = load(uid)
    assert function_digests(dash) == FUNCTION_BASELINE[uid]
    assert dash["uid"] == uid
    assert {k: dash[k] for k in BASE_SETTINGS} == BASE_SETTINGS
    assert dash["tags"] == ["bca182", "device" if uid == "wm-real" else "synthetic"]


def test_namespaces_stay_separate():
    real, test = load("wm-real"), load("wm-synthetic")
    assert real["title"] == "Workbench Monitor" and test["title"].startswith("SYNTHETIC TEST DATA")
    for dash, bucket, src, other in ((real, "workbench", "device", "workbench_test"),
                                     (test, "workbench_test", "synthetic", 'bucket: "workbench")')):
        queries = [t["query"] for p in dash["panels"] for t in p.get("targets", [])]
        queries.append(dash["annotations"]["list"][0]["target"]["query"])
        assert queries and all(f'bucket: "{bucket}")' in q and f'r.data_source == "{src}"' in q for q in queries)
        assert not any(other in q for q in queries)


@pytest.mark.parametrize("uid", FILES)
def test_header_is_markdown_only(uid):
    header = load(uid)["panels"][0]
    assert header["type"] == "text" and header["options"]["mode"] == "markdown"
    content = header["options"]["content"]
    assert content.startswith("### Workbench Monitor") and not re.search(r"<[a-zA-Z/]", content)
    assert ("SYNTHETIC TEST DATA" in content) == (uid == "wm-synthetic")


@pytest.mark.parametrize("uid", FILES)
def test_only_token_colours_are_used(uid):
    dash = load(uid)
    for path, c in colours(dash):
        if c == NO_DATA:          # only as the "no data" base step of a stat tile
            panel = dash["panels"][path[1]]
            assert panel["type"] == "stat" and path[2:] == ("fieldConfig", "defaults", "thresholds", "steps", 0,
                                                            "color"), path
            continue
        assert c.upper() in TOKENS | SERIES, (path, c)


@pytest.mark.parametrize("uid", FILES)
def test_status_colours_always_come_with_words(uid):
    dash = load(uid)
    for path, c in colours(dash):
        if c.upper() not in STATUS:
            continue
        where = path[path.index("panels") + 2:] if "panels" in path else path
        # a value-mapping option ({text, color}; its text is checked below) or the movement annotation
        ok = ("options" in where and where[-1] == "color") or "annotations" in path
        if not ok and "thresholds" in where:          # number tiles: a coloured value with its unit and label
            ok = dash["panels"][path[1]]["type"] == "stat"
        if not ok and where[:2] == ("fieldConfig", "overrides") and where[-1] == "fixedColor":
            props = dash["panels"][path[1]]["fieldConfig"]["overrides"][where[2]]["properties"]
            ok = any(p["id"] == "displayName" and p["value"] for p in props)   # a named series: legend text
        assert ok, (path, c)
    for p in dash["panels"]:
        maps = list(p.get("fieldConfig", {}).get("defaults", {}).get("mappings", []))
        for o in p.get("fieldConfig", {}).get("overrides", []):
            maps += [m for prop in o["properties"] if prop["id"] == "mappings" for m in prop["value"]]
        for m in maps:
            for opt in m["options"].values():
                assert opt["text"].strip() and opt["color"], (p["title"], opt)


@pytest.mark.parametrize("uid", FILES)
def test_one_axis_per_chart_and_design_options(uid):
    dash = load(uid)
    text = json.dumps(dash)
    assert '"right"' not in text and "axisPlacement\", \"value\"" not in text
    for p in dash["panels"]:
        if p["type"] == "timeseries":
            custom = p["fieldConfig"]["defaults"]["custom"]
            assert custom["axisPlacement"] == "left" and custom["spanNulls"] is False
            assert all(o["properties"][0]["id"] == "displayName" for o in p["fieldConfig"]["overrides"])
        if p["type"] == "stat":
            assert p["options"]["graphMode"] == "none" and p["title"] == p["title"].upper()
        if p["type"] == "row":
            assert p["collapsed"] is False and p["title"] == p["title"].upper() and p["description"]
    # Top row: status tiles first, then the time-series sections.
    top = sorted((p for p in dash["panels"] if p["type"] == "stat"), key=lambda p: p["gridPos"]["x"])
    assert {p["gridPos"]["y"] for p in top} == {3} and sum(p["gridPos"]["w"] for p in top) == 24
    assert min(p["gridPos"]["y"] for p in dash["panels"] if p["type"] != "text") == 3


@pytest.mark.parametrize("uid", FILES)
def test_layout_has_no_overlaps(uid):
    cells = set()
    for p in load(uid)["panels"]:
        g = p["gridPos"]
        assert g["x"] + g["w"] <= 24
        for x in range(g["x"], g["x"] + g["w"]):
            for y in range(g["y"], g["y"] + g["h"]):
                assert (x, y) not in cells, p["title"]
                cells.add((x, y))


def test_end_to_end_titles_are_kept():
    """tests/integration/run_e2e.py looks these charts up by title."""
    titles = {p["title"] for p in load("wm-synthetic")["panels"]}
    assert {"Temperature", "Proximity", "Commanded versus actual indicator state"} <= titles
