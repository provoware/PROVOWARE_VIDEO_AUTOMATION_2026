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


def _load_bootstrap(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "videobatch_no_repair_bootstrap_test", ROOT / "scripts" / "bootstrap.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_repair_uses_existing_debug_launcher_without_old_rescue(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    result = _run_start(root, "--no-repair")
    assert result.returncode == 0
    assert result.stdout.strip() == "NORMAL --no-repair"
    assert _run_start(root).stdout.strip() == "RESCUE"


def test_no_repair_blocks_pending_update_and_preserves_journal(tmp_path: Path) -> None:
    root = _startup_fixture(tmp_path)
    journal = tmp_path / ".install.update_pending.json"
    journal.write_text("pending\n", encoding="utf-8")
    result = _run_start(root, "--no-repair")
    assert result.returncode == 78
    assert "Update" in result.stderr
    assert result.stdout == ""
    assert journal.read_text(encoding="utf-8") == "pending\n"
    journal.unlink()
    journal.symlink_to(tmp_path / "missing")
    assert _run_start(root, "--no-repair").returncode == 78
    assert journal.is_symlink()


def test_debug_launcher_no_repair_refuses_pending_update_before_recovery(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_launcher()
    root = tmp_path / "install"
    root.mkdir()
    journal = tmp_path / ".install.update_pending.json"
    journal.write_text("pending\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "ROOT", root)
    monkeypatch.setattr(launcher.sys, "argv", ["debug_launcher.py", "--no-repair"])
    with patch("videobatch_fast.updates.recover_interrupted_update", side_effect=AssertionError("no recovery")):
        assert launcher.main() == 78
    assert journal.read_text(encoding="utf-8") == "pending\n"


def test_no_repair_system_checks_do_not_offer_or_execute_package_install(monkeypatch) -> None:
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_missing_system_packages", lambda _: ["ffmpeg"])
    monkeypatch.setattr(bootstrap, "_ffmpeg_stack_issues", lambda: ["AAC unavailable"])
    with (
        patch.object(bootstrap, "_confirm_online_system_repair", side_effect=AssertionError("no consent dialog")),
        patch.object(bootstrap, "run_logged", side_effect=AssertionError("no install")),
    ):
        assert bootstrap.ensure_system_dependencies(Mock(), allow_repair=False) is False


def test_no_repair_runtime_uses_only_existing_gate(monkeypatch) -> None:
    from unittest.mock import Mock
    import subprocess

    bootstrap = _load_bootstrap(monkeypatch)
    python = Path("/existing/runtime/bin/python")
    monkeypatch.setattr(bootstrap, "_portable_runtime", lambda _: None)
    monkeypatch.setattr(bootstrap, "toolchain_python", lambda *_: python)
    with (
        patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess([], 0)) as run,
        patch.object(bootstrap, "system_runtime_fallback", side_effect=AssertionError("verified gate is enough")),
    ):
        assert bootstrap.ensure_runtime(Mock(), allow_repair=False) == (python, False)
    assert run.call_args.args[0] == [str(python), str(bootstrap.TOOLCHAIN), "gate", "--scope", "runtime", "--quiet"]


def test_no_repair_runtime_fallback_is_safe_and_missing_runtime_fails_closed(monkeypatch) -> None:
    from unittest.mock import Mock
    import pytest

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_portable_runtime", lambda _: None)
    fallback = Path("/existing/system/python")
    with (
        patch.object(bootstrap, "toolchain_python", side_effect=bootstrap.BootstrapFailure("missing")),
        patch.object(bootstrap, "run_logged", side_effect=AssertionError("no install")),
        patch.object(bootstrap, "system_runtime_fallback", return_value=fallback) as check,
    ):
        assert bootstrap.ensure_runtime(Mock(), allow_repair=False) == (fallback, True)
        check.return_value = None
        with pytest.raises(bootstrap.BootstrapFailure, match="--no-repair"):
            bootstrap.ensure_runtime(Mock(), allow_repair=False)


def test_no_repair_worker_skips_launcher_maintenance_and_keeps_safe_mode(monkeypatch, tmp_path: Path) -> None:
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "NO_REPAIR", True)
    sink = Mock()
    python = Path("/existing/system/python")
    with (
        patch.object(bootstrap, "acquire_lock", return_value=(tmp_path / "lock").open("a+")),
        patch.object(bootstrap, "verify_project"),
        patch.object(bootstrap, "load_startup_contract", return_value={"policy": {}}),
        patch.object(bootstrap, "install_user_launchers", side_effect=AssertionError("no launcher change")),
        patch.object(bootstrap, "ensure_system_dependencies", return_value=False) as system,
        patch.object(bootstrap, "ensure_runtime", return_value=(python, True)) as runtime,
        patch.object(bootstrap, "run_startup_probe", return_value={"status": "ready"}),
        patch.object(bootstrap, "launch_application", return_value=(123, True)) as launch,
    ):
        bootstrap.worker(sink)
    system.assert_called_once_with(sink, allow_repair=False)
    runtime.assert_called_once_with(sink, maximum_attempts=2, allow_repair=False)
    assert launch.call_args.kwargs["safe_mode"] is True
    assert launch.call_args.args[1]["VIDEOBATCH_STARTUP_STATUS"] == "degraded"
    sink.done.assert_called_once_with(123, True)
    sink.failed.assert_not_called()


def test_start_error_classifier_returns_fixed_hints_without_echoing_log_secrets(monkeypatch) -> None:
    bootstrap = _load_bootstrap(monkeypatch)
    cases = {
        "ENOSPC secret-token-123": "Inodes",
        "Could not get lock /var/lib/dpkg/lock-frontend": "Paketverwaltung",
        "EACCES /some/path": "Zugriffsrechte",
        "Temporary failure in name resolution": "DNS",
        "qt.qpa.plugin: Could not load the Qt platform plugin wayland": "KDE-/Wayland",
    }
    for symptom, expected in cases.items():
        hint = bootstrap.startup_error_hint(symptom)
        assert expected in hint
        assert "secret-token-123" not in hint
    assert bootstrap.startup_error_hint("unknown failure") == ""


def test_start_error_uses_bounded_current_log_only(monkeypatch, tmp_path: Path) -> None:
    import queue

    bootstrap = _load_bootstrap(monkeypatch)
    current = tmp_path / "bootstrap_current.log"
    (tmp_path / "bootstrap_old.log").write_text("ENOSPC", encoding="utf-8")
    current.write_text("ENOSPC\n" + "x" * 20000 + "\nEACCES", encoding="utf-8")
    events = queue.Queue()
    sink = bootstrap.EventSink(events, current)
    assert len(bootstrap._tail(current, 16384).encode()) <= 16384
    sink.failed("start failed")
    kind, detail = events.get_nowait()
    assert kind == "failed"
    assert "Zugriffsrechte" in detail
    assert "Inodes" not in detail


def test_start_error_event_survives_unwritable_log_and_lock_failure(monkeypatch, tmp_path: Path) -> None:
    import queue

    bootstrap = _load_bootstrap(monkeypatch)
    events = queue.Queue()
    sink = bootstrap.EventSink(events, tmp_path / "missing" / "start.log")
    with (
        patch.object(bootstrap, "acquire_lock", side_effect=OSError(28, "No space left on device")),
        patch.object(sink, "log", side_effect=OSError(28, "No space left on device")),
    ):
        bootstrap.worker(sink)
    kind, detail = events.get_nowait()
    assert kind == "failed"
    assert "Inodes" in detail


def test_debug_session_logs_are_bound_to_own_bootstrap_pid(tmp_path: Path, monkeypatch) -> None:
    import os
    import time

    launcher = _load_launcher()
    monkeypatch.setattr(launcher, "STATE", tmp_path)
    logs = tmp_path / "logs"
    logs.mkdir()
    started_at = time.time() - 2
    own = logs / "bootstrap_20261209_010000_123_1000.log"
    foreign = logs / "bootstrap_20261209_010001_456_2000.log"
    old = logs / "bootstrap_20261208_010001_123_500.log"
    app = logs / "application_123-1000-normal.log"
    for path in (own, foreign, old, app):
        path.write_text(path.name, encoding="utf-8")
    os.utime(old, (started_at - 60, started_at - 60))
    assert launcher._session_log("bootstrap", 123, started_at) == own
    assert launcher._session_log("application", 123, started_at) == app
    assert launcher._session_log("bootstrap", 999, started_at) is None
    assert launcher._session_log("application", 456, started_at) is None
    context = launcher._failure_context(1, own, app)
    assert context["Bootstrap-Logauszug"] == own.name
    assert context["Application-Logauszug"] == app.name
    assert launcher._failure_context(127)["Bootstrap-Logauszug"] == ""


def test_debug_tail_is_bounded_and_ignores_symlinks(tmp_path: Path) -> None:
    launcher = _load_launcher()
    log = tmp_path / "log"
    log.write_text("x" * 100000 + "end", encoding="utf-8")
    assert launcher._tail(log, 8) == "xxxxxend"
    link = tmp_path / "link"
    link.symlink_to(log)
    assert launcher._tail(link) == ""


def test_bootstrap_uses_the_same_python_path_after_verifying_both_fallbacks(monkeypatch, tmp_path: Path) -> None:
    import subprocess
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    base_python = tmp_path / "system-python"
    base_python.touch()
    venv_python = tmp_path / "private-python"
    venv_python.symlink_to(base_python)
    monkeypatch.setattr(bootstrap.sys, "executable", str(venv_python))
    monkeypatch.setenv("VIDEOBATCH_PORTABLE", "1")
    cases = (
        (bootstrap.system_runtime_fallback, "SYSTEM_RUNTIME_FALLBACK_OK"),
        (bootstrap._portable_runtime, "PORTABLE_RUNTIME_VERIFIED"),
    )
    for fallback, marker in cases:
        with patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess([], 0, stdout=marker)) as probe:
            assert fallback(Mock()) == venv_python
            assert probe.call_args.args[0][0] == str(venv_python)


