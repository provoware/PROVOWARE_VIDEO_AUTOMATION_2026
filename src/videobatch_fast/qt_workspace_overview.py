from __future__ import annotations
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout
from .project_state import append_project_note, default_project_file, project_notes_file
from .qt_responsive_controls import ResponsiveControlRow
from .qt_ui_polish import text_label
from .safe_io import SafeIoError


def _request_route(window, route: str) -> None:
    handler = getattr(window, "_route_workspace", None)
    if callable(handler):
        handler(route)
        return
    from .qt_workspace_layout import set_workflow_route
    set_workflow_route(window, route)
    target = {"media": window.audio, "effects": window.output, "queue": window.table}.get(route)
    if target is not None:
        target.setFocus()


def _overview_page(window) -> QFrame:
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    title = QLabel("Übersicht · Schnellnotiz")
    title.setObjectName("section")
    layout.addWidget(title)
    intro = QLabel(
        "Musik und Bilder auf der Seite Dateien wählen. Auflösung, Qualität, Effekt "
        "und Zielordner stehen in Schritt 2 bereit. Zum Starten Produktion öffnen."
    )
    intro.setObjectName("panelHint")
    intro.setWordWrap(True)
    layout.addWidget(intro)

    for label, description, route in (
        ("1 · Dateien", "Audio und Bilder/Videos auswählen und die Paarung prüfen.", "media"),
        ("2 · Ausgabe", "Einstellungen und Ausgabeziel auswählen.", "effects"),
        ("3 · Produktion", "Aufträge kontrollieren, starten und Fortschritt sehen.", "queue"),
    ):
        row = QFrame()
        row.setObjectName("overviewStep")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(10, 8, 10, 8)
        button = QPushButton(label)
        button.setObjectName("workspaceNav")
        button.setMinimumWidth(180)
        button.clicked.connect(lambda _checked=False, key=route: _request_route(window, key))
        hint = QLabel(description)
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        row_layout.addWidget(button)
        row_layout.addWidget(hint, 1)
        layout.addWidget(row)
    note_card = QFrame()
    note_card.setObjectName("sourceCard")
    note_layout = QVBoxLayout(note_card)
    note_layout.setContentsMargins(10, 10, 10, 10)
    note_layout.setSpacing(6)
    note_title = QLabel("Schnellnotiz zum Projekt")
    note_title.setObjectName("section")
    note_layout.addWidget(note_title)
    note_hint = text_label(
        "Eine Zeile eingeben und mit Enter oder „Anhängen“ speichern. "
        "Bestehende Notizen bleiben erhalten.", "panelHint", wrap=True,
    )
    window.dashboard_note_hint = note_hint
    note_layout.addWidget(note_hint)
    note_input = QLineEdit()
    note_input.setObjectName("dashboardNoteInput")
    note_input.setMaxLength(500)
    note_input.setPlaceholderText("Notiz eingeben …")
    note_input.setAccessibleName("Neue Projektnotiz")
    note_input.setAccessibleDescription("Eine Zeile. Mit Enter oder der Schaltfläche zeitgestempelt speichern.")
    note_input.setToolTip("Enter hängt die Notiz mit Datum und Uhrzeit an die TXT-Datei an.")
    note_title.setBuddy(note_input)
    note_button = QPushButton("Notiz anhängen")
    note_button.setObjectName("secondary")
    note_button.setAccessibleDescription("Hängt die Eingabe mit Zeitstempel an die feste Projekt-TXT an.")
    note_row = ResponsiveControlRow((note_input, note_button))
    window._responsive_control_rows.append(note_row)
    note_layout.addWidget(note_row)
    note_status = text_label("Bereit für eine Notiz.", "panelHint", wrap=True)
    note_status.setAccessibleName("Speicherstatus der Projektnotiz")
    note_layout.addWidget(note_status)
    note_file = text_label("", "helperText", wrap=True)
    note_file.setAccessibleName("Ablageort der Projektnotizen")
    note_layout.addWidget(note_file)
    window.dashboard_note_input = note_input
    window.dashboard_note_button = note_button
    window.dashboard_note_status = note_status
    window.dashboard_note_file = note_file

    def refresh_note_file() -> None:
        path = project_notes_file(getattr(window, "_project_file", None) or default_project_file())
        note_file.setText(f"TXT-Datei: {path}")
        note_file.setToolTip(str(path))

    def save_note() -> None:
        try:
            target, stamp = append_project_note(
                getattr(window, "_project_file", None) or default_project_file(), note_input.text(),
            )
        except ValueError as exc:
            note_status.setText(str(exc))
            note_input.setFocus()
            return
        except SafeIoError as exc:
            note_status.setText("Speicherstatus unklar · TXT-Datei vor erneutem Speichern prüfen.")
            QMessageBox.warning(
                panel, "Notiz: Speicherstatus unklar",
                "Die dauerhafte Dateisynchronisierung ist fehlgeschlagen. "
                "Der Eintrag könnte bereits in der TXT-Datei stehen. "
                f"Bitte vor einem erneuten Versuch nachsehen.\n\nGrund: {exc}",
            )
            return
        except OSError as exc:
            note_status.setText("Nicht gespeichert · Bitte Projektordner und Schreibrechte prüfen.")
            QMessageBox.warning(
                panel, "Notiz nicht gespeichert",
                "Die TXT-Datei konnte nicht ergänzt werden. Die Eingabe bleibt erhalten.\n\n"
                f"Grund: {exc}",
            )
            return
        note_input.clear()
        note_status.setText(f"Gespeichert: {stamp} · Eintrag angehängt.")
        note_file.setText(f"TXT-Datei: {target}")
        note_input.setFocus()

    window.refresh_dashboard_note_file = refresh_note_file
    refresh_note_file()
    note_input.returnPressed.connect(save_note)
    note_button.clicked.connect(save_note)
    # The requested one-line note stays near the top, before optional help links.
    layout.insertWidget(1, note_card)

    tools_hint = QLabel("Hilfe / Werkzeuge")
    tools_hint.setObjectName("section")
    layout.addWidget(tools_hint)
    hash_help = QPushButton("Hilfe: SHA-256 und Prüfstatus verstehen")
    hash_help.setObjectName("workspaceNav")
    hash_help.setAccessibleDescription(
        "Erklärt Dateifingerabdruck, Medienindex und Entwicklungsprüfungen."
    )
    hash_help.clicked.connect(
        lambda _checked=False: QMessageBox.information(
            panel,
            "SHA-256 und Prüfstatus",
            "SHA-256 ist ein digitaler Fingerabdruck des Dateiinhalts. "
            "Er hilft, Veränderungen an Dateien zu erkennen.\n\n"
            "Dein Medienindex zeigt Musik, Fotos und Videos. "
            "Der getrennte Projekt-Dateiindex ist ein Werkzeug für Entwickler "
            "und verändert keine Originalmedien.\n\n"
            "Ein bereits bestandener Entwicklungstest darf nur bei nachweislich "
            "gleichen Voraussetzungen erneut verwendet werden. "
            "Sicherheits- und Releaseprüfungen bleiben weiterhin Pflicht.\n\n"
            "Mehr: docs/BENUTZERHANDBUCH.md, Abschnitt SHA-256."
        )
    )
    layout.addWidget(hash_help)
    for text, route in (
        ("Bildvorschau öffnen", "preview"),
        ("Diashow öffnen", "slideshow"),
        ("Projektverwaltung", "project"),
        ("Hilfe öffnen", "help"),
        ("Diagnose öffnen", "diagnostics"),
    ):
        button = QPushButton(text)
        button.setObjectName("workspaceNav")
        button.clicked.connect(lambda _checked=False, key=route: _request_route(window, key))
        layout.addWidget(button)
    layout.addStretch()
    return panel
