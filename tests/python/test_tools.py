"""Upload guard, board probe, service configuration, secret exclusion and evidence analysis (no hardware)."""
import base64
import copy
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys

import pytest
import pathspec
import os

import probe_readonly as probe
import upload_guard as ug
import verify_device as vd
from test_schema import sample
from wm import manage, packages
from wm.config import ACL, SECRETS_FILE

ROOT = pathlib.Path(__file__).resolve().parents[2]
NOW = dt.datetime(2026, 11, 30, 12, 0, tzinfo=dt.timezone.utc)
GOOD = {"pass": True, "utc": (NOW - dt.timedelta(minutes=5)).isoformat(), "backup_sha256": "a" * 64}


# ---- upload guard -----------------------------------------------------------------------------
def test_guard_allows_only_the_complete_case():
    assert ug.decide("P2-HW1", "wm", GOOD, NOW)[0]


@pytest.mark.parametrize("batch,env,pre", [
    (None, "wm", GOOD), ("", "wm", GOOD), ("HW-08", "wm", GOOD), ("P2-HW1", "wm_check", GOOD),
    ("P2-HW1", "wm_storage", GOOD), ("TEST-NOHW", "wm", GOOD), ("P2-HW1", "wm", None), ("P2-HW1", "wm", {}),
    ("P2-HW1", "wm", {**GOOD, "pass": False}), ("P2-HW1", "wm", {**GOOD, "pass": "yes"}),
    ("P2-HW1", "wm", {**GOOD, "backup_sha256": None}), ("P2-HW1", "wm", {**GOOD, "utc": "garbage"}),
    ("P2-HW1", "wm", {**GOOD, "utc": None}),
    ("P2-HW1", "wm", {**GOOD, "utc": (NOW - dt.timedelta(minutes=21)).isoformat()}),
    ("P2-HW1", "wm", {**GOOD, "utc": (NOW + dt.timedelta(minutes=1)).isoformat()}),
    ("P2-HW1", "wm", {**GOOD, "utc": "2026-11-30T11:59:00"})])       # no time zone
def test_guard_refuses_everything_else(batch, env, pre):
    assert not ug.decide(batch, env, pre, NOW)[0]


def test_guard_requires_the_reviewed_image():
    pin = {"batch": "P2-HW1", "env": "wm", "elf_sha256": "b" * 64, "sectors": [0, 1, 2, 3, 4]}
    assert ug.check_pin("P2-HW1", "wm", "b" * 64, pin)[0]
    for env, sha, p in (("wm", "c" * 64, pin), ("wm", None, pin), ("wm", "b" * 64, None), ("wm", None, {"env": "wm"}),
                        ("wm_storage", "b" * 64, pin)):
        assert not ug.check_pin("P2-HW1", env, sha, p)[0]
    assert "P2-HW1" in ug.PIN_REQUIRED and "P2-STORAGE" in ug.PIN_REQUIRED
    assert not ug.check_pin("P2-HW1", "wm", "b" * 64, {**pin, "sectors": [0, 1, 2, 3, 4, 5]})[0]
    assert not ug.check_pin("P2-HW1", "wm", "b" * 64, {**pin, "batch": "P2-STORAGE"})[0]


def test_p2_hw2_needs_its_own_pin_backup_and_single_attempt(tmp_path):
    """The UI + broker-discovery image: same rules as P2-HW1 (sectors 0-4, reviewed ELF, one attempt)."""
    pin = {"batch": "P2-HW2", "env": "wm", "elf_sha256": "d" * 64, "sectors": [0, 1, 2, 3, 4]}
    assert "P2-HW2" in ug.PIN_REQUIRED and ug.BATCH_ENVS["P2-HW2"] == {"wm"}
    assert ug.decide("P2-HW2", "wm", GOOD, NOW)[0] and not ug.decide("P2-HW2", "wm_check", GOOD, NOW)[0]
    assert ug.check_pin("P2-HW2", "wm", "d" * 64, pin)[0]
    assert not ug.check_pin("P2-HW2", "wm", "d" * 64, {**pin, "sectors": [0, 1, 2, 3, 4, 5]})[0]
    assert not ug.check_pin("P2-HW2", "wm", "d" * 64, {**pin, "batch": "P2-HW1"})[0]     # the old pin never fits
    assert not ug.check_pin("P2-HW2", "wm", "e" * 64, pin)[0]
    # Use temporary records: a public checkout must not depend on private hardware evidence.
    assert ug.reserve_upload(tmp_path, "P2-HW1", "b" * 64)[0]
    old_record = tmp_path / "consumed_P2-HW1.json"
    before = old_record.read_bytes()
    assert ug.reserve_upload(tmp_path, "P2-HW2", "d" * 64)[0] and not ug.reserve_upload(tmp_path, "P2-HW2", "d" * 64)[0]
    # P2-HW1 stays used and unchanged when a different batch consumes its approval.
    assert old_record.read_bytes() == before
    assert not ug.reserve_upload(tmp_path, "P2-HW1", "b" * 64)[0]


