from __future__ import annotations

from .qt_adaptive_start_button import AdaptiveStartButton
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout
from .qt_desktop_actions import open_output_folder
from .qt_responsive_controls import ResponsiveControlRow


def build_footer(window, outer: QVBoxLayout) -> None:
    footer = QFrame()
    footer.setObjectName("actionFooter")
    window.action_footer = footer
    layout = QVBoxLayout(footer)
    layout.setContentsMargins(8, 4, 8, 4)
    layout.setSpacing(3)

    window.next_step = QLabel("Nächster Schritt: 1 · Dateien auswählen")
    window.next_step.setObjectName("nextStep")
    window.next_step.setAccessibleDescription("Der sichtbare Text nennt den aktuell empfohlenen nächsten Arbeitsschritt.")
    window.next_step.setWordWrap(True)
    window.next_step.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    layout.addWidget(window.next_step)

    window.activity_detail = QLabel("Keine Verarbeitung aktiv · bereit für neue Aufträge")
    window.activity_detail.setObjectName("subtitle")
    window.activity_detail.setAccessibleDescription("Der sichtbare Text beschreibt den aktuellen Arbeitszustand.")
    window.activity_detail.setWordWrap(True)
    layout.addWidget(window.activity_detail)

    # Small, always-visible production meters share the upper status dashboard.
    total_label = QLabel("Gesamt")
    window.progress = QProgressBar()
    window.progress.setRange(0, 100)
    window.progress.setAccessibleName("Gesamtfortschritt")
    window.progress.setFormat("Bereit · %p %")

    job_label = QLabel("Auftrag")
    window.job_progress = QProgressBar()
    window.job_progress.setObjectName("jobProgress")
    window.job_progress.setRange(0, 100)
    window.job_progress.setAccessibleName("Fortschritt des aktuellen Auftrags")
    window.job_progress.setFormat("Kein Auftrag aktiv · %p %")
    meters = window.progress_dashboard_layout
    meters.addWidget(total_label, 0, 0)
    meters.addWidget(window.progress, 0, 1)
    meters.addWidget(job_label, 1, 0)
    meters.addWidget(window.job_progress, 1, 1)

    window.cancel = QPushButton("Abbrechen")
    window.cancel.setObjectName("danger")
    window.cancel.setAccessibleDescription("Bricht die laufende Verarbeitung kontrolliert ab.")
    window.cancel.setEnabled(False)
    window.start = AdaptiveStartButton("▶ Videos erstellen")
    window.start.setObjectName("primary")
    window.start.setAccessibleName("Videos erstellen")
    window.start.setAccessibleDescription("Startet die geprüften Video-Aufträge.")
    window.start.setMinimumWidth(155)
    window.probe_button = QPushButton("▶ Probevideo · max. 10 Sekunden")
    window.probe_button.setObjectName("secondary")
    window.probe_button.setToolTip(
        "Erstellt ein kurzes Video nur aus dem ersten normalen Audio-/Medienpaar. "
        "Die Ausgabe landet getrennt im Probevideo-Ordner."
    )
    window.probe_button.setAccessibleName("Kurzes Probevideo aus dem ersten Dateipaar")
    # Start and cancellation must be reachable without scrolling the footer.
    # Keep the existing button objects and their production callbacks.
    window.production_action_bar = ResponsiveControlRow((window.cancel, window.start))
    window.production_action_bar.setObjectName("productionActionBar")
    window.production_action_bar.setAccessibleName("Produktion starten oder abbrechen")
    window._responsive_control_rows.append(window.production_action_bar)
    action_row = ResponsiveControlRow((window.probe_button,))
    window._responsive_control_rows.append(action_row)
    layout.addWidget(action_row)

    result_label = QLabel("Nach Abschluss")

    window.open_output = QPushButton("Ausgabeordner öffnen")
    window.open_output.setAccessibleDescription("Öffnet den Ordner mit den fertigen Videos.")
    window.open_output.setEnabled(False)
    window.open_output.clicked.connect(lambda: open_output_folder(window))
    window.show_result_log = QPushButton("Ergebnisprotokoll anzeigen")
    window.show_result_log.setAccessibleDescription("Öffnet die technischen Meldungen zum letzten Durchlauf.")
    window.show_result_log.setEnabled(False)
    window.show_result_log.clicked.connect(lambda: window.log_toggle.setChecked(True))
    window.open_probe_button = QPushButton("Probevideo öffnen")
    window.open_probe_button.setVisible(False)
    window.open_probe_button.setEnabled(False)
    result_row = ResponsiveControlRow((result_label, window.open_output, window.open_probe_button, window.show_result_log))
    window._responsive_control_rows.append(result_row)
    layout.addWidget(result_row)

    window._production_footer_widgets = [
        window.activity_detail,
        window.cancel, window.probe_button, window.start, result_label,
        window.open_output, window.open_probe_button, window.show_result_log,
    ]
    # At 800x600 and 200% zoom, production actions stay keyboard- and scroll-reachable.
    footer_scroll = QScrollArea()
    footer_scroll.setObjectName("actionFooterScroll")
    footer_scroll.setWidgetResizable(True)
    footer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    footer_scroll.setMinimumHeight(52)
    footer_scroll.setMaximumHeight(210)
    footer_scroll.setWidget(footer)
    window.action_footer_scroll = footer_scroll
    outer.addWidget(window.production_action_bar)
    outer.addWidget(footer_scroll)
