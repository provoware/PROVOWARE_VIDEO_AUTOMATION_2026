from __future__ import annotations
from PySide6.QtCore import QEvent, QSize
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton


class AdaptiveStartButton(QPushButton):
    """Keep the same action and fit its caption into the actual Qt text area."""

    FULL = "▶ Prüfen && Videos erstellen"
    SHORT = "▶ Prüfen && Starten"
    _CAPTIONS = {FULL, SHORT, FULL.replace("&&", "&"), SHORT.replace("&&", "&")}

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self.text() not in self._CAPTIONS:
            return hint
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = self.SHORT
        metrics = self.fontMetrics()
        text_size = QSize(metrics.horizontalAdvance("▶ Prüfen & Starten") + 4, metrics.height())
        compact = self.style().sizeFromContents(QStyle.ContentsType.CT_PushButton, option, text_size, self)
        # A long caption must not widen the row and cause repeated reflow.
        return QSize(compact.width(), hint.height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def refresh_caption(self) -> None:
        if self.text() not in self._CAPTIONS:
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        available = self.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, self).width()
        required = self.fontMetrics().horizontalAdvance(self.FULL.replace("&&", "&"))
        # Leave room for the existing focus border to grow by one pixel per side.
        caption = self.FULL if required + 4 <= available else self.SHORT
        if self.text() != caption:
            self.setText(caption)
        self.setToolTip(self.FULL.replace("&&", "&"))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.refresh_caption()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_caption()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.refresh_caption()


def refresh_primary_action_caption(window) -> None:
    start = getattr(window, "start", None)
    if isinstance(start, AdaptiveStartButton):
        start.refresh_caption()