def test_every_environment_uses_the_guard_and_never_arduino():
    ini = (ROOT / "platformio.ini").read_text(encoding="utf-8")
    assert "post:tools/build/upload_guard.py" in ini.split("[env:")[0]
    assert len(re.findall(r"^extra_scripts", ini, re.M)) == 1         # no environment replaces the list
    assert re.findall(r"^framework\s*=\s*(\S+)", ini, re.M) == ["stm32cube"]


def test_backup_must_exist_and_match_in_private_images(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    backup = images / "backup.bin"
    data = b"\xff" * (1024 * 1024)
    pre = {"backup_file": "images/backup.bin", "backup_sha256": hashlib.sha256(data).hexdigest()}
    assert not ug.check_backup(tmp_path, pre)[0]
    backup.write_bytes(data)
    assert ug.check_backup(tmp_path, pre)[0]
    backup.write_bytes(b"x" * len(data))
    assert not ug.check_backup(tmp_path, pre)[0]
    backup.write_bytes(data[:-1])
    assert not ug.check_backup(tmp_path, pre)[0]
    assert not ug.check_backup(tmp_path, {**pre, "backup_file": "../elsewhere.bin"})[0]


def test_hardware_batch_is_consumed_before_first_attempt(tmp_path):
    assert ug.reserve_upload(tmp_path, "P2-HW1", "a" * 64)[0]
    assert not ug.reserve_upload(tmp_path, "P2-HW1", "a" * 64)[0]
    assert not ug.reserve_upload(tmp_path, "P2-HW1", "b" * 64)[0]


# ---- board probe -------------------------------------------------------------------------------
PROBE_TEXT = "0xe0042000: 10076413\n0x1fff7a22: 0400\n0x08000000: 20020000 08001235\n0x1fff7a10: 12345678 11223344 55667788\n"


def test_probe_needs_approval_and_is_read_only(capsys):
    assert probe.main([]) == 2
    assert "STOP" in capsys.readouterr().out
    cmd = probe.openocd_cmd("x.bin")
    commands = " ; ".join(b for a, b in zip(cmd, cmd[1:]) if a == "-c")
    for word in ("halt", "erase", "program", "write_image", "load_image", "reset run", "reset init", "mww", "flash "):
        assert word not in commands
    assert "reset_config none" in commands and "dump_image" in commands


def test_probe_fails_closed():
    assert all(probe.evaluate(1, 0, PROBE_TEXT, 1 << 20).values())
    for args in ((0, 0, PROBE_TEXT, 1 << 20), (2, 0, PROBE_TEXT, 1 << 20), (1, 1, PROBE_TEXT, 1 << 20),
                 (1, None, "", None), (1, 0, PROBE_TEXT, 1000), (1, 0, PROBE_TEXT, None),
                 (1, 0, PROBE_TEXT.replace("6413", "6419"), 1 << 20), (1, 0, PROBE_TEXT.replace("0400", "0200"), 1 << 20),
                 (1, 0, PROBE_TEXT.replace(" 08001235", ""), 1 << 20),
                 (1, 0, PROBE_TEXT.replace("20020000", "ffffffff"), 1 << 20),
                 (1, 0, PROBE_TEXT.replace("08001235", "08001234"), 1 << 20)):
        assert not all(probe.evaluate(*args).values())


# ---- service configuration -----------------------------------------------------------------------
def test_broker_config_is_authenticated_and_local_by_default():
    conf = manage.mosquitto_conf(None)
    assert "allow_anonymous false" in conf and "password_file" in conf and "acl_file" in conf
    assert re.findall(r"^listener .*$", conf, re.M) == ["listener 1883 127.0.0.1"]
    lan = manage.mosquitto_conf("192.168.77.104")
    assert re.findall(r"^listener .*$", lan, re.M) == ["listener 1883 127.0.0.1", "listener 1883 192.168.77.104"]


@pytest.mark.parametrize("ip", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "169.254.1.1", "255.255.255.255", "", "abc",
                                "192.168.77.1\nlistener 1884", "::1", "26.11.11.178"])
