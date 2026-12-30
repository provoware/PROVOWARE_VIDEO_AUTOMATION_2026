from __future__ import annotations
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QSplitter, QScrollArea, QSizePolicy, QVBoxLayout, QWidget
from provoware_grid import choose_columns


class ResponsiveSourceColumns(QWidget):
    """Zwei per Maus verstellbare Quellenlisten; bei wenig Platz untereinander."""

    def __init__(self, audio_card: QWidget, media_card: QWidget) -> None:
        super().__init__()
        self.audio_card = audio_card
        self.media_card = media_card
        self.stacked = False
        self.column_ratio = (1, 1)
        self.zoom_percent = 110
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.splitter = QSplitter(Qt.Horizontal, self)
        self.splitter.setObjectName("sourceAreaSplitter")
        self.splitter.setAccessibleName("Trennlinie zwischen Audio- und Medienbereich")
        self.splitter.setToolTip("Trennlinie mit der Maus ziehen, um die Listenbreiten zu ändern.")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(12)
        self.splitter.setMinimumWidth(0)
        self.splitter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        for card in (audio_card, media_card):
            card.setMinimumWidth(0)
            card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.splitter.addWidget(card)
        layout.addWidget(self.splitter)
        self.splitter.splitterMoved.connect(self._remember_manual_sizes)
        self._apply_column_ratio()

    def _apply_column_ratio(self) -> None:
        old = self.splitter.blockSignals(True)
        try:
            self.splitter.setSizes(list(self.column_ratio))
        finally:
            self.splitter.blockSignals(old)

    def _remember_manual_sizes(self, _pos: int, _handle: int) -> None:
        """Beide Listen bleiben sichtbar; die manuelle Breite überlebt den Umbruch."""
        if self.stacked:
            return
        widths = self.splitter.sizes()
        if len(widths) == 2 and min(widths) > 0:
            self.column_ratio = tuple(widths)

    def set_column_ratio(self, left: int, right: int) -> None:
        """Die bisherigen drei Tastatur-Voreinstellungen bleiben verfügbar."""
        if (left, right) not in {(1, 1), (3, 2), (2, 3)}:
            return
        self.column_ratio = (left, right)
        if not self.stacked:
            self._apply_column_ratio()

    def set_zoom_percent(self, value: int) -> None:
        self.zoom_percent = value
        self._reflow()

    def _reflow(self) -> None:
        intrinsic = (
            max(0, self.audio_card.minimumSizeHint().width()),
            max(0, self.media_card.minimumSizeHint().width()),
        )
        columns = choose_columns(
            max(1, self.width()),
            zoom_percent=self.zoom_percent,
            panel_min_width=360,
            gap=self.splitter.handleWidth(),
            intrinsic_min_widths=intrinsic,
        )
        narrow = columns == 1
        if narrow == self.stacked:
            return
        self.stacked = narrow
        self.splitter.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)
        if narrow:
            self.splitter.setSizes([1, 1])
        else:
            self._apply_column_ratio()
        self.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reflow()


class VerticalSourcesScroll(QScrollArea):
    """Keep the real content width aligned with the visible viewport.

    Qt may honour a stale minimumSizeHint from the previous two-column
    arrangement after a 200-percent font change. Constrain the *scroll
    widget itself*; the responsive cards then reflow to a single column.
    """

    def _fit_width(self) -> None:
        content = self.widget()
        if content is None:
            return
        width = max(1, self.viewport().width())
        if content.width() != width or content.minimumWidth() != width:
            content.setFixedWidth(width)
            content.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_width()

    def setWidget(self, widget: QWidget) -> None:
        super().setWidget(widget)
        self._fit_width()
        QTimer.singleShot(0, self._fit_width)
