from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QSlider, QHBoxLayout, QLabel, QWidget, QLineEdit, QPushButton

from .qt_adaptive_settings import ResponsiveSettingsPanel
from .dashboard_settings import RESOLUTION_LABELS, QUALITY_LABELS, EFFECT_LABELS
from .effects import TRANSITIONS


def build_main_settings(window):
    # Responsive settings follow the same 120×80 reference logic as the lists.
    # Keep every existing control object and its signal handlers unchanged.
    window.settings_grid = ResponsiveSettingsPanel()
    window.settings_grid.setAccessibleName("Grundeinstellungen für die Videoausgabe")
    # The whole output page already scrolls; a second 140px scroll area
    # would hide ordinary settings and trap wheel/keyboard navigation.
    window.settings_view = window.settings_grid

    window.resolution = QComboBox()
    for value, label in RESOLUTION_LABELS.items():
        window.resolution.addItem(label, value)
    window.quality = QComboBox()
    for value, label in QUALITY_LABELS.items():
        window.quality.addItem(label, value)
    window.effect = QComboBox()
    for value, label in EFFECT_LABELS.items():
        window.effect.addItem(label, value)
    window.output = QLineEdit()
    window.output_button = QPushButton("Wählen …")
    window.output_button.setObjectName("secondary")
    window.output.setAccessibleName("Ordner für fertige Videos")
    window.output.setToolTip("In diesem Ordner speichert VideoBatch die fertigen Videos.")
    window.resolution.setToolTip("Bildgröße: Full HD ist für viele Videos ein guter Standard.")
    window.quality.setToolTip("Ausgewogen: guter Kompromiss zwischen Dauer und Dateigröße.")
    window.effect.setToolTip("Ändert nur den Bildeffekt. Überblendungen sind eine erweiterte Einstellung.")

    state = window.dashboard_settings
    for widget, key in ((window.resolution, state.resolution),
                        (window.quality, state.quality), (window.effect, state.effect)):
        index = widget.findData(key)
        if index >= 0:
            widget.setCurrentIndex(index)
    window.output.setText(str(state.output_dir))

    output_box = QWidget()
    output_row = QHBoxLayout(output_box)
    output_row.setContentsMargins(0, 0, 0, 0)
    output_row.setSpacing(6)
    output_row.addWidget(window.output, 1)
    output_row.addWidget(window.output_button)

    window.settings_grid.add_field("Auflösung", window.resolution)
    window.settings_grid.add_field("Qualität", window.quality)
    window.settings_grid.add_field("Bildeffekt", window.effect)
    window.settings_grid.add_field("Ausgabeordner", output_box, buddy=window.output)

    # The original compact everyday controls remain; one additional row
    # exposes real rendering values without hiding them in legacy dialogs.
    window.effect_intensity = QSlider(Qt.Orientation.Horizontal)
    window.effect_intensity.setRange(0, 100)
    window.effect_intensity.setValue(state.effect_intensity)
    window.effect_intensity.setAccessibleName("Effektstärke von 0 bis 100 Prozent")
    window.effect_intensity.setToolTip("100 % = bisheriger Effekt, 0 % = kein Effekt.")
    window.intensity_value = QLabel(f"{state.effect_intensity} %")
    strength_box = QWidget()
    strength_row = QHBoxLayout(strength_box)
    strength_row.setContentsMargins(0, 0, 0, 0)
    strength_row.addWidget(window.effect_intensity, 1)
    strength_row.addWidget(window.intensity_value)
    window.settings_grid.add_field("Effektstärke", strength_box, buddy=window.effect_intensity)

    window.transition = QComboBox()
    for key, transition in TRANSITIONS.items():
        window.transition.addItem(transition.label, key)
    idx = window.transition.findData(state.transition)
    window.transition.setCurrentIndex(max(0, idx))
    window.transition.setAccessibleName("Videoblende: Ein- und Ausblendung")
    window.fade_seconds = QDoubleSpinBox()
    window.fade_seconds.setRange(0.0, 5.0)
    window.fade_seconds.setSingleStep(0.1)
    window.fade_seconds.setDecimals(1)
    window.fade_seconds.setSuffix(" s")
    window.fade_seconds.setValue(state.transition_duration)
    window.fade_seconds.setAccessibleName("Videoblenddauer in Sekunden")
    fade_box = QWidget()
    fade_row = QHBoxLayout(fade_box)
    fade_row.setContentsMargins(0, 0, 0, 0)
    fade_row.addWidget(window.transition, 1)
    fade_row.addWidget(window.fade_seconds)
    window.settings_grid.add_field("Videoblende", fade_box, buddy=window.transition)
    # Einstellungen stehen in Schritt 2, nicht auf jeder Hauptseite.