def test_the_broker_never_listens_on_other_addresses(ip):
    with pytest.raises(SystemExit):
        manage.mosquitto_conf(ip or "x")


def test_password_hashes():
    line = manage.password_line("wm-device", "secret")
    user, rest = line.split(":", 1)
    _, kind, rounds, salt, digest = rest.split("$")
    assert user == "wm-device" and kind == "7" and "secret" not in line
    assert base64.b64decode(digest) == hashlib.pbkdf2_hmac("sha512", b"secret", base64.b64decode(salt), int(rounds), 64)
    assert manage.password_line("u", "p") != manage.password_line("u", "p")     # random salt


def test_acl_file_contains_exactly_the_table():
    text = manage.acl_text()
    assert re.findall(r"^user (\S+)$", text, re.M) == list(ACL)
    assert len(re.findall(r"^topic ", text, re.M)) == sum(len(r) + len(w) for r, w in ACL.values())
    assert not re.search(r"^(pattern|topic readwrite)", text, re.M)


def test_stop_ignores_processes_it_did_not_start(tmp_path, monkeypatch):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        monkeypatch.setattr(manage, "PIDS", tmp_path / "pids.json")
        ident = manage._identity(p._handle)
        for entry in ({"pid": p.pid, "image": "C:\\other.exe", "created": ident[1]},
                      {"pid": p.pid, "image": ident[0], "created": ident[1] + 1}):      # reused process id
            (tmp_path / "pids.json").write_text(json.dumps({"x": entry}))
            assert not manage.running("x") and not manage.stop_one("x")
            assert p.poll() is None
        (tmp_path / "pids.json").write_text(json.dumps({"x": {"pid": p.pid, "image": ident[0], "created": ident[1]}}))
        assert manage.running("x") and manage.stop_one("x")
        p.wait(5)
        assert not manage.running("x")
    finally:
        p.kill()


def test_header_generation_escapes_everything():
    text = manage.header_text('My "Wi\\Fi"??/', "pässword12", "192.168.1.5", "m")
    assert '#define WM_WIFI_SSID "My \\042Wi\\134Fi\\042\\077\\077/"' in text
    assert '"p\\303\\244ssword12"' in text and all(ord(ch) < 127 for ch in text)
    for ssid, pw in (("", "12345678"), ("x" * 33, "12345678"), ("ok", "short"), ("ok", "x" * 33)):
        with pytest.raises(SystemExit):
            manage.header_text(ssid, pw, "192.168.1.5", "m")


def test_packages_are_pinned_to_official_https_downloads():
    hosts = {"mosquitto": "https://mosquitto.org/", "influxdb": "https://dl.influxdata.com/",
             "grafana": "https://dl.grafana.com/"}
    for name, (url, digest, _) in packages.PACKAGES.items():
        assert url.startswith(hosts[name]) and re.fullmatch(r"[0-9a-f]{64}", digest)


def test_a_corrupt_download_is_never_accepted(tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"corrupted")
    monkeypatch.setattr(packages, "DL", tmp_path / "dl")

    class Response:
        status = 200

        def __init__(self):
            self.f = open(src, "rb")

        def read(self, n=-1):
            return self.f.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.f.close()

    monkeypatch.setattr(packages.urllib.request, "urlopen", lambda *_a, **_k: Response())
    with pytest.raises(SystemExit):
        packages.download("https://example.invalid/file.bin", "0" * 64, attempts=3)
    assert not (tmp_path / "dl" / "file.bin").exists()
    good = hashlib.sha256(b"corrupted").hexdigest()
    assert packages.download("https://example.invalid/file.bin", good, attempts=3).read_bytes() == b"corrupted"


