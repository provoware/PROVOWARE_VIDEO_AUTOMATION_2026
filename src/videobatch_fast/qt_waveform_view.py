from __future__ import annotations
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget
from .audio_waveform import WaveformAnalysis


class WaveformSceneView(QWidget):
    """Qt/QPainter waveform with the same scene-marker semantics as the Tk view."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.analysis: WaveformAnalysis | None = None
        self.setMinimumHeight(230)

    def set_analysis(self, analysis: WaveformAnalysis | None) -> None:
        self.analysis = analysis
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = max(1, self.width())
        height = max(1, self.height())
        middle = height * 0.57

        painter.fillRect(self.rect(), QColor("#0a1119"))
        painter.setPen(QPen(QColor("#273244"), 1))
        painter.drawLine(0, int(middle), width, int(middle))

        analysis = self.analysis
        if analysis is None or not analysis.peaks:
            painter.setPen(QColor("#9eabc0"))
            painter.drawText(18, 30, "Audio auswählen und analysieren.")
            return

        peaks = analysis.peaks
        step = width / max(1, len(peaks) - 1)
        amplitude = height * 0.34
        upper = QPolygonF(
            [QPointF(index * step, middle - max(1.0, value * amplitude)) for index, value in enumerate(peaks)]
        )
        lower = QPolygonF(
            [QPointF(index * step, middle + max(1.0, value * amplitude * 0.55)) for index, value in enumerate(peaks)]
        )
        painter.setPen(QPen(QColor("#55b7ff"), 2))
        painter.drawPolyline(upper)
        painter.setPen(QPen(QColor("#316bf4"), 1))
        painter.drawPolyline(lower)

        marker_colors = {
            "intro": "#54d39a",
            "beat": "#55b7ff",
            "quiet": "#e6b84a",
            "drop": "#ff667f",
            "outro": "#9f7aea",
        }
        for row, marker in enumerate(analysis.markers):
            x = width * marker.time_seconds / max(analysis.duration, 0.001)
            color = QColor(marker_colors.get(marker.kind, "#e9eef7"))
            pen = QPen(color, 2)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(int(x), 12, int(x), height - 18)
            minutes, seconds = divmod(round(marker.time_seconds), 60)
            label = f"{marker.label} · {minutes}:{seconds:02d}"
            text_x = min(max(4, int(x) + 5), max(4, width - 190))
            painter.drawText(text_x, 26 + (row % 2) * 19, label)