def test_sd01_declined_system_repair_never_invokes_apt(monkeypatch) -> None:
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_missing_system_packages", lambda _: ["ffmpeg"])
    monkeypatch.setattr(bootstrap, "_ffmpeg_stack_issues", lambda: [])
    with (
        patch.object(bootstrap, "_confirm_online_system_repair", return_value=False) as consent,
        patch.object(bootstrap, "run_logged", side_effect=AssertionError("no apt after refusal")),
    ):
        assert bootstrap.ensure_system_dependencies(Mock()) is False
    consent.assert_called_once()


def test_sd02_failed_apt_update_never_installs(monkeypatch) -> None:
    from unittest.mock import Mock
    import subprocess

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_missing_system_packages", lambda _: ["ffmpeg"])
    monkeypatch.setattr(bootstrap, "_ffmpeg_stack_issues", lambda: [])
    monkeypatch.setattr(bootstrap, "_confirm_online_system_repair", lambda *_: True)
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(bootstrap.os, "geteuid", lambda: 0)
    with patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess(
        [], 100, stdout="Temporary failure in name resolution"
    )) as run:
        assert bootstrap.ensure_system_dependencies(Mock()) is False
    assert run.call_count == 1
    assert run.call_args.args[0] == ["/usr/bin/apt-get", "update"]


