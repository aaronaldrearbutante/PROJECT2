"""Security boundaries of the independent Git publication audit."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import audit_publication as audit


@pytest.mark.parametrize("path", [
    "private/photo.png", "secrets/backend.local.json", "include/wm_secrets.h",
    "evidence/hardware/images/backup.public.json", "evidence/raw/result.public.json",
    "docs/assignment.PDF", "docs/board.jpg", ".env.production", ".claude/settings.json",
    "docs/BCA182_Project2_Repo_Files/evidence/hardware/demo-20261205/capture.webp",
])
def test_forced_staging_cannot_make_private_paths_publishable(path):
    assert audit.forbidden(path)


def test_only_the_reviewed_final_report_pdf_is_publishable():
    assert not audit.forbidden("docs/BCA182_Project2_Lab_Report_Final.pdf")
    assert audit.forbidden("docs/BCA182_Project2_Lab_Report.pdf")
    assert audit.forbidden("docs/BCA182 - Project 2.pdf")


@pytest.mark.parametrize("ref", [None, "main"])
def test_history_scope_uses_the_selected_outgoing_ref(tmp_path, monkeypatch, ref):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(audit, "private_values", lambda: (set(), set()))
    monkeypatch.setattr(audit, "candidates", lambda: iter(()))
    monkeypatch.setattr(sys, "argv", ["audit_publication.py", "--history"] + (["--ref", ref] if ref else []))
    calls = []

    def fake_git(*args):
        calls.append(args)
        if args[0] == "rev-list":
            return b""
        if args[0] == "ls-files":
            return b""
        raise AssertionError(args)

    monkeypatch.setattr(audit, "git", fake_git)
    assert audit.main() == 0
    scope = ref or "--all"
    assert ("rev-list", "--objects", scope) in calls
    assert ("rev-list", scope) in calls


def test_actual_address_scan_does_not_match_another_host_prefix():
    values = {b"192.168.77.1"}
    assert audit.scan(b"host=192.168.77.1:1883", "docs/setup.md", values, set()) == 1
    assert audit.scan(b"host=192.168.77.104", "docs/setup.md", values, set()) == 0


def test_passwords_are_checked_even_in_vendored_code():
    assert audit.scan(b"example-private-pass", "lib/source.c", {b"example-private-pass"}, set()) == 1


def test_public_hardware_derivatives_are_scanned_without_a_git_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    (tmp_path / ".gitignore").write_text(
        "evidence/hardware/**\n!evidence/hardware/\n!evidence/hardware/**/*.public.json\n")
    hw = tmp_path / "evidence/hardware"
    hw.mkdir(parents=True)
    (hw / "result.public.json").write_text('{"private":"example-private-pass"}')
    (hw / "raw.json").write_text("{}")
    files = list(audit.candidates())
    assert "evidence/hardware/result.public.json" in files
    assert "evidence/hardware/raw.json" not in files
    assert audit.scan((hw / "result.public.json").read_bytes(), files[0], {b"example-private-pass"}, set()) == 1
