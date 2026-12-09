"""Tests for the actual starter's update confirmation and fallback dispatch."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _load_launcher():
    spec = importlib.util.spec_from_file_location(
        "videobatch_first_start_launcher_test", ROOT / "scripts" / "debug_launcher.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_normal_ui_ready_confirms_pending_update(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_launcher()
    install = tmp_path / "install"
    install.mkdir()
    (tmp_path / ".install.update_pending.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(launcher, "ROOT", install)
    monkeypatch.setattr(launcher, "_tail", lambda *_: "UI_READY pid=100")
    monkeypatch.setattr(launcher, "_ready_pid", lambda *_: 100)
    observations = []

    def confirm(root, *, normal_ui_ready):
        observations.append((root, normal_ui_ready))
        return "confirmed"

    with patch("videobatch_fast.updates.finish_local_update_first_start", side_effect=confirm):
        assert launcher._finish_local_update_boot(Path("bootstrap.log"), started=True) is None
    assert observations == [(install, True)]


def test_failed_boot_rolls_back_and_restarts_only_once(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_launcher()
    install = tmp_path / "install"
    install.mkdir()
    (tmp_path / ".install.update_pending.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(launcher, "ROOT", install)
    monkeypatch.setattr(launcher, "_tail", lambda *_: "")
    monkeypatch.setattr(launcher, "_ready_pid", lambda *_: None)
    calls = []
    monkeypatch.delenv("VIDEOBATCH_UPDATE_ROLLBACK_RETRY", raising=False)

    def rollback(root, *, normal_ui_ready):
        calls.append((root, normal_ui_ready))
        return "restored"

    def restart(args, **kwargs):
        assert args[1] == str(install / "scripts" / "debug_launcher.py")
        assert kwargs["env"]["VIDEOBATCH_UPDATE_ROLLBACK_RETRY"] == "1"
        return SimpleNamespace(returncode=0)

    with (
        patch("videobatch_fast.updates.finish_local_update_first_start", side_effect=rollback),
        patch.object(launcher.subprocess, "run", side_effect=restart),
    ):
        assert launcher._finish_local_update_boot(None, started=False) == 0
        monkeypatch.setenv("VIDEOBATCH_UPDATE_ROLLBACK_RETRY", "1")
        assert launcher._finish_local_update_boot(None, started=False) == 79
    assert calls == [(install, False), (install, False)]


def test_safe_mode_is_not_accepted_as_update_first_start(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_launcher()
    install = tmp_path / "install"
    install.mkdir()
    (tmp_path / ".install.update_pending.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(launcher, "ROOT", install)
    monkeypatch.setattr(launcher, "_tail", lambda *_: "Qt im sicheren Startmodus öffnen")
    monkeypatch.setattr(launcher, "_ready_pid", lambda *_: 900)
    monkeypatch.setattr(launcher, "_process_exists", lambda *_: False)
    monkeypatch.setenv("VIDEOBATCH_UPDATE_ROLLBACK_RETRY", "1")
    observed = []
    def rollback(root, *, normal_ui_ready):
        observed.append(normal_ui_ready)
        return "restored"
    with patch("videobatch_fast.updates.finish_local_update_first_start", side_effect=rollback):
        assert launcher._finish_local_update_boot(None, started=True) == 79
    assert observed == [False]


def test_normal_safe_mode_without_update_is_not_terminated(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_launcher()
    install = tmp_path / "install"
    install.mkdir()
    monkeypatch.setattr(launcher, "ROOT", install)
    monkeypatch.setattr(launcher, "_tail", lambda *_: "Qt im sicheren Startmodus öffnen")
    with patch.object(launcher.os, "kill", side_effect=AssertionError("must not stop ordinary safe mode")):
        assert launcher._finish_local_update_boot(None, started=True) is None


def _startup_fixture(tmp_path: Path) -> Path:
    import shutil

    root = tmp_path / "install"
    (root / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "STARTEN.sh", root / "STARTEN.sh")
    (root / "scripts" / "user_diagnostics.py").write_text(
        'import sys\nassert sys.dont_write_bytecode\nassert sys.argv[1:] == ["--brief"]\nprint("CHECK_ONLY")\n',
        encoding="utf-8",
    )
    (root / "scripts" / "debug_launcher.py").write_text(
        'import sys\nprint("NORMAL", *sys.argv[1:])\n', encoding="utf-8"
    )
    (tmp_path / ".install.independent_start.py").write_text(
        'import sys\nprint("RESCUE", *sys.argv[2:])\n', encoding="utf-8"
    )
    return root


def _run_start(root: Path, *args: str, interpreter: str | None = None):
    import os
    import subprocess
    import sys

    return subprocess.run(
        ["bash", str(root / "STARTEN.sh"), *args],
        env={**os.environ, "VIDEOBATCH_BOOTSTRAP_PYTHON": interpreter or sys.executable},
        capture_output=True, text=True, timeout=10, check=False,
    )


def test_start_help_does_not_require_python_or_launch(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    result = _run_start(root, "--help", interpreter="nonexistent-videobatch-python")
    assert result.returncode == 0
    assert "--check" in result.stdout
    assert "RESCUE" not in result.stdout


def test_read_only_check_uses_existing_diagnostics_not_rescue(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    result = _run_start(root, "--check")
    assert result.returncode == 0
    assert result.stdout.strip() == "CHECK_ONLY"
    assert not list(root.rglob("__pycache__"))


def test_read_only_check_leaves_pending_update_untouched(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    journal = tmp_path / ".install.update_pending.json"
    journal.write_text("pending\n", encoding="utf-8")
    result = _run_start(root, "--check")
    assert result.returncode == 78
    assert "Update" in result.stderr
    assert "RESCUE" not in result.stdout
    assert journal.read_text(encoding="utf-8") == "pending\n"


def test_unknown_or_combined_options_never_launch(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    for args in [("--unknown",), ("--check", "--help")]:
        result = _run_start(root, *args)
        assert result.returncode == 2
        assert "RESCUE" not in result.stdout


def test_normal_and_internal_lifecycle_starts_keep_rescue_dispatch(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    assert _run_start(root).stdout.strip() == "RESCUE"
    assert _run_start(root, "--check-only").stdout.strip() == "RESCUE --check-only"


def test_read_only_check_rejects_broken_journal_symlink(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    journal = tmp_path / ".install.update_pending.json"
    journal.symlink_to(tmp_path / "missing")
    result = _run_start(root, "--check")
    assert result.returncode == 78
    assert journal.is_symlink()
    assert "RESCUE" not in result.stdout


def test_read_only_check_missing_diagnostic_never_launches(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    (root / "scripts" / "user_diagnostics.py").unlink()
    result = _run_start(root, "--check")
    assert result.returncode == 78
    assert "RESCUE" not in result.stdout


def _load_diagnostics(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "videobatch_read_only_diagnostics_test", ROOT / "scripts" / "user_diagnostics.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_diagnostics_recognizes_current_layout_and_verified_venv(monkeypatch, tmp_path: Path) -> None:
    diagnostics = _load_diagnostics(monkeypatch)
    import sys

    python = tmp_path / "python"
    python.symlink_to(sys.executable)
    monkeypatch.setattr(diagnostics, "venv_python", lambda *_: python)
    monkeypatch.setattr(diagnostics, "environment_ready", lambda *_: python)
    monkeypatch.setattr(diagnostics, "command_version", lambda _: (True, "test"))
    report = diagnostics.collect()
    assert report["project"]["complete"] is True
    assert all(report["project"]["launchers"].values())
    assert report["environment"]["ok"] is True
    assert report["environment"]["python"] == str(python)


def test_diagnostic_command_timeout_is_reported(monkeypatch) -> None:
    diagnostics = _load_diagnostics(monkeypatch)
    import subprocess

    monkeypatch.setattr(diagnostics.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    with patch.object(diagnostics.subprocess, "run", side_effect=subprocess.TimeoutExpired("ffmpeg", 15)):
        ok, message = diagnostics.command_version("ffmpeg")
    assert ok is False
    assert "Prüfung fehlgeschlagen" in message