def test_sd03_runtime_repair_stops_after_two_attempts(monkeypatch) -> None:
    from unittest.mock import Mock
    import subprocess
    import pytest

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_portable_runtime", lambda _: None)
    monkeypatch.setattr(bootstrap, "system_runtime_fallback", lambda _: None)
    with patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess([], 1)) as run:
        with pytest.raises(bootstrap.BootstrapFailure):
            bootstrap.ensure_runtime(Mock(), maximum_attempts=2)
    assert run.call_count == 2
    assert "--replace" not in run.call_args_list[0].args[0]
    assert "--replace" in run.call_args_list[1].args[0]


def test_sd07_failed_runtime_uses_verified_fallback(monkeypatch) -> None:
    from unittest.mock import Mock
    import subprocess

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_portable_runtime", lambda _: None)
    fallback = Path("/verified/python")
    with (
        patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess([], 1)) as run,
        patch.object(bootstrap, "system_runtime_fallback", return_value=fallback) as verify,
    ):
        assert bootstrap.ensure_runtime(Mock(), maximum_attempts=2) == (fallback, True)
    assert run.call_count == 2
    verify.assert_called_once()


def test_sd04_runtime_repair_limit_cannot_exceed_two(monkeypatch) -> None:
    from unittest.mock import Mock
    import subprocess
    import pytest

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "_portable_runtime", lambda _: None)
    monkeypatch.setattr(bootstrap, "system_runtime_fallback", lambda _: None)
    with patch.object(bootstrap, "run_logged", return_value=subprocess.CompletedProcess([], 1)) as run:
        with pytest.raises(bootstrap.BootstrapFailure):
            bootstrap.ensure_runtime(Mock(), maximum_attempts=5)
    assert run.call_count == 2


