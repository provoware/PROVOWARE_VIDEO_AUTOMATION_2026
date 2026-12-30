from __future__ import annotations


from PySide6.QtGui import QKeySequence, QShortcut

from .qt_legacy_appearance import apply_theme
from .qt_workspace_layout import refresh_primary_action_caption


def install_view_scale(window, outer, header, tabs, title, subtitle, dashboard):
    def apply_scale() -> None:
        value = int(window.view_scale.currentData() or 100)
        apply_theme(window, value)
        window.table.verticalHeader().setDefaultSectionSize(round(38 * value / 100))
        # A compact title keeps all original font choices for the WORK controls;
        # only the decorative brand loses excess height on tiny screens.
        small_large = value >= 175 and window.width() <= 900
        # A short viewport needs the selected font, not a second scaling of
        # the header's decorative padding. Keep the primary actions intact.
        compact_height = small_large and window.height() <= 700
        # The measured 200% production viewport was 153px with a 155px
        # requirement. Reclaim decorative gaps, not readable text or controls.
        outer.setSpacing(3 if compact_height else 5)
        header.setVerticalSpacing(3 if compact_height else 5)
        for control in (window.compact_menu, window.view_scale):
            style = (
                f"min-height: {max(34, control.fontMetrics().height())}px; "
                "padding-top: 4px; padding-bottom: 4px;"
                if compact_height else ""
            )
            if control.styleSheet() != style:
                control.setStyleSheet(style)
        tab_style = "QTabBar::tab { padding: 4px 2px; }" if small_large else ""
        if tabs.styleSheet() != tab_style:
            tabs.setStyleSheet(tab_style)
        for button in (window.start, window.cancel):
            style = (
                f"min-height: {max(44, button.fontMetrics().height() + 4)}px; "
                "padding-top: 5px; padding-bottom: 5px;"
                if compact_height else ""
            )
            if button.styleSheet() != style:
                button.setStyleSheet(style)
        refresh_primary_action_caption(window)
        # The persistent next-step hint must show more than one line at 800x600.
        # It remains visible while the workflow itself can scroll vertically.
        window.action_footer_scroll.setMinimumHeight(82 if small_large else 52)
        # The decorative title stays readable beside status and zoom at 150–200 %.
        compact_brand = value >= 150 and window.width() <= 1100
        title.setText("VideoBatch" if small_large else "VideoBatch 2026")
        title.setStyleSheet("font-size: 24px; font-weight: 800;" if compact_brand else "")
        window.status.setStyleSheet(
            "font-size: 17px; padding: 3px 6px; font-weight: 800;" if small_large else ""
        )
        for button, full, short in getattr(window, "_source_action_labels", []):
            button.setText(short if small_large else full)
        for label_widget, full, short in getattr(window, "_source_header_labels", []):
            label_widget.setText(short if small_large else full)
        # Full headings remain available via tooltips and at normal screen sizes.
        full_headers = ("#", "Audio", "Medium", "Status", "Einzel-Fortschritt")
        short_headers = ("#", "Audio", "Bild", "Stand", "%")
        for column, full_label in enumerate(full_headers):
            header_item = window.table.horizontalHeaderItem(column)
            if header_item is not None:
                header_item.setText(short_headers[column] if small_large else full_label)
                header_item.setToolTip(full_label)
        compact = value >= 150
        window.menuBar().setVisible(not compact)
        window.compact_menu.setVisible(compact)
        window.dashboard_note_hint.setVisible(value < 175)
        subtitle.setVisible(value <= 110)
        window.load_dashboard.frame.setVisible(not compact)
        route = getattr(window, "_active_workflow_route", "media")
        dashboard.setVisible(not compact or route == "queue")
        window.settings_grid.set_zoom_percent(value)
        window.source_columns.set_zoom_percent(value)
        for control_row in window._responsive_control_rows:
            control_row.set_zoom_percent(value)

    window.view_scale.currentIndexChanged.connect(apply_scale)
    window._scale_shortcuts = []
    for key, step in (("Ctrl+Alt+Up", 1), ("Ctrl+Alt+Down", -1)):
        shortcut = QShortcut(QKeySequence(key), window)
        shortcut.activated.connect(
            lambda delta=step: window.view_scale.setCurrentIndex(
                max(0, min(window.view_scale.count() - 1, window.view_scale.currentIndex() + delta))
            )
        )
        window._scale_shortcuts.append(shortcut)
    reset = QShortcut(QKeySequence("Ctrl+Alt+0"), window)
    reset.activated.connect(lambda: window.view_scale.setCurrentIndex(window.view_scale.findData(110)))
    window._scale_shortcuts.append(reset)
    window._apply_view_scale = apply_scale
    apply_scale()
