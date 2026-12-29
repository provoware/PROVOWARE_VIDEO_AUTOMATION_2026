#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "resources" / "reference" / "laienmodus_einfach_reference.png"
TARGET = ROOT / "resources" / "reference" / "laienmodus_einfach_analysis.json"


def dominant_colors(image: QImage, limit: int = 20) -> list[tuple[tuple[int, int, int], int]]:
    reduced = image.scaled(200, 160, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    counts = Counter((c.red(), c.green(), c.blue()) for y in range(reduced.height())
                     for x in range(reduced.width()) for c in (reduced.pixelColor(x, y),))
    boxes = [list(counts.items())]
    while len(boxes) < limit:
        candidates = [
            (max(max(c[axis] for c, _ in box) - min(c[axis] for c, _ in box) for axis in range(3)), i)
            for i, box in enumerate(boxes) if len(box) > 1
        ]
        if not candidates:
            break
        _, index = max(candidates)
        box = boxes.pop(index)
        channel = max(range(3), key=lambda axis: max(c[axis] for c, _ in box) - min(c[axis] for c, _ in box))
        box.sort(key=lambda item: (item[0][channel], item[0]))
        half = sum(weight for _, weight in box) / 2
        total = 0
        split = 1
        for split, (_, weight) in enumerate(box[:-1], 1):
            total += weight
            if total >= half:
                break
        boxes.extend((box[:split], box[split:]))
    palette: Counter[tuple[int, int, int]] = Counter()
    for box in boxes:
        weight = sum(n for _, n in box)
        rgb = tuple(round(sum(c[a] * n for c, n in box) / weight) for a in range(3))
        palette[rgb] += weight
    return palette.most_common(limit)


def main() -> int:
    reader = QImageReader(str(SOURCE))
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 25_000_000:
        raise ValueError("Referenzbild fehlt oder überschreitet das Pixelbudget.")
    image = reader.read()
    if image.isNull():
        raise ValueError(reader.errorString())
    colors = dominant_colors(image)
    payload = {
        "schema_version": 1,
        "source": SOURCE.relative_to(ROOT).as_posix(),
        "dimensions": {"width": image.width(), "height": image.height()},
        "dominant_colors": [
            {"hex": "#%02x%02x%02x" % color, "rgb": list(color), "weight": count}
            for color, count in colors
        ],
        "requirements": {
            "background": "sehr dunkel, leicht oliv-grün",
            "frames": "warm-goldene Kontur",
            "primary_tiles": ["gold", "magenta", "grün", "blau"],
            "hierarchy": ["Titel", "Begrüßung", "Hauptkacheln", "Assistent/Tipps", "Schnellaktionen"],
            "interaction": "große Buttons, klare Hilfetexte, laienoptimierte Assistentenlogik"
        }
    }
    TARGET.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"DESIGNANALYSE ERZEUGT: {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