def test_sd05_sd06_worker_safe_mode_after_normal_failure(monkeypatch, tmp_path: Path) -> None:
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "NO_REPAIR", False)
    for safe_fails in (False, True):
        sink = Mock()
        failure = bootstrap.BootstrapFailure("normal failed")
        safe_result = bootstrap.BootstrapFailure("safe failed") if safe_fails else (123, True)
        with (
            patch.object(bootstrap, "acquire_lock", return_value=(tmp_path / "lock").open("a+")),
            patch.object(bootstrap, "verify_project"),
            patch.object(bootstrap, "load_startup_contract", return_value={"policy": {}}),
            patch.object(bootstrap, "install_user_launchers"),
            patch.object(bootstrap, "ensure_system_dependencies", return_value=True),
            patch.object(bootstrap, "ensure_runtime", return_value=(Path("/verified/python"), False)),
            patch.object(bootstrap, "run_startup_probe", return_value={"status": "ready"}),
            patch.object(bootstrap, "launch_application", side_effect=[failure, safe_result]) as launch,
        ):
            bootstrap.worker(sink)
        assert launch.call_count == 2
        assert launch.call_args_list[0].kwargs["safe_mode"] is False
        assert launch.call_args_list[1].kwargs["safe_mode"] is True
        if safe_fails:
            sink.failed.assert_called_once_with("safe failed")
            sink.done.assert_not_called()
        else:
            sink.done.assert_called_once_with(123, True)
            sink.failed.assert_not_called()


def test_sd01_worker_refusal_preserves_offline_choice(monkeypatch, tmp_path: Path) -> None:
    from unittest.mock import Mock

    bootstrap = _load_bootstrap(monkeypatch)
    monkeypatch.setattr(bootstrap, "NO_REPAIR", False)
    sink = Mock()
    monkeypatch.setattr(bootstrap, "_missing_system_packages", lambda _: ["ffmpeg"])
    monkeypatch.setattr(bootstrap, "_ffmpeg_stack_issues", lambda: [])
    with (
        patch.object(bootstrap, "acquire_lock", return_value=(tmp_path / "lock").open("a+")),
        patch.object(bootstrap, "verify_project"),
        patch.object(bootstrap, "load_startup_contract", return_value={"policy": {}}),
        patch.object(bootstrap, "install_user_launchers"),
        patch.object(bootstrap, "_confirm_online_system_repair", return_value=False),
        patch.object(bootstrap, "run_logged", side_effect=AssertionError("no apt after refusal")),
        patch.object(bootstrap, "ensure_runtime", return_value=(Path("/verified/python"), True)) as runtime,
        patch.object(bootstrap, "run_startup_probe", return_value={"status": "ready"}),
        patch.object(bootstrap, "launch_application", return_value=(123, True)),
    ):
        bootstrap.worker(sink)
    assert runtime.call_args.kwargs["allow_repair"] is False
    sink.done.assert_called_once_with(123, True)