def test_generated_grafana_files_are_current_and_separate():
    r = subprocess.run([sys.executable, "backend/grafana/generate.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    folder = ROOT / "backend" / "grafana"
    real = (folder / "dashboards" / "workbench.json").read_text(encoding="utf-8")
    test = (folder / "dashboards" / "workbench_synthetic_test.json").read_text(encoding="utf-8")
    assert "workbench_test" not in real and "synthetic" not in real.lower()
    assert 'bucket: \\"workbench\\"' not in test and json.loads(test)["title"].startswith("SYNTHETIC TEST DATA")
    assert "workbench_test" not in (folder / "provisioning" / "alerting" / "rules.json").read_text(encoding="utf-8")
    ds = (folder / "provisioning" / "datasources" / "influxdb.yaml").read_text(encoding="utf-8")
    assert re.findall(r"token: (.*)", ds) == ["$WM_INFLUX_READ_TOKEN"]
    for p in json.loads(real)["panels"]:
        assert p["type"] == "text" or (p["title"] and p["description"])
        for t in p.get("targets", []):                # shorter windows would leave the charts without lines
            if "aggregateWindow" in t["query"]:
                assert "> 10000000000 then v.windowPeriod else 10s" in t["query"]
        if p["type"] == "state-timeline":             # threshold colours would hide the ON/OFF texts
            assert p["fieldConfig"]["defaults"]["color"]["mode"] == "fixed"
        if p["type"] == "stat":
            assert p["options"]["reduceOptions"]["fields"] == ""
        if p["type"] == "stat":                       # "no data" uses the base colour: it must never look healthy
            assert p["fieldConfig"]["defaults"]["thresholds"]["steps"][0] == {"color": "#8e8e8e", "value": None}


# ---- secrets and publishable files -----------------------------------------------------------------
@pytest.fixture(scope="module")
def git_view(tmp_path_factory):
    """Apply the root .gitignore without creating or modifying any Git repository."""
    spec = pathspec.GitIgnoreSpec.from_lines((ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
    files = []
    for folder, dirs, names in os.walk(ROOT):
        rel = pathlib.Path(folder).relative_to(ROOT)
        dirs[:] = [d for d in dirs if d != ".git" and ((rel / d).as_posix() == "evidence/hardware" or
                   not spec.match_file((rel / d).as_posix() + "/"))]
        for name in names:
            path = (rel / name).as_posix()
            if not spec.match_file(path):
                files.append(path)
    return spec, files


@pytest.mark.parametrize("path", [
    "secrets/backend.local.json", "secrets/mosquitto.passwd", "secrets/mosquitto.acl", "include/wm_secrets.h",
    "x.env", ".env", "CLAUDE.md", "claude.md", ".claude/settings.json", "BCA182 - Project 2.pdf", ".pio/build/wm/firmware.elf",
    ".venv/pyvenv.cfg", ".tools/dl/x.zip", ".runtime/influxdb/influxd.bolt", "docs/board.jpg", "serial.log",
    "evidence/hardware/preflight_latest.json", "evidence/hardware/images/backup.bin",
    "evidence/hardware/images/backup.public.json",
    "evidence/hardware/20261130T000000Z_sensors.json", "evidence/raw/x.json", "backend/wm/__pycache__/x.pyc"])
def test_private_and_generated_files_are_ignored(git_view, path):
    spec, _ = git_view
    assert spec.match_file(path)


def test_needed_files_are_publishable(git_view):
    _, files = git_view
    for f in ("platformio.ini", "boards/rt_spark_f407zg.json", "boards/ldscripts/rt_spark_f407zg.ld",
              "include/FreeRTOSConfig.h", "include/wm_secrets.example.h", "lib/lwip/src/apps/mqtt/mqtt.c",
              "lib/lwip/COPYING", "lib/FreeRTOS-Kernel/src/tasks.c", "src/app/app_main.c", "backend/wm/ingest.py",
              "backend/grafana/dashboards/workbench.json", "workbench.ps1", ".gitignore",
              "evidence/hardware/README.md"):
        assert f in files, f


def test_reviewed_hardware_results_are_included_in_secret_scan(git_view):
    _, files = git_view
    for result in (ROOT / "evidence/hardware").glob("*.public.json"):
        assert result.relative_to(ROOT).as_posix() in files


def private_matches(path, text, values, ssids):
    """Number of private values in a file. A short Wi-Fi name can be part of an ordinary word, so it
    is skipped only in the unmodified third-party code under lib/. Returns a count, never a value."""
    vendored = path.startswith("lib/")
    return sum(v in text for v in values) + sum(
        s in text for s in ssids if not (vendored and len(s) < 8))


def test_private_matches_only_relaxes_short_wifi_names_in_vendored_code():
    secrets, short, long = {"a-real-password"}, {"abcd"}, {"LongNetworkName"}
    for path in ("lib/lwip/src/x.c", "docs/report.md", "src/app/x.c"):
        assert private_matches(path, "x a-real-password y", secrets, short) == 1
        assert private_matches(path, "x LongNetworkName y", secrets, long) == 1
    assert private_matches("lib/lwip/src/x.c", "xabcdx", secrets, short) == 0
    assert private_matches("docs/report.md", "xabcdx", secrets, short) == 1
    assert private_matches("library.md", "xabcdx", secrets, short) == 1


def test_no_secret_value_or_private_path_is_publishable(git_view):
    _, files = git_view
    values, ssids = set(), set()

    def collect(v):
        if isinstance(v, dict):
            for x in v.values():
                collect(x)
        elif isinstance(v, str) and len(v) >= 12:
            values.add(v)

    if SECRETS_FILE.exists():
        collect(json.loads(SECRETS_FILE.read_text(encoding="utf-8")))
    header = ROOT / "include" / "wm_secrets.h"
    if header.exists():
        provisioned = header.read_text(encoding="utf-8")
        values |= set(re.findall(r'PASS "([^"]+)"', provisioned))
        ssids |= set(re.findall(r'SSID "([^"]+)"', provisioned))
    home = str(pathlib.Path.home())
    private = values | {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}
    for f in files:
        text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        count = private_matches(f, text, private, ssids)
        assert count == 0, f"{f} contains {count} private value(s)"
        assert not re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", text), f


# ---- evidence analysis ---------------------------------------------------------------------------------
def run_rows(seqs, boot="0a1b2c3d", t0=0.0):
    out = []
    for s in seqs:
        m = copy.deepcopy(sample("telemetry_valid"))
        m.update(seq=s, boot_id=boot)
        out.append((t0 + s * 5.0, m))
    return out


def test_continuity_counts_losses_duplicates_and_resets():
    r = vd.analyse_continuity(run_rows(range(1, 367)), 1830, 0, 366, 0)
    assert r["pass"] and r["missing"] == 0 and r["expected_by_sequence"] == r["expected_by_clock"] == 366
    rows = run_rows([s for s in range(1, 367) if s not in (10, 11, 50)] + [366])
    r = vd.analyse_continuity(rows, 1830, 1, 363, 0)
    assert (r["missing"], r["duplicates"], r["received_unique"]) == (3, 1, 363) and r["pass"]
    assert [(g["after_seq"], g["missing"]) for g in r["gaps"]] == [(9, 2), (49, 1)]
    r = vd.analyse_continuity(run_rows(range(1, 200)) + run_rows(range(1, 160), "ffffffff", 1010), 1830, 1, 358, 0)
    assert r["resets"] == 1 and not r["pass"] and r["health_change"] is None


@pytest.mark.parametrize("rows,dur,stored", [
    (range(1, 361), 1799.0, 360), ([], 1830, 0), (range(1, 300), 1830, 299),          # short, empty, lost at the end
    ([s for s in range(1, 367) if s % 20], 1830, 348), (range(1, 367), 1830, 365), (range(1, 367), 1830, None)])
def test_continuity_failures(rows, dur, stored):
    assert not vd.analyse_continuity(run_rows(rows), dur, 0, stored, 0)["pass"]


def serial_log(tasks=vd.TASKS, extra="", loops=(500, 1000, 1500), stack=100):
    out = ["2026-11-30T00:00:00Z\t[0] #BOOT,fw=wm-monitor,ver=1.0.0,reset=power-on,boot_id=0a1b2c3d"]
    for index, n in enumerate(loops, 1):
        out += [f"t\t[1] #TASK,{t},prio=3,stack_free_words={stack},cpu_permille=5" for t in tasks]
        out.append(f"t\t[{index * 10000}] #TIMING,sensor_loops={n},period_us=19900..20100,late_max_us=300,work_max_us=900")
    return "\n".join(out) + "\n" + extra


def test_serial_analysis():
    assert vd.analyse_serial(serial_log())["pass"]
    for bad in ("", serial_log(tasks=vd.TASKS[:-1]), serial_log(extra="t\t#FATAL,hardfault\n"), serial_log(stack=10),
                serial_log(extra="t\t#ID,fw=wm-monitor,boot_id=ffffffff\n"), serial_log(loops=(500, 600, 700)),
                serial_log(loops=(500,)), serial_log(extra="# disconnected port=COM3\n")):
        assert not vd.analyse_serial(bad)["pass"]


def test_serial_rate_uses_elapsed_time_not_number_of_reports():
    text = serial_log(loops=(500, 1500)).replace("[20000] #TIMING", "[30000] #TIMING")
    assert vd.analyse_serial(text)["sensor_hz"] == 50
    assert vd.analyse_serial(text)["pass"]
    assert not vd.analyse_serial(text.replace("[30000] #TIMING", "[50000] #TIMING"))["pass"]


def test_serial_analysis_includes_task_names_containing_spaces():
    timer = "t\t[30000] #TASK,Tmr Svc,prio=6,stack_free_words=221,cpu_permille=0\n"
    result = vd.analyse_serial(serial_log(extra=timer))
    assert result["tasks"]["Tmr Svc"]["stack_free_words_min"] == 221
    assert result["pass"]
    # Previously this low-stack task was silently omitted and the analysis passed.
    assert not vd.analyse_serial(serial_log(extra=timer.replace("words=221", "words=12")))["pass"]


def test_continuity_does_not_pass_dead_sensors_or_observer_disconnect():
    rows = run_rows(range(1, 367))
    rows[10][1]["valid"]["env"] = False
    rows[10][1]["faults"] = ["aht"]
    assert not vd.analyse_continuity(rows, 1830, 0, 366, 0)["pass"]
    assert not vd.analyse_continuity(run_rows(range(1, 367)), 1830, 0, 366, 1)["pass"]


def test_real_hardware_procedures_require_approval():
    for proc in ("sensors", "control", "latency", "recovery", "continuity"):
        assert vd.main([proc]) == 2


def test_an_interrupted_sensor_session_keeps_its_results(monkeypatch):
    saved = []
    monkeypatch.setattr(vd, "save", lambda name, ns, result: saved.append(result) or 1)
    monkeypatch.setattr(vd.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
    good = {"step": "temperature", "pass": True}
    for error in (KeyboardInterrupt, EOFError):
        def steps_then_stop(_ns, steps):
            steps.append(good)
            raise error
        monkeypatch.setattr(vd, "_run_sensor_steps", steps_then_stop)
        assert vd.p_sensors(vd.TEST, None) == 1
        r = saved.pop()
        assert r["steps"] == [good] and r["complete"] is False and r["pass"] is False

    def all_steps(_ns, steps):
        steps.extend({"step": n, "pass": True} for n, _, _ in vd.sensor_steps())

    monkeypatch.setattr(vd, "_run_sensor_steps", all_steps)
    for answer, ok in (("y", True), ("s", False), ("n", False)):
        monkeypatch.setattr("builtins.input", lambda _p, a=answer: a)
        vd.p_sensors(vd.TEST, None)
        r = saved.pop()
        assert r["complete"] is True and r["pass"] is ok       # "not checked" never counts as passed


def test_light_check_needs_a_lit_baseline():
    judge = next(j for n, _, j in vd.sensor_steps() if n == "light, run 1")

    def lux(*values):
        return [{"light_lux": v} for v in values]

    assert not judge(lux(0.0, 0.0), lux(0.0))[0]              # already covered: nothing can fall
    assert not judge(lux(1.9), lux(0.0))[0]
    assert judge(lux(2.0), lux(1.0))[0] and not judge(lux(2.0), lux(1.1))[0]
    assert judge(lux(6.5, 6.6), lux(6.0, 0.0))[0]


def test_partial_retest_is_never_saved_as_the_full_procedure(monkeypatch):
    saved = []
    monkeypatch.setattr(vd, "save", lambda name, ns, result: saved.append((name, result)) or 1)
    monkeypatch.setattr(vd.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda _p: "y")
    monkeypatch.setattr(vd, "_run_sensor_steps", lambda _ns, steps, chosen: steps.extend(
        {"step": n, "pass": True} for n, _, _ in chosen))
    vd.p_sensors(vd.TEST, type("Args", (), {"only": "light, movement event, DOWN key"})())
    name, r = saved.pop()
    assert name == "sensors_retest" and r["complete"] and r["pass"] and r["scope"].startswith("PARTIAL RETEST")
    assert [s["step"] for s in r["steps"]] == ["light, run 1", "light, run 2 (repeatability)",
                                               "movement event (gyroscope and accelerometer)"]
    assert len(r["operator_observations"]) == 1 and r["operator_observations"][0]["observation"].startswith("DOWN key")
    for bad in ("", " , ", "light,unknown"):
        with pytest.raises(SystemExit):
            vd.p_sensors(vd.TEST, type("Args", (), {"only": bad})())
    assert not saved


def test_no_operator_means_not_observed(monkeypatch):
    def end_of_input(_p):
        raise EOFError

    monkeypatch.setattr("builtins.input", end_of_input)
    for tty in (True, False):
        monkeypatch.setattr(vd.sys, "stdin", type("In", (), {"isatty": lambda self, t=tty: t})())
        assert vd.operator_ready("?") is False


def test_sensor_judges_need_a_real_change():
    base = [sample("telemetry_valid") for _ in range(3)]
    for m in base:
        m["motion"]["event"] = False

    def changed(**kw):
        m = copy.deepcopy(base[0])
        motion = kw.pop("motion", {})
        m.update(kw)
        m["motion"].update(motion)
        return [m]

    good = [changed(temperature_c=28.0), changed(humidity_pct=70.0), changed(light_lux=10.0), changed(light_lux=10.0),
            changed(proximity_raw=800), changed(proximity_raw=800), changed(motion={"events": 3}),
            changed(accel_g=[0.7, 0, 0.7], motion={"tilt_deg": 45.0}), changed(sound_dbfs=-30.0)]
    missing = [copy.deepcopy(sample("telemetry_invalid_sensors"))]
    missing[0]["motion"]["events"] = 2
    for (name, _, judge), act in zip(vd.sensor_steps(), good, strict=True):
        assert judge(base, act)[0], name
        assert not judge(base, base)[0], name                 # nothing changed
        assert not judge([], act)[0] and not judge(base, [])[0], name
        assert not judge(base, missing)[0], name              # an invalid sensor can never pass


def test_sensor_steps_wait_for_steady_light_and_a_still_board():
    """2026-12-03 retest: light baselines were 0 lux and the movement baseline began ~3 s after the hand left."""
    def msg(lux=50.0, event=False, active=False):
        return {"light_lux": lux, "motion": {"event": event, "active": active}}
    assert not vd.start_condition("light, run 1", [msg()])[0]                     # too few messages
    assert not vd.start_condition("light, run 1", [msg(0.0), msg(0.0)])[0]
    assert not vd.start_condition("light, run 1", [msg(40.0), msg(1.5)])[0]        # one reading too low
    assert vd.start_condition("light, run 2 (repeatability)", [msg(6.0), msg(7.0)])[0]
    assert not vd.start_condition("movement event (gyroscope and accelerometer)", [msg(), msg(event=True)])[0]
    assert not vd.start_condition("movement event (gyroscope and accelerometer)", [msg(active=True), msg()])[0]
    assert vd.start_condition("movement event (gyroscope and accelerometer)", [msg(0.0), msg(0.0)])[0]  # light irrelevant
    assert vd.start_condition("temperature and humidity (breathe on U8)", [msg(0.0), msg(event=True)])[0]


def test_sensor_step_start_uses_only_telemetry_after_enter():
    """The 2026-12-03 movement baseline passed the start check on two older still messages; the message
    reporting the movement at the moment of Enter arrived two seconds later."""
    src = (ROOT / "tools" / "hw" / "verify_device.py").read_text(encoding="utf-8")
    assert vd.START_FRESH_S >= 5.0                                # one full telemetry window after Enter
    assert "rec.since(max(time.time() - 11, t_enter + START_FRESH_S))" in src
