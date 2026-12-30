from __future__ import annotations

import errno
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from videobatch_fast.safe_io import SafeIoError
from videobatch_fast import updates
from videobatch_fast.updates import (
    _fsync_directory,
    apply_update_package,
    finish_local_update_first_start,
    recover_interrupted_update,
    validate_update_package,
)


def _release_manifest(files: dict[str, tuple[bytes, int]]) -> bytes:
    payload = {
        "schema_version": 2,
        "file_count": len(files),
        "files": [
            {
                "path": path,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "mode": oct(mode),
            }
            for path, (data, mode) in sorted(files.items())
        ],
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()


def _write_update(package: Path, version_data: bytes, release_data: bytes) -> None:
    entries = {
        "version.txt": (version_data, 0o644),
        "RELEASE_MANIFEST.json": (release_data, 0o644),
    }
    manifest = {
        "schema_version": 3,
        "version": "2.8.2-rc1",
        "channel": "release-candidate",
        "compatible_from": ["2.8.1-rc1"],
        "files": [
            {
                "path": path,
                "operation": "replace" if path == "version.txt" else "add",
                "sha256": hashlib.sha256(data).hexdigest(),
                "mode": oct(mode),
            }
            for path, (data, mode) in entries.items()
        ],
    }
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("update_manifest.json", json.dumps(manifest))
        for path, (data, _mode) in entries.items():
            archive.writestr(path, data)


class UpdateIntegrityTests(unittest.TestCase):
    def test_directory_fsync_failures_surface_instead_of_succeeding_silently(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            with patch("videobatch_fast.updates.os.open", side_effect=OSError(errno.EACCES, "Zugriff verweigert")):
                with self.assertRaisesRegex(SafeIoError, "geöffnet"):
                    _fsync_directory(directory)
            with patch("videobatch_fast.updates.os.fsync", side_effect=OSError(errno.EIO, "Datenträgerfehler")):
                with self.assertRaisesRegex(SafeIoError, "synchronisiert"):
                    _fsync_directory(directory)

    def test_duplicate_zip_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "bad.zip"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(package, "w") as archive:
                    archive.writestr("update_manifest.json", "{}")
                    archive.writestr("update_manifest.json", "{}")
            self.assertFalse(validate_update_package(package, "2.8.1-rc1").valid)

    def test_self_test_that_mutates_manifested_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch("videobatch_fast.paths.state_dir", return_value=Path(tmp) / "state"):
            root = Path(tmp)
            install = root / "install"
            install.mkdir()
            old_version = b"old"
            new_version = b"new"
            test_script = b"#!/usr/bin/env bash\nset -e\necho changed > version.txt\n"
            (install / "version.txt").write_bytes(old_version)
            (install / "test.sh").write_bytes(test_script)
            os.chmod(install / "test.sh", 0o755)
            release = _release_manifest({"test.sh": (test_script, 0o755), "version.txt": (new_version, 0o644)})
            package = root / "update.zip"
            _write_update(package, new_version, release)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertFalse(result.success)
            self.assertIn("verändert", result.message)
            self.assertEqual((install / "version.txt").read_bytes(), old_version)

    def test_read_only_self_test_preserves_candidate_and_activates(self):
        with tempfile.TemporaryDirectory() as tmp, patch("videobatch_fast.paths.state_dir", return_value=Path(tmp) / "state"):
            root = Path(tmp)
            install = root / "install"
            install.mkdir()
            old_version = b"old"
            new_version = b"new"
            test_script = b"#!/usr/bin/env bash\nset -e\ntest \"$(cat version.txt)\" = new\n"
            (install / "version.txt").write_bytes(old_version)
            (install / "test.sh").write_bytes(test_script)
            os.chmod(install / "test.sh", 0o755)
            release = _release_manifest({"test.sh": (test_script, 0o755), "version.txt": (new_version, 0o644)})
            package = root / "update.zip"
            _write_update(package, new_version, release)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(result.success, result.message)
            self.assertEqual((install / "version.txt").read_bytes(), new_version)


    def _working_update(self, root: Path) -> tuple[Path, Path]:
        install = root / "install"
        install.mkdir()
        script = b'#!/usr/bin/env bash\nset -e\ntest "$(cat version.txt)" = new\n'
        (install / "version.txt").write_bytes(b"old")
        (install / "test.sh").write_bytes(script)
        (install / "test.sh").chmod(0o755)
        package = root / "update.zip"
        manifest = _release_manifest({
            "test.sh": (script, 0o755),
            "version.txt": (b"new", 0o644),
        })
        _write_update(package, b"new", manifest)
        return install, package

    def test_existing_backup_cannot_be_overwritten_on_name_collision(self):
        class FixedUUID:
            hex = "fixeduniqueid"

        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            previous_backup = root / "install.backup_20261020_153000_fixeduniqueid"
            previous_backup.mkdir()
            (previous_backup / "important.txt").write_text("Behalten!", encoding="utf-8")
            with patch("videobatch_fast.updates.uuid.uuid4", return_value=FixedUUID()), patch(
                "videobatch_fast.updates.time.strftime", return_value="20261020_153000"
            ):
                result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertFalse(result.success)
            self.assertIn("bereits vorhanden", result.message)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertEqual((previous_backup / "important.txt").read_text(encoding="utf-8"), "Behalten!")

    def test_failed_activation_rolls_back_previous_installation(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            # Atomarer Tausch schlägt fehl: Altinstallation bleibt unberührt.
            with patch(
                "videobatch_fast.updates._atomic_exchange_dirs",
                side_effect=OSError("Abbruch bei der Kandidatenaktivierung"),
            ):
                result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertFalse(result.success)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse(list(root.glob("install.backup_*")))

    def test_fsync_failure_after_activation_restores_previous_installation(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            calls = 0

            def simulated_sync(_parent):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("Datenträger-Synchronisation ausgefallen")

            with patch("videobatch_fast.updates._fsync_directory", side_effect=simulated_sync):
                result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertFalse(result.success)
            self.assertGreaterEqual(calls, 3)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse(list(root.glob("install.backup_*")))

    def test_real_os_fsync_failure_after_exchange_rolls_back_without_false_success(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            from videobatch_fast import updates as updater

            root = Path(temp)
            install, package = self._working_update(root)
            real_exchange = updater._atomic_exchange_dirs
            real_fsync = os.fsync
            exchanged = False
            injected = False

            def exchange(first, second):
                nonlocal exchanged
                real_exchange(first, second)
                exchanged = True

            def fail_once_after_exchange(descriptor):
                nonlocal injected
                if exchanged and not injected:
                    injected = True
                    raise OSError(errno.EIO, "Datenträgerfehler nach Aktivierung")
                return real_fsync(descriptor)

            with patch("videobatch_fast.updates._atomic_exchange_dirs", side_effect=exchange), patch(
                "videobatch_fast.safe_io.os.fsync", side_effect=fail_once_after_exchange
            ):
                result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)

            self.assertTrue(injected, "Datenträgerfehler wurde nicht ausgelöst")
            self.assertFalse(result.success, result.message)
            self.assertIn("synchronisiert", result.message)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse((root / ".install.update_pending.json").exists())



    def test_hard_process_kill_after_atomic_exchange_never_removes_start_path(self):
        # Der Kindprozess wird absichtlich ohne finally-Block getötet.
        # Die bisherige Version muss weiter erreichbar sein, auch wenn
        # die Kandidatenaktivierung zuvor bereits atomar erfolgte.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install, package = self._working_update(root)
            worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as updater
real_exchange = updater._atomic_exchange_dirs
def interrupted(old, new):
    real_exchange(old, new)
    os._exit(91)
with patch.object(updater, '_atomic_exchange_dirs', side_effect=interrupted):
    updater.apply_update_package(Path(sys.argv[1]), Path(sys.argv[2]), '2.8.1-rc1', timeout=20)
"""
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
            result = subprocess.run(
                [sys.executable, "-c", worker, str(package), str(install)],
                env=env, timeout=30, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 91, result.stderr)
            self.assertTrue(install.is_dir())
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            old_copies = list(root.glob(".videobatch_update_*/candidate/version.txt"))
            self.assertEqual(len(old_copies), 1)
            self.assertEqual(old_copies[0].read_bytes(), b"old")
            self.assertTrue(recover_interrupted_update(install))
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse((root / ".install.update_pending.json").exists())

    def test_hard_process_kill_before_exchange_preserves_old_start_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install, package = self._working_update(root)
            worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as updater
with patch.object(updater, '_atomic_exchange_dirs', side_effect=lambda *_: os._exit(92)):
    updater.apply_update_package(Path(sys.argv[1]), Path(sys.argv[2]), '2.8.1-rc1', timeout=20)
"""
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
            result = subprocess.run(
                [sys.executable, "-c", worker, str(package), str(install)],
                env=env, timeout=30, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 92, result.stderr)
            self.assertTrue(install.is_dir())
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse(recover_interrupted_update(install))
            self.assertFalse((root / ".install.update_pending.json").exists())

    def test_hard_process_kill_after_backup_preserves_both_versions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install, package = self._working_update(root)
            worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as updater
real_sync = updater._fsync_directory
def interrupted(parent):
    if list(Path(sys.argv[2]).parent.glob('install.backup_*')):
        os._exit(93)
    real_sync(parent)
with patch.object(updater, '_fsync_directory', side_effect=interrupted):
    updater.apply_update_package(Path(sys.argv[1]), Path(sys.argv[2]), '2.8.1-rc1', timeout=20)
"""
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
            result = subprocess.run(
                [sys.executable, "-c", worker, str(package), str(install)],
                env=env, timeout=30, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 93, result.stderr)
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            backups = list(root.glob("install.backup_*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / "version.txt").read_bytes(), b"old")
            self.assertTrue(recover_interrupted_update(install))
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse((root / ".install.update_pending.json").exists())


    def test_successful_local_update_waits_for_real_normal_first_start(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(result.success, result.message)
            journal = root / ".install.update_pending.json"
            self.assertEqual(json.loads(journal.read_text())["phase"], "awaiting_first_start")
            self.assertFalse(recover_interrupted_update(install))
            self.assertTrue(journal.exists(), "Ungeprüfter Erststart darf kein Häkchen erhalten.")
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            self.assertEqual(finish_local_update_first_start(install, normal_ui_ready=True), "confirmed")
            self.assertFalse(journal.exists())
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            self.assertEqual((Path(result.backup) / "version.txt").read_bytes(), b"old")

    def test_failed_first_start_restores_confirmed_old_release(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(result.success, result.message)
            self.assertFalse(recover_interrupted_update(install))
            self.assertEqual(finish_local_update_first_start(install, normal_ui_ready=False), "restored")
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertFalse((root / ".install.update_pending.json").exists())
            self.assertEqual(finish_local_update_first_start(install, normal_ui_ready=True), "none")

    def test_kill_after_persistent_first_start_marker_keeps_rollback_possible(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install, package = self._working_update(root)
            worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as updater
real_write = updater._write_report
def terminate_after_marker(path, payload):
    real_write(path, payload)
    if payload.get('phase') == 'awaiting_first_start':
        os._exit(96)
with patch.object(updater, '_write_report', side_effect=terminate_after_marker):
    updater.apply_update_package(Path(sys.argv[1]), Path(sys.argv[2]), '2.8.1-rc1', timeout=20)
"""
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
            result = subprocess.run(
                [sys.executable, "-c", worker, str(package), str(install)],
                env=env, timeout=30, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 96, result.stderr)
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            self.assertFalse(recover_interrupted_update(install))
            self.assertEqual(finish_local_update_first_start(install, normal_ui_ready=False), "restored")
            self.assertEqual((install / "version.txt").read_bytes(), b"old")

    def test_missing_confirmed_backup_blocks_first_start_confirmation(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install, package = self._working_update(root)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(result.success, result.message)
            Path(result.backup).rename(root / "unknown_backup")
            with self.assertRaises(OSError):
                finish_local_update_first_start(install, normal_ui_ready=True)
            self.assertTrue((root / ".install.update_pending.json").exists())


    def test_real_debug_launcher_restores_old_install_after_broken_new_bootstrap(self):
        """Use the actual user launcher in a subprocess, not a mocked callback.

        The updated bootstrap is deliberately defective even though the
        archive and read-only candidate self-test are valid. The launcher
        must exchange the old directory back and actually launch it.
        """
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            install = root / "install"
            scripts = install / "scripts"
            scripts.mkdir(parents=True)
            source = Path(__file__).resolve().parents[1]
            launcher = (source / "scripts" / "debug_launcher.py").read_bytes()
            old_boot = (
                b"from pathlib import Path\n"
                b"Path(__file__).resolve().parents[2].joinpath('old-start.txt').write_text('restored')\n"
            )
            bad_boot = b"raise RuntimeError('Broken new bootstrap: intentional E2E test')\n"
            test_script = b'#!/bin/sh\nset -e\ntest "$(cat version.txt)" = new\n'
            (scripts / "debug_launcher.py").write_bytes(launcher)
            (scripts / "bootstrap.py").write_bytes(old_boot)
            (install / "version.txt").write_bytes(b"old")
            (install / "test.sh").write_bytes(test_script)
            (install / "test.sh").chmod(0o755)

            included = {
                "version.txt": (b"new", 0o644),
                "test.sh": (test_script, 0o755),
                "scripts/debug_launcher.py": (launcher, 0o644),
                "scripts/bootstrap.py": (bad_boot, 0o644),
            }
            release = _release_manifest(included)
            replacements = {
                "version.txt": (b"new", "replace"),
                "scripts/bootstrap.py": (bad_boot, "replace"),
                "RELEASE_MANIFEST.json": (release, "add"),
            }
            manifest = {
                "schema_version": 3,
                "version": "2.8.2-rc1",
                "channel": "release-candidate",
                "compatible_from": ["2.8.1-rc1"],
                "files": [
                    {
                        "path": name,
                        "operation": operation,
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "mode": "0o644",
                    }
                    for name, (data, operation) in sorted(replacements.items())
                ],
            }
            package = root / "broken-bootstrap-update.zip"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("update_manifest.json", json.dumps(manifest))
                for name, (data, _operation) in replacements.items():
                    archive.writestr(name, data)

            installed = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(installed.success, installed.message)
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            self.assertTrue((root / ".install.update_pending.json").exists())

            env = {
                **os.environ,
                "PYTHONPATH": str(source / "src"),
                "XDG_CONFIG_HOME": str(root / "config"),
                "XDG_STATE_HOME": str(root / "state"),
                "XDG_DATA_HOME": str(root / "data"),
            }
            result = subprocess.run(
                [sys.executable, str(scripts / "debug_launcher.py")],
                cwd=install, env=env, timeout=45, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertEqual((root / "old-start.txt").read_text(), "restored")
            self.assertFalse((root / ".install.update_pending.json").exists())
            self.assertTrue(Path(installed.backup).is_dir() or list(root.glob(".videobatch_update_*")))


    def test_independent_external_starter_survives_broken_debug_and_start_shell(self):
        """Really run the parent-level rescue with BOTH new entrypoints broken."""
        with tempfile.TemporaryDirectory() as temp, patch(
            "videobatch_fast.paths.state_dir", return_value=Path(temp) / "state"
        ):
            root = Path(temp)
            source = Path(__file__).resolve().parents[1]
            install = root / "install"
            (install / "scripts").mkdir(parents=True)
            (install / "version.txt").write_bytes(b"old")
            (install / "test.sh").write_bytes(
                b'#!/bin/sh\nset -e\ntest "$(cat version.txt)" = new\n'
            )
            (install / "test.sh").chmod(0o755)
            old_debug = (
                b"from pathlib import Path\n"
                b"Path(__file__).resolve().parents[2].joinpath('old_started.txt').write_text('safe')\n"
            )
            (install / "scripts/debug_launcher.py").write_bytes(old_debug)
            old_shell = (source / "STARTEN.sh").read_bytes()
            (install / "STARTEN.sh").write_bytes(old_shell)
            bad_debug = b"raise SystemExit(57)\n"
            bad_shell = b"#!/bin/sh\nexit 89\n"
            files = {
                "version.txt": (b"new", 0o644),
                "test.sh": ((install / "test.sh").read_bytes(), 0o755),
                "scripts/debug_launcher.py": (bad_debug, 0o644),
                "STARTEN.sh": (bad_shell, 0o755),
            }
            release = _release_manifest(files)
            changes = [
                ("version.txt", b"new", "replace", "0o644"),
                ("scripts/debug_launcher.py", bad_debug, "replace", "0o644"),
                ("STARTEN.sh", bad_shell, "replace", "0o755"),
                ("RELEASE_MANIFEST.json", release, "add", "0o644"),
            ]
            manifest = {
                "schema_version": 3,
                "version": "2.8.2-rc1",
                "channel": "release-candidate",
                "compatible_from": ["2.8.1-rc1"],
                "files": [
                    {"path": name, "operation": operation,
                     "sha256": hashlib.sha256(data).hexdigest(), "mode": mode}
                    for name, data, operation, mode in changes
                ],
            }
            package = root / "broken-entrypoints.zip"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("update_manifest.json", json.dumps(manifest))
                for name, data, _, _ in changes:
                    archive.writestr(name, data)
            result = apply_update_package(package, install, "2.8.1-rc1", timeout=20)
            self.assertTrue(result.success, result.message)
            self.assertEqual((install / "STARTEN.sh").read_bytes(), bad_shell)
            self.assertEqual((install / "version.txt").read_bytes(), b"new")
            external = root / "install-SICHER-STARTEN.sh"
            self.assertTrue(external.is_file())
            process = subprocess.run(
                ["bash", str(external)], cwd=root,
                env={**os.environ, "PYTHONPATH": str(source / "src")},
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertEqual((install / "version.txt").read_bytes(), b"old")
            self.assertEqual((install / "STARTEN.sh").read_bytes(), old_shell)
            self.assertEqual((root / "old_started.txt").read_text(), "safe")
            self.assertFalse((root / ".install.update_pending.json").exists())



@pytest.mark.parametrize("case", ["unconfirmed_zero", "missing_backup", "confirmed", "nonzero", "normal"])
def test_independent_first_start_requires_confirmed_backup_and_ui_ready(tmp_path: Path, case: str) -> None:
    rescue = Path(__file__).resolve().parents[1] / "scripts" / "local_update_rescue.py"
    root = tmp_path / "install"
    backup = tmp_path / "install.backup_previous"
    for directory in (root, backup):
        (directory / "scripts").mkdir(parents=True)
    (root / "version.txt").write_text("new")
    (backup / "version.txt").write_text("old")
    (backup / "scripts/debug_launcher.py").write_text(
        "from pathlib import Path\nPath('old-started').write_text('yes')\n"
    )
    journal = tmp_path / ".install.update_pending.json"
    info = backup.stat()
    if case != "normal":
        journal.write_text(json.dumps({
            "schema_version": 1,
            "install_root": str(root),
            "candidate": str(tmp_path / ".videobatch_update_test/candidate"),
            "backup": str(backup),
            "phase": "awaiting_first_start",
            "old_device": info.st_dev,
            "old_inode": info.st_ino,
        }))
    code = "from pathlib import Path\nPath('new-started').write_text('yes')\n"
    if case == "confirmed":
        code += f"Path({str(journal)!r}).unlink()\n"
    if case == "nonzero":
        code += "raise SystemExit(57)\n"
    (root / "scripts/debug_launcher.py").write_text(code)
    if case == "missing_backup":
        backup.rename(tmp_path / "unrecognized")
    process = subprocess.run(
        [sys.executable, str(rescue), str(root)],
        capture_output=True, text=True, timeout=20,
    )
    if case in ("unconfirmed_zero", "nonzero"):
        assert process.returncode == 0, process.stderr
        assert (root / "version.txt").read_text() == "old"
        assert (root / "old-started").is_file()
        assert (backup / "version.txt").read_text() == "new"
        assert not journal.exists()
    elif case == "missing_backup":
        assert process.returncode == 78
        assert not (root / "new-started").exists()
        assert journal.is_file()
        assert (tmp_path / "unrecognized/version.txt").read_text() == "old"
    else:
        assert process.returncode == 0, process.stderr
        assert (root / "new-started").exists()
        assert (root / "version.txt").read_text() == "new"
        assert (backup / "version.txt").read_text() == "old"
        assert not journal.exists()



@pytest.mark.parametrize("case", [
    "known", "already_current", "unknown", "bad_wrapper", "bad_archive",
    "symlink", "pending", "full_disk", "after_replace",
])
def test_external_starter_migration_preserves_predecessor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str,
) -> None:
    root = tmp_path / "install"
    root.mkdir()
    wrapper = updates._ensure_independent_starter(root)
    controller = tmp_path / ".install.independent_start.py"
    current = controller.read_bytes()
    previous = b"known predecessor fixture"
    digest = hashlib.sha256(previous).hexdigest()
    monkeypatch.setattr(updates, "_LEGACY_RESCUE_SHA256", digest)
    archive = controller.with_name(f"{controller.name}.legacy-{digest}")
    if case != "already_current":
        controller.write_bytes(previous if case != "unknown" else b"custom")
    if case == "bad_wrapper":
        wrapper.write_bytes(b"custom wrapper")
    if case == "bad_archive":
        archive.write_bytes(b"unrelated backup")
    if case == "symlink":
        controller.unlink()
        target = tmp_path / "external"
        target.write_bytes(previous)
        controller.symlink_to(target)
    if case == "pending":
        (tmp_path / ".install.update_pending.json").write_text("{}")
    real_write = updates._atomic_write

    def fail_write(path: Path, data: bytes, mode: int) -> None:
        if case == "after_replace":
            real_write(path, data, mode)
        raise OSError(errno.ENOSPC, "simulated storage failure")

    if case in ("full_disk", "after_replace"):
        with monkeypatch.context() as context:
            context.setattr(updates, "_atomic_write", fail_write)
            with pytest.raises(OSError, match="storage failure"):
                updates._ensure_independent_starter(root)
        assert archive.read_bytes() == previous
        assert controller.read_bytes() == (current if case == "after_replace" else previous)
        assert updates._ensure_independent_starter(root) == wrapper
        assert controller.read_bytes() == current
        assert archive.read_bytes() == previous
    elif case in ("unknown", "bad_wrapper", "bad_archive", "symlink", "pending"):
        with pytest.raises(OSError):
            updates._ensure_independent_starter(root)
        assert controller.read_bytes() == (b"custom" if case == "unknown" else previous)
        if case == "bad_archive":
            assert archive.read_bytes() == b"unrelated backup"
        else:
            assert not archive.exists()
        if case == "symlink":
            assert controller.is_symlink() and target.read_bytes() == previous
        if case == "bad_wrapper":
            assert wrapper.read_bytes() == b"custom wrapper"
    else:
        assert updates._ensure_independent_starter(root) == wrapper
        assert controller.read_bytes() == current
        if case == "known":
            assert archive.read_bytes() == previous
            assert updates._ensure_independent_starter(root) == wrapper
            assert archive.read_bytes() == previous
        else:
            assert not archive.exists()



@pytest.mark.parametrize("stage", ["before_replace", "after_replace"])
def test_external_starter_migration_survives_abrupt_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str,
) -> None:
    root = tmp_path / "install"
    root.mkdir()
    wrapper = updates._ensure_independent_starter(root)
    controller = tmp_path / ".install.independent_start.py"
    current = controller.read_bytes()
    previous = b"known predecessor fixture"
    digest = hashlib.sha256(previous).hexdigest()
    controller.write_bytes(previous)
    archive = controller.with_name(f"{controller.name}.legacy-{digest}")
    worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
from videobatch_fast import updates
real_write = updates._atomic_write
def terminate(path, data, mode):
    if sys.argv[3] == 'after_replace':
        real_write(path, data, mode)
    os._exit(96)
with patch.object(updates, '_LEGACY_RESCUE_SHA256', sys.argv[2]):
    with patch.object(updates, '_atomic_write', side_effect=terminate):
        updates._ensure_independent_starter(Path(sys.argv[1]))
"""
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    result = subprocess.run(
        [sys.executable, "-c", worker, str(root), digest, stage],
        env=env, timeout=20, capture_output=True, text=True,
    )
    assert result.returncode == 96, result.stderr
    assert archive.read_bytes() == previous
    assert controller.read_bytes() == (current if stage == "after_replace" else previous)
    assert root.is_dir() and not (tmp_path / ".install.update_pending.json").exists()
    monkeypatch.setattr(updates, "_LEGACY_RESCUE_SHA256", digest)
    assert updates._ensure_independent_starter(root) == wrapper
    assert controller.read_bytes() == current and archive.read_bytes() == previous


def test_external_starter_migration_retries_directory_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "install"
    root.mkdir()
    wrapper = updates._ensure_independent_starter(root)
    controller = tmp_path / ".install.independent_start.py"
    current = controller.read_bytes()
    previous = b"known predecessor fixture"
    digest = hashlib.sha256(previous).hexdigest()
    controller.write_bytes(previous)
    archive = controller.with_name(f"{controller.name}.legacy-{digest}")
    monkeypatch.setattr(updates, "_LEGACY_RESCUE_SHA256", digest)
    with patch.object(updates, "_fsync_directory", side_effect=OSError(errno.EIO, "sync failure")):
        with pytest.raises(OSError, match="sync failure"):
            updates._ensure_independent_starter(root)
    assert controller.read_bytes() == previous and archive.read_bytes() == previous
    with patch.object(updates, "_fsync_directory", wraps=updates._fsync_directory) as sync:
        assert updates._ensure_independent_starter(root) == wrapper
        sync.assert_called_once_with(tmp_path)
    assert controller.read_bytes() == current and archive.read_bytes() == previous


if __name__ == "__main__":
    unittest.main()


def _compact_manifest_for(files: dict[str, tuple[bytes, int]]) -> bytes:
    records = json.loads(_release_manifest(files))["files"]
    encoded = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return json.dumps({
        "schema_version": 3, "representation": "compact",
        "file_count": len(records), "files_sha256": hashlib.sha256(encoded).hexdigest(),
    }).encode("utf-8")


@pytest.mark.parametrize("case", ["valid", "content", "mode", "extra", "missing", "link", "extra_link",
                                  "directory_link", "fifo", "digest", "schema", "ambiguous", "duplicate_key",
                                  "git_index", "excluded_cache", "duplicate_path", "parent_link"])
def test_release_manifest_snapshot_compact_and_legacy_guards(tmp_path: Path, case: str) -> None:
    root = tmp_path / "candidate"
    root.mkdir()
    files = {"test.sh": (b"#!/bin/sh\nexit 0\n", 0o755), "nested/version.txt": (b"new", 0o644)}
    for name, (data, mode) in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)
    manifest_path = root / "RELEASE_MANIFEST.json"
    manifest = json.loads(_compact_manifest_for(files))
    target = root / "nested/version.txt"
    if case == "content":
        target.write_bytes(b"bad")
    elif case == "mode":
        target.chmod(0o755)
    elif case == "extra":
        (root / "unexpected.txt").write_text("extra")
    elif case == "missing":
        target.unlink()
    elif case in {"link", "extra_link", "directory_link", "parent_link"}:
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "version.txt").write_bytes(b"new")
        if case == "link":
            target.unlink()
            target.symlink_to(outside / "version.txt")
        elif case == "extra_link":
            (root / "extra.txt").symlink_to(outside / "version.txt")
        elif case == "directory_link":
            (root / "external").symlink_to(outside, target_is_directory=True)
        else:
            target.unlink()
            target.parent.rmdir()
            target.parent.symlink_to(outside, target_is_directory=True)
            manifest = json.loads(_release_manifest(files))
    elif case == "fifo":
        os.mkfifo(root / "unexpected.fifo")
    elif case == "digest":
        manifest["files_sha256"] = "0" * 64
    elif case == "schema":
        manifest["schema_version"] = 4
    elif case == "ambiguous":
        manifest["files"] = []
    elif case == "git_index":
        (root / ".git").mkdir()
        (root / ".git/index").write_bytes(b"invalid index")
    elif case == "excluded_cache":
        (root / "__pycache__").mkdir()
        (root / "__pycache__/module.pyc").write_bytes(b"cache")
    elif case == "duplicate_path":
        manifest = json.loads(_release_manifest(files))
        manifest["files"].append(manifest["files"][0])
    raw = json.dumps(manifest)
    if case == "duplicate_key":
        raw = raw[:-1] + ', "file_count": 2}'
    manifest_path.write_text(raw)
    if case in {"valid", "git_index", "excluded_cache"}:
        assert updates._release_manifest_snapshot(root) == {
            name: hashlib.sha256(data).hexdigest() for name, (data, _mode) in files.items()
        }
    else:
        with pytest.raises((OSError, ValueError)):
            updates._release_manifest_snapshot(root)


@pytest.mark.parametrize("case", ["success", "mode_mutation", "extra_link", "excluded_cache"])
def test_real_atomic_compact_update_and_preservation(tmp_path: Path, monkeypatch, case: str) -> None:
    root = tmp_path / "install"
    root.mkdir()
    monkeypatch.setattr("videobatch_fast.paths.state_dir", lambda: tmp_path / "state")
    script = b'#!/bin/sh\nset -e\ntest "$(cat version.txt)" = new\n'
    if case == "mode_mutation":
        script += b'chmod 600 version.txt\n'
    elif case == "extra_link":
        script += b'ln -s version.txt extra.txt\n'
    elif case == "excluded_cache":
        script += b'mkdir -p __pycache__\nprintf cache > __pycache__/test.pyc\n'
    (root / "test.sh").write_bytes(script)
    (root / "test.sh").chmod(0o755)
    (root / "version.txt").write_bytes(b"old")
    (root / "version.txt").chmod(0o644)
    outside = tmp_path / "original-media.wav"
    outside.write_bytes(b"outside-original")
    files = {"test.sh": (script, 0o755), "version.txt": (b"new", 0o644)}
    package = tmp_path / "local-update.zip"
    _write_update(package, b"new", _compact_manifest_for(files))
    result = apply_update_package(package, root, "2.8.1-rc1", timeout=20)
    assert outside.read_bytes() == b"outside-original"
    journal = tmp_path / ".install.update_pending.json"
    if case in {"success", "excluded_cache"}:
        assert result.success, result.message
        assert (root / "version.txt").read_bytes() == b"new"
        assert journal.is_file()
        assert (Path(result.backup) / "version.txt").read_bytes() == b"old"
        assert finish_local_update_first_start(root, normal_ui_ready=False) == "restored"
    else:
        assert not result.success
        assert not journal.exists()
        assert not list(tmp_path.glob("install.backup_*"))
    assert (root / "version.txt").read_bytes() == b"old"
    assert (root / "version.txt").stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize("reader", ["external", "recover", "confirm", "rollback"])
@pytest.mark.parametrize("duplicate", ["phase", "old_inode", "identical", "nested"])
def test_ambiguous_update_journal_never_mutates_installation(
    tmp_path: Path, reader: str, duplicate: str,
) -> None:
    root = tmp_path / "install"
    backup = tmp_path / "install.backup_previous"
    for directory, version in ((root, "new"), (backup, "old")):
        (directory / "scripts").mkdir(parents=True)
        (directory / "version.txt").write_text(version)
        (directory / "scripts/debug_launcher.py").write_text(
            "from pathlib import Path\nPath('started').write_text('yes')\n"
        )
    info = backup.stat()
    record = {
        "schema_version": 1, "install_root": str(root),
        "candidate": str(tmp_path / ".videobatch_update_test/candidate"),
        "backup": str(backup), "phase": "awaiting_first_start",
        "old_device": info.st_dev, "old_inode": info.st_ino,
    }
    additions = {
        "phase": ', "phase": "exchanging"',
        "old_inode": f', "old_inode": {root.stat().st_ino}',
        "identical": ', "phase": "awaiting_first_start"',
        "nested": ', "metadata": {"key": 1, "key": 2}',
    }
    raw = (json.dumps(record)[:-1] + additions[duplicate] + "}").encode()
    journal = tmp_path / ".install.update_pending.json"
    journal.write_bytes(raw)
    original = tmp_path / "original.wav"
    original.write_bytes(b"outside-original")
    if reader == "external":
        rescue = Path(__file__).resolve().parents[1] / "scripts/local_update_rescue.py"
        result = subprocess.run(
            [sys.executable, str(rescue), str(root)],
            capture_output=True, text=True, timeout=20,
        )
        assert result.returncode == 78, result.stderr
        assert "doppelte JSON-Schlüssel" in result.stderr
    else:
        with pytest.raises(ValueError, match="doppelte JSON-Schlüssel"):
            if reader == "recover":
                recover_interrupted_update(root)
            else:
                finish_local_update_first_start(root, normal_ui_ready=reader == "confirm")
    assert root.stat().st_ino != info.st_ino
    assert backup.stat().st_ino == info.st_ino
    assert (root / "version.txt").read_text() == "new"
    assert (backup / "version.txt").read_text() == "old"
    assert journal.read_bytes() == raw
    assert not (root / "started").exists() and not (backup / "started").exists()
    assert original.read_bytes() == b"outside-original"


def test_external_starter_preserves_all_known_predecessors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "install"
    root.mkdir()
    wrapper = updates._ensure_independent_starter(root)
    controller = tmp_path / ".install.independent_start.py"
    current = controller.read_bytes()
    for name in ("_LEGACY_RESCUE_SHA256", "_PREVIOUS_RESCUE_SHA256", "_STRICT_JOURNAL_RESCUE_SHA256"):
        previous = name.encode()
        digest = hashlib.sha256(previous).hexdigest()
        monkeypatch.setattr(updates, name, digest)
        controller.write_bytes(previous)
        inode = controller.stat().st_ino
        assert updates._ensure_independent_starter(root) == wrapper
        archive = controller.with_name(f"{controller.name}.legacy-{digest}")
        assert archive.read_bytes() == previous and archive.stat().st_ino == inode
        assert controller.read_bytes() == current
        assert updates._ensure_independent_starter(root) == wrapper
    assert len(list(tmp_path.glob(".install.independent_start.py.legacy-*"))) == 3


@pytest.mark.parametrize("failure", ["none", "enospc", "eio", "directory_eio", "kill"])
def test_candidate_durability_before_update_journal(tmp_path: Path, failure: str) -> None:
    root = tmp_path / "install"
    nested = root / "assets/nested"
    nested.mkdir(parents=True)
    script = b'#!/bin/sh\nset -e\ntest "$(cat version.txt)" = new\n'
    (root / "test.sh").write_bytes(script)
    (root / "test.sh").chmod(0o755)
    (root / "version.txt").write_bytes(b"old")
    (nested / "copied.txt").write_bytes(b"unchanged")
    outside = tmp_path / "original.wav"
    outside.write_bytes(b"outside-original")
    (root / "outside-link").symlink_to(outside)
    older = tmp_path / "install.backup_older"
    older.mkdir()
    (older / "version.txt").write_bytes(b"older")
    package = tmp_path / "update.zip"
    manifest = _release_manifest({
        "test.sh": (script, 0o755), "version.txt": (b"new", 0o644),
        "assets/nested/copied.txt": (b"unchanged", 0o644),
    })
    _write_update(package, b"new", manifest)
    worker = """
import errno, json, os, sys
from pathlib import Path
from unittest.mock import patch
from videobatch_fast import updates
root, package, failure = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
real_sync = os.fsync
real_report = updates._write_report
seen = []
def sync(fd):
    path = Path(os.readlink(f'/proc/self/fd/{fd}'))
    seen.append(str(path))
    if path.name == 'copied.txt' and '.videobatch_update_' in str(path):
        if failure == 'kill':
            os._exit(97)
        if failure in ('enospc', 'eio'):
            raise OSError(errno.ENOSPC if failure == 'enospc' else errno.EIO, 'injected candidate sync failure')
    if path.name == 'nested' and '.videobatch_update_' in str(path) and failure == 'directory_eio':
        raise OSError(errno.EIO, 'injected directory sync failure')
    return real_sync(fd)
def report(path, payload):
    if path.name == '.install.update_pending.json':
        seen.append('AWAITING_FIRST_START' if 'phase' in payload else 'FIRST_JOURNAL')
    return real_report(path, payload)
with patch('videobatch_fast.paths.state_dir', return_value=root.parent / 'state'), patch.object(os, 'fsync', side_effect=sync), patch.object(updates, '_write_report', side_effect=report):
    result = updates.apply_update_package(package, root, '2.8.1-rc1', timeout=20)
print(json.dumps({'success': result.success, 'message': result.message, 'seen': seen, 'backup': result.backup}))
"""
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    process = subprocess.run(
        [sys.executable, "-c", worker, str(root), str(package), failure],
        env=env, timeout=30, capture_output=True, text=True,
    )
    journal = tmp_path / ".install.update_pending.json"
    assert outside.read_bytes() == b"outside-original"
    assert (older / "version.txt").read_bytes() == b"older"
    assert (root / "outside-link").is_symlink()
    if failure == "kill":
        assert process.returncode == 97, process.stderr
    else:
        assert process.returncode == 0, process.stderr
        result = json.loads(process.stdout)
        if failure == "none":
            assert result["success"], result["message"]
            seen = result["seen"]
            prefix = seen[:seen.index("FIRST_JOURNAL")]
            copied = next(Path(p) for p in prefix if p.endswith("/assets/nested/copied.txt"))
            candidate = copied.parents[2]
            ordered = [copied, copied.parent, copied.parent.parent, candidate, candidate.parent]
            positions = [max(i for i, value in enumerate(prefix) if value == str(p)) for p in ordered]
            assert positions == sorted(positions)
            activation = seen[seen.index("FIRST_JOURNAL") + 1:seen.index("AWAITING_FIRST_START")]
            # First journal write syncs install parent, then two cross-directory operations sync both.
            parents = [str(candidate.parent.parent), str(candidate.parent)]
            assert [path for path in activation if path in parents] == parents[:1] + parents * 2
            assert str(outside) not in seen
            assert (root / "version.txt").read_bytes() == b"new"
            assert (Path(result["backup"]) / "version.txt").read_bytes() == b"old"
            assert finish_local_update_first_start(root, normal_ui_ready=False) == "restored"
            return
        assert not result["success"], result["message"]
        assert "injected" in result["message"]
        assert "FIRST_JOURNAL" not in result["seen"]
    assert (root / "version.txt").read_bytes() == b"old"
    assert (nested / "copied.txt").read_bytes() == b"unchanged"
    assert not journal.exists()
    assert list(tmp_path.glob("install.backup_*")) == [older]


@pytest.mark.parametrize("reader", ["application", "external"])
def test_rollback_retries_work_directory_sync_before_removing_journal(tmp_path: Path, reader: str) -> None:
    root = tmp_path / "install"
    work = tmp_path / ".videobatch_update_pending"
    candidate = work / "candidate"
    backup = tmp_path / "install.backup_pending"
    root.mkdir()
    candidate.mkdir(parents=True)
    (root / "version.txt").write_text("new")
    (candidate / "version.txt").write_text("old")
    old = candidate.stat()
    journal = tmp_path / ".install.update_pending.json"
    journal.write_text(json.dumps({
        "schema_version": 1,
        "install_root": str(root),
        "candidate": str(candidate),
        "backup": str(backup),
        "old_device": old.st_dev,
        "old_inode": old.st_ino,
    }))
    if reader == "application":
        restore = recover_interrupted_update
        sync_scope, sync_name = vars(updates), "_fsync_directory"
    else:
        rescue = Path(__file__).resolve().parents[1] / "scripts/local_update_rescue.py"
        restore = runpy.run_path(str(rescue))["_restore"]
        sync_scope, sync_name = restore.__globals__, "_sync"
    real_sync = sync_scope[sync_name]
    seen = []

    def sync(path: Path) -> None:
        seen.append((path, journal.exists()))
        if path == work:
            raise OSError(errno.EIO, "injected work directory failure")
        real_sync(path)

    with patch.dict(sync_scope, {sync_name: sync}):
        with pytest.raises(OSError, match="injected work directory failure"):
            restore(root)
    assert journal.is_file()
    assert (root / "version.txt").read_text() == "old"
    assert (candidate / "version.txt").read_text() == "new"

    def retry_sync(path: Path) -> None:
        seen.append((path, journal.exists()))
        real_sync(path)

    seen.clear()
    with patch.dict(sync_scope, {sync_name: retry_sync}):
        assert not restore(root)
    assert (work, True) in seen
    assert seen[-1] == (tmp_path, False)
    assert not journal.exists()


@pytest.mark.parametrize("boundary", ["before_journal", "after_journal", "after_exchange", "after_backup", "before_confirmation", "journal_enospc"])
def test_update_process_boundary_preserves_user_data(tmp_path: Path, boundary: str) -> None:
    """Exercise real child-process death, not exception unwinding."""
    import signal
    install, package = UpdateIntegrityTests()._working_update(tmp_path)
    old_inode = install.stat().st_ino
    protected = [tmp_path / "original.mp4", tmp_path / "project.json",
                 tmp_path / "install.backup_existing" / "version.txt"]
    for path in protected:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"untouched:" + path.name.encode())
    before = [(p.read_bytes(), p.stat().st_ino) for p in protected]
    worker = """
import errno, os, signal, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as u
package, install = map(Path, sys.argv[1:3])
boundary = sys.argv[3]
write, exchange, replace = u._write_report, u._atomic_exchange_dirs, os.replace
def die():
    os.kill(os.getpid(), signal.SIGKILL)
def report(path, payload):
    if path == u._pending_update_path(install):
        if boundary == 'journal_enospc':
            raise OSError(errno.ENOSPC, 'injected full disk')
        if boundary == 'before_journal':
            die()
        write(path, payload)
        if boundary == 'after_journal' or (boundary == 'before_confirmation' and payload.get('phase') == 'awaiting_first_start'):
            die()
    else:
        write(path, payload)
def swap(a, b):
    exchange(a, b)
    if boundary == 'after_exchange':
        die()
def rename(a, b, *args, **kwargs):
    replace(a, b, *args, **kwargs)
    if boundary == 'after_backup' and Path(a).name == 'candidate' and Path(b).name.startswith('install.backup_'):
        die()
with patch.object(u, '_write_report', report), patch.object(u, '_atomic_exchange_dirs', swap), patch.object(os, 'replace', rename), patch('videobatch_fast.paths.state_dir', return_value=install.parent / 'state'):
    result = u.apply_update_package(package, install, '2.8.1-rc1', timeout=20)
    sys.exit(0 if not result.success and boundary == 'journal_enospc' else 99)
"""
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    result = subprocess.run([sys.executable, "-c", worker, str(package), str(install), boundary],
                            env=env, timeout=30, capture_output=True, text=True)
    assert result.returncode == (0 if boundary == "journal_enospc" else -signal.SIGKILL), result.stderr
    assert install.is_dir()
    if boundary == "before_confirmation":
        assert finish_local_update_first_start(install, normal_ui_ready=False) == "restored"
    else:
        recover_interrupted_update(install)
    assert install.stat().st_ino == old_inode
    assert (install / "version.txt").read_bytes() == b"old"
    assert not (tmp_path / ".install.update_pending.json").exists()
    assert [(p.read_bytes(), p.stat().st_ino) for p in protected] == before


@pytest.mark.parametrize("operation", ["recover", "confirm", "rollback", "external"])
@pytest.mark.parametrize("damage", ["dangling_journal", "install_symlink"])
def test_damaged_start_reference_fails_closed(tmp_path: Path, operation: str, damage: str) -> None:
    install = tmp_path / "install"
    actual = tmp_path / "actual"
    actual.mkdir()
    protected = actual / "version.txt"
    protected.write_bytes(b"confirmed")
    journal = tmp_path / ".install.update_pending.json"
    if damage == "dangling_journal":
        install.mkdir()
        journal.symlink_to(tmp_path / "missing-journal")
    else:
        install.symlink_to(actual, target_is_directory=True)
    (actual / "scripts").mkdir()
    (actual / "scripts/debug_launcher.py").write_text(
        "from pathlib import Path\nPath('started').touch()\n", encoding="utf-8",
    )
    before = protected.stat().st_ino
    try:
        if operation == "external":
            rescue = Path(__file__).resolve().parents[1] / "scripts/local_update_rescue.py"
            result = subprocess.run(
                [sys.executable, str(rescue), str(install)],
                capture_output=True, text=True, timeout=20,
            )
            assert result.returncode == 78, result.stderr
        else:
            with pytest.raises(OSError):
                if operation == "recover":
                    recover_interrupted_update(install)
                else:
                    finish_local_update_first_start(install, normal_ui_ready=operation == "confirm")
    finally:
        assert not (actual / "started").exists()
        assert protected.read_bytes() == b"confirmed"
        assert protected.stat().st_ino == before
        if damage == "dangling_journal":
            assert journal.is_symlink()
            assert not journal.exists()
        else:
            assert install.is_symlink()
            assert install.resolve() == actual


@pytest.mark.parametrize("revision, digest_name", [
    ("b22c91f25c5cfabdd7e4d7b0c334f92905dd3dcc", "_PRE_LINK_GUARD_RESCUE_SHA256"),
    ("ee2e32dda2dbf8613c4cf753ecb57829c5cf76e0", "_PRE_WORK_GUARD_RESCUE_SHA256"),
    ("ae2485d7040fdd01b3a5063ad6121ff625a7977d", "_PRE_ANCESTOR_GUARD_RESCUE_SHA256"),
])
def test_published_rescue_predecessor_migration(tmp_path: Path, revision: str, digest_name: str) -> None:
    root = tmp_path / "install"
    root.mkdir()
    repo = Path(__file__).resolve().parents[1]
    # Byte-for-byte historical controller fixtures remain available in shallow
    # CI checkouts and after the original development branches are deleted.
    previous = (repo / "tests/fixtures/update_rescue" / f"{revision}.txt").read_bytes()
    digest = hashlib.sha256(previous).hexdigest()
    assert digest == getattr(updates, digest_name)
    controller = tmp_path / ".install.independent_start.py"
    controller.write_bytes(previous)
    inode = controller.stat().st_ino
    wrapper = updates._ensure_independent_starter(root)
    archive = controller.with_name(f"{controller.name}.legacy-{digest}")
    assert archive.read_bytes() == previous
    assert archive.stat().st_ino == inode
    assert controller.read_bytes() == (repo / "scripts/local_update_rescue.py").read_bytes()
    assert updates._ensure_independent_starter(root) == wrapper


@pytest.mark.parametrize("operation", ["recover", "confirm", "rollback", "external"])
def test_redirected_update_work_directory_fails_closed(tmp_path: Path, operation: str) -> None:
    root = tmp_path / "install"
    root.mkdir()
    outside = tmp_path / "outside"
    old = outside / "candidate"
    old.mkdir(parents=True)
    (root / "version.txt").write_bytes(b"new")
    (old / "version.txt").write_bytes(b"old")
    work = tmp_path / ".videobatch_update_redirected"
    work.symlink_to(outside, target_is_directory=True)
    info = old.stat()
    journal = tmp_path / ".install.update_pending.json"
    raw = json.dumps({
        "schema_version": 1, "install_root": str(root),
        "candidate": str(work / "candidate"),
        "backup": str(tmp_path / "install.backup_previous"),
        "phase": "awaiting_first_start",
        "old_device": info.st_dev, "old_inode": info.st_ino,
    }).encode()
    journal.write_bytes(raw)
    root_inode = root.stat().st_ino
    if operation == "external":
        rescue = Path(__file__).resolve().parents[1] / "scripts/local_update_rescue.py"
        result = subprocess.run([sys.executable, str(rescue), str(root)],
                                capture_output=True, timeout=20)
        assert result.returncode == 78
    else:
        with pytest.raises((OSError, ValueError)):
            if operation == "recover":
                recover_interrupted_update(root)
            else:
                finish_local_update_first_start(root, normal_ui_ready=operation == "confirm")
    assert root.stat().st_ino == root_inode
    assert old.stat().st_ino == info.st_ino
    assert (root / "version.txt").read_bytes() == b"new"
    assert (old / "version.txt").read_bytes() == b"old"
    assert journal.read_bytes() == raw
    assert work.is_symlink()


@pytest.mark.parametrize("operation", ["recover", "confirm", "rollback", "external"])
@pytest.mark.parametrize("damage", ["ancestor_link", "missing_root"])
def test_invalid_installation_path_fails_closed(tmp_path: Path, operation: str, damage: str) -> None:
    real = tmp_path / "real"
    real.mkdir()
    actual = real / "install"
    if damage == "ancestor_link":
        actual.mkdir()
        (actual / "scripts").mkdir()
        (actual / "scripts/debug_launcher.py").write_text(
            "from pathlib import Path\nPath('started').touch()\n", encoding="utf-8")
        alias = tmp_path / "alias"
        alias.symlink_to(real, target_is_directory=True)
        root = alias / "install"
    else:
        root = actual
    if operation == "external":
        rescue = Path(__file__).resolve().parents[1] / "scripts/local_update_rescue.py"
        result = subprocess.run([sys.executable, str(rescue), str(root)],
                                capture_output=True, timeout=20)
        assert result.returncode == 78
    else:
        with pytest.raises(OSError):
            if operation == "recover":
                recover_interrupted_update(root)
            else:
                finish_local_update_first_start(root, normal_ui_ready=operation == "confirm")
    assert not (actual / "started").exists()
    assert actual.exists() == (damage == "ancestor_link")


@pytest.mark.parametrize("reader", ["application", "external"])
@pytest.mark.parametrize("boundary", ["after_exchange", "before_cleanup", "repeated", "enospc", "clean"])
def test_recovery_interruption_preserves_confirmed_installation(tmp_path: Path, reader: str, boundary: str) -> None:
    import signal

    root = tmp_path / "install"
    work = tmp_path / ".videobatch_update_pending"
    candidate = work / "candidate"
    backup = tmp_path / "install.backup_pending"
    root.mkdir()
    candidate.mkdir(parents=True)
    (root / "version.txt").write_text("new")
    (candidate / "version.txt").write_text("old")
    old = candidate.stat()
    journal = tmp_path / ".install.update_pending.json"
    journal.write_text(json.dumps({
        "schema_version": 1, "install_root": str(root),
        "candidate": str(candidate), "backup": str(backup),
        "old_device": old.st_dev, "old_inode": old.st_ino,
    }))
    protected = tmp_path / "original.mp4"
    protected.write_bytes(b"untouched")
    worker = """
import errno, os, runpy, signal, sys
from pathlib import Path
from unittest.mock import patch
import videobatch_fast.updates as u
root, rescue = map(Path, sys.argv[1:3])
reader, boundary = sys.argv[3:5]
if reader == 'application':
    restore = u.recover_interrupted_update
    scope, name = vars(u), '_fsync_directory'
else:
    restore = runpy.run_path(str(rescue))['_restore']
    scope, name = restore.__globals__, '_sync'
real = scope[name]
def sync(path):
    if boundary in ('after_exchange', 'repeated', 'enospc'):
        if boundary == 'enospc':
            raise OSError(errno.ENOSPC, 'injected recovery full disk')
        os.kill(os.getpid(), signal.SIGKILL)
    return real(path)
unlink = Path.unlink
def before_cleanup(path, *args, **kwargs):
    if path.name == '.install.update_pending.json':
        os.kill(os.getpid(), signal.SIGKILL)
    return unlink(path, *args, **kwargs)
try:
    with patch.dict(scope, {name: sync}):
        if boundary == 'before_cleanup':
            with patch.object(Path, 'unlink', before_cleanup):
                restore(root)
        else:
            restore(root)
except OSError as exc:
    if boundary != 'enospc' or exc.errno != errno.ENOSPC:
        raise
    sys.exit(75)
"""
    project = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(project / "src")}

    def invoke(stage: str) -> int:
        result = subprocess.run(
            [sys.executable, "-c", worker, str(root),
             str(project / "scripts/local_update_rescue.py"), reader, stage],
            env=env, timeout=30, capture_output=True, text=True,
        )
        return result.returncode

    expected = 0 if boundary == "clean" else 75 if boundary == "enospc" else -signal.SIGKILL
    assert invoke(boundary) == expected
    assert root.stat().st_ino == old.st_ino
    assert (root / "version.txt").read_text() == "old"
    assert (candidate / "version.txt").read_text() == "new"
    assert journal.exists() == (boundary != "clean")
    if boundary == "repeated":
        assert invoke(boundary) == -signal.SIGKILL
        assert journal.is_file()
    assert invoke("clean") == 0
    assert invoke("clean") == 0
    assert not journal.exists()
    assert root.stat().st_ino == old.st_ino
    assert protected.read_bytes() == b"untouched"
