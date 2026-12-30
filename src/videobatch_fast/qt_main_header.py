from __future__ import annotations


from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QGridLayout, QLabel, QVBoxLayout, QWidget, QPushButton, QMenu

from .qt_theme import SCALE_LEVELS


def build_main_header(window, outer):
    # One shared heading row leaves more space for the actual media workspace.
    header = QGridLayout()
    header.setSpacing(5)
    header.setColumnStretch(0, 1)
    brand = QVBoxLayout()
    brand.setSpacing(0)
    title = QLabel("VideoBatch 2026")
    title.setObjectName("title")
    subtitle = QLabel("Kubuntu 26.04 · KDE Plasma · Wayland · Qt 6")
    subtitle.setObjectName("subtitle")
    subtitle.setWordWrap(True)

    window.status = QLabel("BEREIT")
    window.status.setObjectName("statusChip")
    window.status.setWordWrap(True)
    window.status.setAccessibleDescription(
        "Aktueller Programmstatus. Der sichtbare Text nennt den momentanen Zustand."
    )
    heading = QHBoxLayout()
    heading.setSpacing(10)
    heading.addWidget(title, alignment=Qt.AlignmentFlag.AlignVCenter)
    heading.addWidget(window.status, alignment=Qt.AlignmentFlag.AlignVCenter)
    heading.addStretch(1)
    brand.addLayout(heading)
    brand.addWidget(subtitle)
    header.addLayout(brand, 0, 0, 1, 2)

    view_label = QLabel("Schrift")
    window.view_scale = QComboBox()
    view_label.setBuddy(window.view_scale)
    window.view_scale.setAccessibleName("Schrift- und Ansichtsgröße")
    window.view_scale.setAccessibleDescription(
        "Verändert die Schrift und Bedienelemente zwischen 80 und 200 Prozent."
    )
    window.view_scale.setToolTip(
        "Schriftgröße · Strg+Alt+Pfeil hoch/runter · Strg+Alt+0 setzt auf 110 % zurück"
    )
    for value in SCALE_LEVELS:
        window.view_scale.addItem(f"{value} %", value)
    window.view_scale.setCurrentIndex(window.view_scale.findData(110))
    view_row = QHBoxLayout()
    view_row.setSpacing(5)
    view_row.addWidget(view_label)
    view_row.addWidget(window.view_scale)
    header.addLayout(view_row, 0, 3)

    # Large zoom keeps every menu accessible through the existing compact button.
    window.compact_menu = QPushButton("Menü")
    window.compact_menu.setAccessibleName("Alle Programmmenüs öffnen")
    def open_compact_menu() -> None:
        menu = QMenu(window)
        for action in window.menuBar().actions():
            menu.addAction(action)
        menu.exec(window.compact_menu.mapToGlobal(QPoint(0, window.compact_menu.height())))
        menu.deleteLater()
    window.compact_menu.clicked.connect(open_compact_menu)
    header.addWidget(window.compact_menu, 0, 2)
    window.compact_menu.hide()

    dashboard = QFrame()
    dashboard.setObjectName("compactStatusDashboard")
    window._compact_header_dashboard = dashboard
    dashboard_row = QHBoxLayout(dashboard)
    dashboard_row.setContentsMargins(4, 2, 4, 2)
    dashboard_row.setSpacing(6)
    dashboard_row.addWidget(window.load_dashboard.frame)

    # Keep both real progress meters, horizontally beside the CPU/RAM/SWAP
    # indicators instead of reserving a second full-width dashboard row.
    window.progress_dashboard = QWidget()
    window.progress_dashboard.setObjectName("progressDashboard")
    window.progress_dashboard_layout = QGridLayout(window.progress_dashboard)
    window.progress_dashboard_layout.setContentsMargins(2, 1, 2, 1)
    window.progress_dashboard_layout.setHorizontalSpacing(5)
    window.progress_dashboard_layout.setVerticalSpacing(2)
    window.progress_dashboard_layout.setColumnStretch(1, 1)
    dashboard_row.addWidget(window.progress_dashboard, 1)
    header.addWidget(dashboard, 2, 0, 1, 4)
    outer.addLayout(header)
    return header, title, subtitle, dashboard
