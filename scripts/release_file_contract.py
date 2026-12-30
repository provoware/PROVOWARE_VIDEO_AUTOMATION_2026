#!/usr/bin/env python3
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path, PurePosixPath

EXCLUDE_PARTS = frozenset(
    {
        "__pycache__",
        ".git",
        ".pytest_cache",
        ".venv",
        ".quality-venv",
        ".videobatch-venv",
        ".quality-toolchain-backups",
        "build",
        "dist",
        "visual_actual",
        "quarantine",
        "keys",
        "diagnostics",
        "actual",
        "diff",
        "archive",
        "matrix-logs",
        "matrix-status",
        "warmup-metrics",
        "release-audit",
        "debugging",
    }
)
EXCLUDE_SUFFIXES = frozenset({".pyc", ".pyo", ".pvak", ".coverage"})
EXCLUDE_FILES = frozenset(
    {
        ".gitattributes",
        "RELEASE_MANIFEST.json",
        "PROJECT_FILE_INDEX.json",  # generated index must not hash the release manifest back
        "STABLE_UPDATE_MANIFEST.json",
        "modern_visual_contact_sheet.png",
        ".coverage",
        "CI_PACKAGE_METRICS.json",
        "FFMPEG_TOOLCHAIN.json",
        "RELEASE_LITERAL_HYGIENE.json",
        "KUBUNTU_CACHE_STATUS.json",
        "KUBUNTU_CACHE_STATUS.md",
        "KUBUNTU_MATRIX_SUMMARY.json",
        "KUBUNTU_MATRIX_SUMMARY.md",
        "KUBUNTU_PR_MATRIX_SUMMARY.json",
        "KUBUNTU_PR_MATRIX_SUMMARY.md",
        "cache-inventory.json",
    }
)


# Only immutable evidence and the generators required by the strict update
# selftest may cross the diagnostics/archive exclusion. Never allow whole
# directories: local logs and unrelated historical artifacts are not payload.
REQUIRED_RELEASE_EVIDENCE = frozenset({
    "diagnostics/release_readiness/CANDIDATE_PR240_CI_EVIDENCE.json",
    "diagnostics/release_readiness/CANDIDATE_PR240_QUALITY_STATUS.json",
    "diagnostics/release_readiness/HISTORICAL_RC24_RELEASE_MANIFEST.json",
    "diagnostics/release_readiness/KUBUNTU_OPERATOR_ACCEPTANCE_2026-09-29.json",
    "diagnostics/release_readiness/LONG_RENDER_OPERATOR_ACCEPTANCE_2026-09-29.json",
    "diagnostics/release_readiness/RELEASE_EVIDENCE.json",
    "diagnostics/release_readiness/generate_candidate_quality.py",
    "diagnostics/release_readiness/generate_from_evidence.py",
    "docs/archive/rc24/CODE_QUALITY_REPORT_2.8.3-rc24_save_.md",  # release-literal: allow[immutable historical RC24 evidence filename]
    "docs/archive/rc24/FINAL_AUDIT_2.8.3-rc24_save_.md",  # release-literal: allow[immutable historical RC24 evidence filename]
    "docs/archive/rc24/FRESH_PACKAGE_REPORT_save_.md",
    "docs/archive/rc24/IMPLEMENTATION_REPORT_2.8.3-rc24_save_.md",  # release-literal: allow[immutable historical RC24 evidence filename]
    "docs/archive/rc24/RELEASE_NOTES_save_.md",
    "docs/archive/rc24/TEST_REPORT_save_.md",
    "docs/archive/rc24/VideoBatch_Fast_2.8.3-rc24_BUILD_REPORT_save_.json",  # release-literal: allow[immutable historical RC24 evidence filename]
})


class ReleaseFileSelectionError(RuntimeError):
    """Raised when a Git-backed release source set cannot be determined safely."""


def included_release_path(root: Path, path: Path) -> bool:
    """The shared name-based release exclusions, independent of file type."""
    rel = path.relative_to(root)
    if path.name in EXCLUDE_FILES or path.name.startswith(".coverage."):
        return False
    if path.suffix in EXCLUDE_SUFFIXES:
        return False
    if rel.as_posix() not in REQUIRED_RELEASE_EVIDENCE and any(part in EXCLUDE_PARTS for part in rel.parts):
        return False
    if any(part.startswith("dist-matrix-") for part in rel.parts):
        return False
    if path.name.startswith("matrix-status-") and path.suffix == ".json":
        return False
    return True


def included_release_file(root: Path, path: Path) -> bool:
    """Return whether *path* belongs to the reproducible release source set."""
    return path.is_file() and not path.is_symlink() and included_release_path(root, path)


def _git_tracked_paths(root: Path) -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise ReleaseFileSelectionError(
            f"Git-Dateiliste kann nicht gestartet werden: {exc}"
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = os.fsdecode(exc.stderr).strip() or f"Exit-Code {exc.returncode}"
        raise ReleaseFileSelectionError(
            f"Git-Dateiliste kann nicht gelesen werden: {detail}"
        ) from exc

    paths: list[Path] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        relative = os.fsdecode(raw)
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts:
            raise ReleaseFileSelectionError(
                f"Unsicherer Git-Pfad in Dateiliste: {relative!r}"
            )
        paths.append(root.joinpath(*pure.parts))
    return paths


def selected_release_files(root: Path) -> list[Path]:
    """Return the deterministic release source set for *root*.

    In a Git worktree, the index is authoritative so CI-injected or otherwise
    untracked workspace files cannot alter the release manifest. A real
    Fresh-Extract without ``.git`` falls back to the filesystem contract.
    Git failures inside an existing worktree are fail-closed.
    """
    candidates = (
        _git_tracked_paths(root)
        if (root / ".git").exists()
        else list(root.rglob("*"))
    )
    return sorted(
        (path for path in candidates if included_release_file(root, path)),
        key=lambda path: path.relative_to(root).as_posix(),
    )


def candidate_release_files(root: Path) -> list[Path]:
    """Inspect an update candidate without trusting its Git index or links."""
    files: list[Path] = []
    for path in root.rglob("*"):
        if not included_release_path(root, path):
            continue
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise OSError(f"Nichtregulärer Eintrag im Release-Kandidaten: {path.relative_to(root)}")
        files.append(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())
