#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from toolchain_common import ROOT, expected_packages, load_contract, verify_wheelhouse
from toolchain import environment_ready, venv_python


def marker(ok: bool) -> str:
    return "✓" if ok else "✕"


def readable_file(path: Path) -> bool:
    return path.is_file() and not path.is_symlink() and os.access(path, os.R_OK)


def command_version(command: str) -> tuple[bool, str]:
    path = shutil.which(command)
    if not path:
        return False, "nicht gefunden"
    try:
        completed = subprocess.run(
            [path, "-version"], text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, check=False, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Prüfung fehlgeschlagen: {exc}"
    first = completed.stdout.splitlines()[0] if completed.stdout else path
    return completed.returncode == 0, first


def collect() -> dict[str, Any]:
    contract = load_contract()
    paths = contract["paths"]
    wheelhouse = ROOT / paths["wheelhouse"]
    errors = verify_wheelhouse(wheelhouse, contract, scope="runtime")
    python = venv_python(contract, "runtime")
    versions: dict[str, str] | str
    try:
        python = environment_ready(contract, "runtime")
        env_ok, versions = True, expected_packages(contract, "runtime")
    except RuntimeError as exc:
        env_ok, versions = False, str(exc)
    ffmpeg_ok, ffmpeg = command_version("ffmpeg")
    ffprobe_ok, ffprobe = command_version("ffprobe")
    disk = shutil.disk_usage(ROOT)
    scripts = {name: readable_file(ROOT / name) for name in (
        "STARTEN.sh", "scripts/cli/start.sh", "scripts/cli/videobatch.sh",
        "scripts/install/setup.sh", "scripts/dev/test.sh", "scripts/dev/quality.sh",
        "scripts/dev/verify_release.sh",
    )}
    root_writable = os.access(ROOT, os.W_OK | os.X_OK)
    return {
        "build": contract["release_target"],
        "project": {
            "path": str(ROOT),
            "complete": all((ROOT / name).is_file() for name in ("VERSION.json", "config/contracts/TOOLCHAIN_CONTRACT.json", paths["unified_lock"])),
            "writable": root_writable,
            "launchers": scripts,
        },
        "system": {
            "python": sys.version.split()[0],
            "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
            "ffmpeg": {"ok": ffmpeg_ok, "value": ffmpeg},
            "ffprobe": {"ok": ffprobe_ok, "value": ffprobe},
            "free_gib": round(disk.free / 1024**3, 2),
        },
        "wheelhouse": {
            "ok": not errors,
            "wheel_count": len(list(wheelhouse.glob("*.whl"))) if wheelhouse.is_dir() else 0,
            "errors": errors,
        },
        "environment": {"ok": env_ok, "python": str(python), "versions": versions},
    }


def print_human(report: dict[str, Any], *, brief: bool) -> int:
    project = report["project"]
    system = report["system"]
    wheelhouse = report["wheelhouse"]
    environment = report["environment"]
    launchers_ok = all(project["launchers"].values())
    rows = [
        (system["wayland"], "Wayland-Sitzung", "Umgebung erkannt; kein GUI-Start geprüft" if system["wayland"] else "nicht erkannt; kein GUI-Start geprüft"),
        (project["complete"], "Projektstruktur", "vollständig" if project["complete"] else "Pflichtdateien fehlen"),
        (project["writable"], "Projektordner", "beschreibbar" if project["writable"] else "nicht beschreibbar"),
        (launchers_ok, "Startdateien", "lesbar (Start über Bash)" if launchers_ok else "mindestens eine Datei fehlt oder ist nicht lesbar"),
        (system["ffmpeg"]["ok"], "FFmpeg", system["ffmpeg"]["value"]),
        (system["ffprobe"]["ok"], "FFprobe", system["ffprobe"]["value"]),
        (system["free_gib"] >= 2, "Freier Speicher", f"{system['free_gib']} GiB"),
        (wheelhouse["ok"], "Offline-Paketbasis", f"{wheelhouse['wheel_count']} Wheels" if wheelhouse["ok"] else "nicht vollständig; kein Reparaturversuch"),
        (environment["ok"], "Laufzeitumgebung", "startbereit" if environment["ok"] else "nicht verifiziert; keine Reparatur ausgeführt"),
    ]
    print(f"\nVIDEOBATCH-DIAGNOSE · {report['build']}")
    print(f"Projekt: {project['path']}\n")
    for ok, title, detail in rows:
        print(f"{marker(ok)} {title:<24} {detail}")
    if not brief and wheelhouse["errors"]:
        print("\nErkannte Paketbasis-Konflikte:")
        for error in wheelhouse["errors"][:8]:
            print(f"  • {error}")
    ready = all(ok for ok, _, _ in rows)
    print("\n" + ("✓ Vorprüfung bestanden. Kein GUI-Start ausgeführt." if ready else "! Vorprüfung meldet offene Punkte. Keine Reparatur ausgeführt."))
    if not ready:
        print("  Normaler Start: bash ./STARTEN.sh")
        print("  Offline-Vorbereitung: bash ./scripts/cli/videobatch.sh setup --offline-only")
    return 0 if ready else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Verständliche VideoBatch-Systemdiagnose")
    parser.add_argument("--brief", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = collect()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        print(f"Diagnose nicht abgeschlossen: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    return print_human(report, brief=args.brief)


if __name__ == "__main__":
    raise SystemExit(main())
