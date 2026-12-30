from __future__ import annotations
from tkinter import Canvas, ttk
from .audio_waveform import WaveformAnalysis
from .theme import COLORS
from .text_resources import text


class WaveformSceneView(ttk.Frame):
    def __init__(self, parent) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.analysis: WaveformAnalysis | None = None
        self.canvas = Canvas(
            self,
            height=250,
            background=COLORS["preview"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.redraw())

    def set_analysis(self, analysis: WaveformAnalysis | None) -> None:
        self.analysis = analysis
        self.redraw()

    def redraw(self) -> None:
        self.canvas.delete("all")
        width = max(320, self.canvas.winfo_width())
        height = max(170, self.canvas.winfo_height())
        middle = height * 0.58
        self.canvas.create_line(0, middle, width, middle, fill=COLORS["border_subtle"])
        analysis = self.analysis
        if analysis is None or not analysis.peaks:
            self.canvas.create_text(
                18,
                18,
                anchor="nw",
                text=text("ui.slideshow.waveform.empty"),
                fill=COLORS["muted"],
                font=("DejaVu Sans", 11),
            )
            return
        points = analysis.peaks
        step = width / max(1, len(points) - 1)
        coordinates: list[float] = []
        amplitude = height * 0.35
        for index, value in enumerate(points):
            x = index * step
            y = middle - max(1.0, value * amplitude)
            coordinates.extend((x, y))
        if len(coordinates) >= 4:
            self.canvas.create_line(*coordinates, fill=COLORS["accent2"], width=2, smooth=True)
            mirrored: list[float] = []
            for index, value in enumerate(points):
                mirrored.extend((index * step, middle + max(1.0, value * amplitude * 0.55)))
            self.canvas.create_line(*mirrored, fill=COLORS["active"], width=1, smooth=True)

        marker_colors = {
            "intro": COLORS["success"],
            "beat": COLORS["accent2"],
            "quiet": COLORS["warning"],
            "drop": COLORS["danger"],
            "outro": COLORS["accent"],
        }
        for row, marker in enumerate(analysis.markers):
            x = width * marker.time_seconds / max(analysis.duration, 0.001)
            color = marker_colors.get(marker.kind, COLORS["text"])
            self.canvas.create_line(x, 12, x, height - 18, fill=color, width=2, dash=(5, 3))
            minutes, seconds = divmod(round(marker.time_seconds), 60)
            anchor = "w" if x < width * 0.78 else "e"
            offset = 5 if anchor == "w" else -5
            self.canvas.create_text(
                x + offset,
                14 + (row % 2) * 20,
                anchor=f"n{anchor}",
                text=f"{marker.label} · {minutes}:{seconds:02d}",
                fill=color,
                font=("DejaVu Sans", 9, "bold"),
            )
