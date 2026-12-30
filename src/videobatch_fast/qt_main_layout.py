from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTabBar, QVBoxLayout, QWidget

from .qt_workspace_layout import build_footer, build_workflow_stack, set_workflow_route
from .qt_main_header import build_main_header
from .qt_main_settings import build_main_settings
from .qt_main_scale import install_view_scale
from .qt_main_focus import install_focus_visibility


def build_main_ui(window) -> None:
    root = QWidget()
    window.setCentralWidget(root)
    outer = QVBoxLayout(root)
    outer.setContentsMargins(10, 8, 10, 8)
    outer.setSpacing(5)

    header, title, subtitle, dashboard = build_main_header(window, outer)

    build_main_settings(window)

    # Permanent, novice-readable workspace navigation.
    tabs = QTabBar()
    tabs.setObjectName("mainNavigation")
    tabs.setExpanding(True)
    tabs.setAccessibleName("Arbeitsbereiche")
    for name in ("1 · Dateien", "2 · Ausgabe", "3 · Produktion", "Übersicht"):
        tabs.addTab(name)
    window.main_tabs = tabs
    routes = ("media", "effects", "queue", "dashboard")
    def navigate(index: int) -> None:
        route = routes[index]
        handler = getattr(window, "_route_workspace", None)
        if callable(handler):
            handler(route)
        else:
            set_workflow_route(window, route)
    tabs.currentChanged.connect(navigate)
    outer.addWidget(tabs)

    guide = QFrame()
    guide.setObjectName("workflowGuide")
    window.workflow_guide = guide
    guide_row = QHBoxLayout(guide)
    guide_row.setContentsMargins(12, 8, 12, 8)
    guide_row.setSpacing(8)
    guide_title = QLabel("Einfacher Ablauf")
    guide_title.setObjectName("guideTitle")
    guide_row.addWidget(guide_title)

    window.step_files = QLabel("1 · Dateien")
    window.step_output = QLabel("2 · Ausgabe")
    window.step_start = QLabel("3 · Start")
    for step in (window.step_files, window.step_output, window.step_start):
        step.setObjectName("stepChip")
        step.setAccessibleDescription("Schritt im einfachen Drei-Schritt-Ablauf.")
        guide_row.addWidget(step)
    guide_row.addStretch()
    outer.addWidget(guide)

    kpis = QHBoxLayout()
    kpis.setSpacing(8)
    window.kpi_values = {}
    window._kpi_cards = []
    for key, label in (
        ("audio", "Audios"), ("media", "Medien"), ("jobs", "Aufträge"),
        ("done", "Fertig"), ("active", "Aktiv"),
    ):
        card, value = window._kpi(label)
        window.kpi_values[key] = value
        window._kpi_cards.append(card)
        kpis.addWidget(card, 1)
    window.kpi_values["active"].setText("Nein")
    outer.addLayout(kpis)

    window._responsive_control_rows = []
    workflow = build_workflow_stack(window)
    outer.addWidget(window.media_import_bar)
    outer.addWidget(workflow, 1)

    window.audio.setAccessibleName("Audiodateien")
    window.media.setAccessibleName("Bilder und Videos")
    window.table.setAccessibleName("Automatische Auftragsliste")
    window.table.setAlternatingRowColors(True)
    window.output.setAccessibleName("Ausgabeordner")
    window.verification.setAccessibleName("Kontrolle nach der Erstellung")

    build_footer(window, outer)
    set_workflow_route(window, "media")

    install_view_scale(window, outer, header, tabs, title, subtitle, dashboard)

    install_focus_visibility(window)
