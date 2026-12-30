from __future__ import annotations
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qt_phase2 import VideoBatchQtPhase2Window


def dialogs_panel(self: VideoBatchQtPhase2Window) -> QWidget:
    panel = QWidget()
    layout = QVBoxLayout(panel)
    intro = QLabel(
        "Native Qt-Dialoge. Die bisherigen Tk-Dialoge bleiben nur im Legacy-Pfad "
        "und werden vom Phase-2-Start nicht benötigt."
    )
    intro.setObjectName("subtitle")
    intro.setWordWrap(True)
    layout.addWidget(intro)

    grid = QGridLayout()
    buttons = (
        ("Audio-Browser", self._browse_audio),
        ("Medien-Browser", self._browse_media),
        ("Plugin-Freigabe", self._show_plugin_dialog),
        ("Plugin-Entscheidung", self._show_plugin_decision),
        ("Update-Assistent", self._show_update_dialog),
        ("Recovery", self._show_recovery_dialog),
        ("Ablageprüfung", self._show_archive_dialog),
        ("Visuelle Freigabe", self._show_visual_approval),
    )
    for index, (label, callback) in enumerate(buttons):
        button = QPushButton(label)
        button.clicked.connect(callback)
        grid.addWidget(button, index // 2, index % 2)
    layout.addLayout(grid)

    note = QLabel(
        "Hinweis: Die Dialoge führen nur die Entscheidung. "
        "Dateiänderungen, Updates, Recovery oder Signaturen werden weiterhin "
        "durch die bestehenden geprüften Core-Services ausgeführt."
    )
    note.setObjectName("subtitle")
    note.setWordWrap(True)
    layout.addWidget(note)
    layout.addStretch()
    return panel
