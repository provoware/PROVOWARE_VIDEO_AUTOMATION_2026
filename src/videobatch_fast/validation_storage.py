"""Disk space checks, based on the already grouped filesystem estimates."""
import shutil

from .validation_issue import ValidationIssue

def validate_disk_space(requirements) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for requirement in requirements:
        directory = requirement.directories[0]
        try:
            free = shutil.disk_usage(directory).free
        except OSError as exc:
            issues.append(ValidationIssue(
                "DISK_CHECK_UNKNOWN", "Freien Speicher nicht überprüfbar",
                f"{directory}: {exc}",
                "Ziel-Laufwerk prüfen und genügend freien Speicher bereitstellen.",
                blocking=False,
            ))
            continue
        if free < requirement.required_bytes:
            targets = ", ".join(str(path) for path in requirement.directories)
            issues.append(ValidationIssue(
                "DISK_LOW",
                "Wenig freier Speicher",
                (
                    f"Ziel-Dateisystem für {targets} · frei: {free / 1024**3:.1f} GB · "
                    f"mit Sicherheitsreserve benötigt: {requirement.required_bytes / 1024**3:.1f} GB"
                ),
                "Wähle einen anderen Ordner oder erstelle einen Ausgabeordner auf einem Laufwerk mit mehr Platz.",
                actions=("choose_output", "create_output_folder"),
            ))
    return issues
