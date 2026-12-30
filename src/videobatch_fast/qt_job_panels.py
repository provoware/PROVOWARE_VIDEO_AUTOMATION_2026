from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QPlainTextEdit, QPushButton, QTableWidget, QToolButton, QVBoxLayout, QWidget
from .media_index_preferences import load_exclusions
from .qt_ui_polish import configure_job_table, field_label
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qt_ui import VideoBatchQtWindow


def queue_panel(self: VideoBatchQtWindow) -> QWidget:
    panel, layout = self._panel(
        "Kontrolle · automatische Paarung",
        "Hier nur prüfen: 1. Audio + 1. Medium = 1 Video. Du musst hier nichts einstellen.",
    )
    self.pairing_summary_label = QLabel("Bitte zuerst Audio und Bilder/Videos auswählen.")
    self.pairing_summary_label.setObjectName("pairingReadiness")
    self.pairing_summary_label.setWordWrap(True)
    self.pairing_summary_label.setAccessibleName("Bereitschaft und Dateipaarung")
    layout.addWidget(self.pairing_summary_label)
    self.table = QTableWidget(0, 5)
    configure_job_table(self.table)
    layout.addWidget(self.table, 1)
    self.log_toggle = QToolButton()
    self.log_toggle.setText("▸ Technische Meldungen anzeigen")
    self.log_toggle.setCheckable(True)
    self.log_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    layout.addWidget(self.log_toggle)
    self.log = QPlainTextEdit()
    self.log.setReadOnly(True)
    self.log.setMaximumBlockCount(1000)
    self.log.setMaximumHeight(120)
    self.log.setPlaceholderText("Technische Diagnose- und FFmpeg-Meldungen …")
    self.log.setVisible(False)
    layout.addWidget(self.log)
    self.log_toggle.toggled.connect(self._toggle_log)
    return panel


def settings_panel(self: VideoBatchQtWindow) -> QWidget:
    panel, layout = self._panel(
        "Erweiterte Einstellungen",
        "Hier stehen selten benötigte Prüf- und Sicherheitsoptionen. "
        "Die alltäglichen Ausgabeoptionen stehen vor diesen Expertenoptionen.",
    )
    layout.addWidget(field_label("Kontrolle nach der Erstellung"))
    # Compatibility-only adapter for older project/playlist services.
    # Not displayed; the authoritative values live in dashboard_settings.
    self.mode = QComboBox()
    self.mode.addItem("Dashboard-Vorgaben", "custom")
    self.verification = QComboBox()
    self.verification.addItems(["Vollständig", "Schnell"])
    self.verification.setToolTip("Vollständig überprüft das fertige Video genauer.")
    layout.addWidget(self.verification)
    self.exclusions_toggle = QToolButton()
    self.exclusions_toggle.setText("▸ Eigene Programmierordner auslassen")
    self.exclusions_toggle.setCheckable(True)
    self.exclusions_toggle.setAccessibleDescription(
        "Optional. Ordner innerhalb von Videos, Downloads und Bilder gezielt auslassen."
    )
    layout.addWidget(self.exclusions_toggle)
    exclusions_box = QFrame()
    exclusion_layout = QVBoxLayout(exclusions_box)
    exclusion_layout.setContentsMargins(6, 4, 6, 4)
    exclusions_box.setVisible(False)
    self.exclusions_toggle.toggled.connect(exclusions_box.setVisible)
    exclusion_layout.addWidget(field_label("Ordner bei der Mediensuche auslassen"))
    info = QLabel(
        "Hier kannst du eigene Programmierordner in Videos, Downloads oder Bilder "
        "ausschließen. Ein vollständiger Ordnerpfad pro Zeile. "
        "Andere Dateien werden ohnehin ignoriert."
    )
    info.setWordWrap(True)
    exclusion_layout.addWidget(info)
    self.media_exclusions = QPlainTextEdit()
    self.media_exclusions.setAccessibleName("Ausgeschlossene Projektordner")
    self.media_exclusions.setPlaceholderText(
        str(Path.home() / "Downloads" / "Mein-Programmierprojekt")
    )
    self.media_exclusions.setMaximumHeight(94)
    try:
        self.media_exclusions.setPlainText(
            "\n".join(str(path) for path in load_exclusions())
        )
    except ValueError:
        self.media_exclusions.setPlaceholderText(
            "Gespeicherte Liste ist beschädigt. Bitte hier neue Ordner eingeben."
        )
    exclusion_layout.addWidget(self.media_exclusions)
    self.browse_exclusion_button = QPushButton("Projektordner auswählen …")
    self.browse_exclusion_button.clicked.connect(self._browse_media_exclusion)
    exclusion_layout.addWidget(self.browse_exclusion_button)
    self.save_exclusions_button = QPushButton("Ausgeschlossene Ordner speichern")
    self.save_exclusions_button.clicked.connect(self._save_media_exclusions)
    exclusion_layout.addWidget(self.save_exclusions_button)
    self.media_exclusion_status = QLabel("")
    self.media_exclusion_status.setObjectName("subtitle")
    self.media_exclusion_status.setWordWrap(True)
    exclusion_layout.addWidget(self.media_exclusion_status)
    layout.addWidget(exclusions_box)
    self.details_toggle = QToolButton()
    self.details_toggle.setText("▸ Technische Details und Sicherheit")
    self.details_toggle.setCheckable(True)
    layout.addWidget(self.details_toggle)
    self.safety_details = QLabel(
        "Originaldateien bleiben unverändert.\n"
        "Ausgaben erhalten eindeutige Dateinamen.\n"
        "VideoBatch kann die Verarbeitung kontrolliert abbrechen."
    )
    self.safety_details.setObjectName("subtitle")
    self.safety_details.setWordWrap(True)
    self.safety_details.setVisible(False)
    layout.addWidget(self.safety_details)
    self.details_toggle.toggled.connect(self._toggle_details)
    self.runtime = QLabel()
    self.runtime.setObjectName("subtitle")
    layout.addWidget(self.runtime)
    layout.addStretch()
    self._runtime_state()
    return panel
