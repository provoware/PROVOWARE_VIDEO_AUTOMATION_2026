from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import toolchain  # noqa: E402
import toolchain_common as common  # noqa: E402

RUNTIME = {
    "cffi": "2.0.0",
    "cryptography": "50.0.0",
    "pyside6": "6.11.2",
    "pyside6-addons": "6.11.2",
    "pyside6-essentials": "6.11.2",
    "pycparser": "3.0",
    "shiboken6": "6.11.2",
}
QUALITY = {
    "bandit": "1.9.4",
    "coverage": "7.13.3",
    "mypy": "2.3.0",
    "pip-audit": "2.10.1",
    "pytest": "9.0.2",
    "pytest-cov": "7.0.0",
    "ruff": "0.16.1",
}
ALL = {**RUNTIME, **QUALITY}


def _wheel(path: Path, name: str, version: str) -> None:
    dist = name.replace("-", "_")
    metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{dist}-{version}.dist-info/METADATA", metadata)


def _fake_wheelhouse(path: Path, *, root: Path = ROOT) -> dict[str, object]:
    for name, version in ALL.items():
        _wheel(path / f"{name.replace('-', '_')}-{version}-py3-none-any.whl", name, version)
    old_root = common.ROOT
    try:
        common.ROOT = root
        manifest = common.build_manifest(path, root=root)
    finally:
        common.ROOT = old_root
    common.write_manifest(path, manifest)
    common.write_resolved_lock(path, manifest, common.load_contract(root))
    return manifest


def test_unified_contract_matches_all_exact_locks() -> None:
    contract = common.load_contract(ROOT)
    assert contract["release_target"] == json.loads((ROOT / "VERSION.json").read_text(encoding="utf-8"))["build"]
    assert common.expected_packages(contract, "runtime") == RUNTIME
    assert common.expected_packages(contract, "quality") == QUALITY
    assert common.expected_packages(contract, "all") == ALL
    assert common.read_exact_lock(ROOT / "config/requirements/requirements-toolchain.lock") == ALL


def test_only_one_canonical_contract_and_wheelhouse_exist() -> None:
    assert (ROOT / "config/contracts/TOOLCHAIN_CONTRACT.json").is_file()
    assert (ROOT / "toolchain_wheelhouse").is_dir()
    assert not (ROOT / "QUALITY_TOOLCHAIN_CONTRACT.json").exists()
    assert not (ROOT / "RUNTIME_ENVIRONMENT_CONTRACT.json").exists()
    assert not (ROOT / "quality_wheelhouse").exists()
    assert not (ROOT / "runtime_wheelhouse").exists()


def test_fake_unified_wheelhouse_verifies_and_detects_tampering(tmp_path: Path) -> None:
    wheelhouse = tmp_path / "toolchain_wheelhouse"
    wheelhouse.mkdir()
    _fake_wheelhouse(wheelhouse)
    contract = common.load_contract(ROOT)
    assert common.verify_wheelhouse(wheelhouse, contract) == []
    first = next(wheelhouse.glob("*.whl"))
    first.write_bytes(first.read_bytes() + b"tampered")
    errors = common.verify_wheelhouse(wheelhouse, contract)
    assert any("Wheelgröße" in error or "Prüfsumme" in error for error in errors)


