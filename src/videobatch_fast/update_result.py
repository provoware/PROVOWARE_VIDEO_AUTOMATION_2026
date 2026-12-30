from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class UpdateInstallResult:
    success: bool
    version: str
    message: str
    backup: str = ""
    report: str = ""