def test_orchestrator_verifies_without_legacy_modules(tmp_path: Path) -> None:
    project = tmp_path / "project"
    scripts = project / "scripts"
    wheelhouse = project / "toolchain_wheelhouse"
    scripts.mkdir(parents=True)
    wheelhouse.mkdir()
    for filename in ("toolchain.py", "toolchain_common.py"):
        shutil.copy2(SCRIPTS / filename, scripts / filename)
    for filename in (
        "config/contracts/TOOLCHAIN_CONTRACT.json", "VERSION.json", "config/requirements/requirements.lock",
        "config/requirements/requirements-quality.lock", "config/requirements/requirements-toolchain.lock",
    ):
        destination = project / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / filename, destination)
    assert not (scripts / "quality_toolchain.py").exists()
    assert not (scripts / "runtime_toolchain.py").exists()
    _fake_wheelhouse(wheelhouse, root=project)
    completed = subprocess.run(
        [sys.executable, str(scripts / "toolchain.py"), "verify"],
        cwd=project, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    assert completed.returncode == 0, completed.stdout
    assert f"TOOLCHAIN_WHEELHOUSE_VERIFIED={len(ALL)}" in completed.stdout


def test_single_entrypoint_and_compatibility_wrappers_are_bound() -> None:
    entry = (ROOT / "scripts/cli/videobatch.sh").read_text(encoding="utf-8")
    start = (ROOT / "STARTEN.sh").read_text(encoding="utf-8")
    debug_launcher = (ROOT / "scripts" / "debug_launcher.py").read_text(encoding="utf-8")
    assert "scripts/toolchain.py" in entry
    assert "scripts/debug_launcher.py" in start
    assert 'str(ROOT / "scripts" / "bootstrap.py")' in debug_launcher
    assert "toolchain_python" in entry
    for filename in ("scripts/cli/start.sh", "scripts/install/setup.sh"):
        assert "videobatch.sh" in (ROOT / filename).read_text(encoding="utf-8")
    assert "--scope runtime" in (ROOT / "scripts/dev/runtime-toolchain.sh").read_text(encoding="utf-8")
    assert "--scope quality" in (ROOT / "scripts/dev/quality-toolchain.sh").read_text(encoding="utf-8")


def test_orchestrator_reports_wheelhouse_build_diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    output = "Paketdownload fehlgeschlagen. Detailprotokoll: /tmp/toolchain.log"
    completed = subprocess.CompletedProcess(["build"], 4, stdout=output)
    monkeypatch.setattr(toolchain, "run", lambda *args, **kwargs: completed)

    with pytest.raises(RuntimeError, match=r"Detailprotokoll: /tmp/toolchain\.log"):
        toolchain.build(common.load_contract(ROOT), allow_online=True, scope="quality")


def test_wheelhouse_resolver_legacy_and_external(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    contract = common.load_contract(ROOT)
    data = tmp_path / "data"
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.delenv("VIDEOBATCH_EXTERNAL_WHEELHOUSE", raising=False)
    assert common.resolve_wheelhouse_path(contract) == ROOT / contract["paths"]["wheelhouse"]
    monkeypatch.setenv("VIDEOBATCH_EXTERNAL_WHEELHOUSE", "1")
    path = common.resolve_wheelhouse_path(contract)
    assert path.parent == data / "VideoBatchFast" / "wheelhouses"
    assert path.name.startswith(common.toolchain_cache_key())
    assert toolchain.wheelhouse_path(contract) == path
    assert not data.exists()
    other = {**contract, "contract_id": "different-contract"}
    assert common.resolve_wheelhouse_path(other) != path


@pytest.mark.parametrize("kind", ["relative", "traversal", "ancestor_link", "leaf_link", "inside_install"])
def test_wheelhouse_resolver_rejects_unsafe_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    contract = common.load_contract(ROOT)
    monkeypatch.setenv("VIDEOBATCH_EXTERNAL_WHEELHOUSE", "1")
    data = tmp_path / "data"
    if kind == "relative":
        data = Path("relative")
    elif kind == "traversal":
        data = tmp_path / ".." / "data"
    elif kind == "ancestor_link":
        target = tmp_path / "target"
        target.mkdir()
        data.symlink_to(target, target_is_directory=True)
    elif kind == "inside_install":
        data = ROOT / "test-external-wheelhouse"
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    if kind == "leaf_link":
        path = common.resolve_wheelhouse_path(contract)
        path.parent.mkdir(parents=True)
        path.symlink_to(tmp_path / "missing", target_is_directory=True)
    with pytest.raises(ValueError):
        common.resolve_wheelhouse_path(contract)
