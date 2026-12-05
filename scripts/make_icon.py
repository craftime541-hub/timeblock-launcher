#!/usr/bin/env python3
"""Genera el icono de TimeBlock Launcher (PNG + ICO multi-tamaño).

No usa Pillow: dibuja con Qt y empaqueta los PNG en un contenedor ICO.
"""

from __future__ import annotations

import math
import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
BASE = 1024


def _pen(color: str, width: float) -> QPen:
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def draw_icon(size: int = BASE) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(size / BASE, size / BASE)

    # Fondo redondeado con la paleta azul/violeta del launcher.
    background = QPainterPath()
    background.addRoundedRect(QRectF(64, 64, 896, 896), 208, 208)
    gradient = QLinearGradient(96, 80, 928, 944)
    gradient.setColorAt(0.0, QColor("#4c6ef5"))
    gradient.setColorAt(0.52, QColor("#5b5bd6"))
    gradient.setColorAt(1.0, QColor("#7c3aed"))
    painter.fillPath(background, gradient)

    gloss = QLinearGradient(0, 64, 0, 520)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 46))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillPath(background, gloss)

    # Sombra del bloque.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(15, 23, 42, 90))
    painter.drawRoundedRect(QRectF(250, 352, 552, 546), 40, 40)

    # Bloque isométrico: cara superior, lateral y frontal.
    top = QPolygonF(
        [
            QPointF(238, 330),
            QPointF(356, 212),
            QPointF(890, 212),
            QPointF(772, 330),
        ]
    )
    right = QPolygonF(
        [
            QPointF(772, 330),
            QPointF(890, 212),
            QPointF(890, 744),
            QPointF(772, 862),
        ]
    )
    front = QRectF(238, 330, 534, 532)

    painter.setBrush(QColor("#fff8e7"))
    painter.setPen(_pen("#0f172a", 15))
    painter.drawPolygon(top)

    painter.setBrush(QColor("#d8bf92"))
    painter.drawPolygon(right)

    painter.setBrush(QColor("#f5e7c8"))
    painter.drawRoundedRect(front, 30, 30)

    # Bisel interior de la cara frontal.
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(_pen("#fffaf0", 10))
    painter.drawRoundedRect(QRectF(260, 352, 490, 488), 22, 22)

    # Carátula del reloj.
    center = QPointF(505, 596)
    radius = 188
    painter.setBrush(QColor("#0f172a"))
    painter.setPen(_pen("#e8d8b5", 12))
    painter.drawEllipse(center, radius, radius)

    # Marcas de las horas.
    for index in range(12):
        angle = math.radians(index * 30 - 90)
        major = index % 3 == 0
        outer = radius - 24
        inner = outer - (32 if major else 20)
        painter.setPen(_pen("#f8fafc", 11 if major else 6))
        painter.drawLine(
            QPointF(
                center.x() + math.cos(angle) * inner,
                center.y() + math.sin(angle) * inner,
            ),
            QPointF(
                center.x() + math.cos(angle) * outer,
                center.y() + math.sin(angle) * outer,
            ),
        )

    # Manecillas: 10:10, con segundero naranja.
    def hand(degrees: float, length: float, width: float, color: str) -> None:
        angle = math.radians(degrees - 90)
        painter.setPen(_pen(color, width))
        painter.drawLine(
            center,
            QPointF(
                center.x() + math.cos(angle) * length,
                center.y() + math.sin(angle) * length,
            ),
        )

    hand(300, 92, 17, "#f8fafc")  # hora: 10
    hand(60, 138, 12, "#f8fafc")  # minuto: 2
    hand(192, 152, 5, "#fb923c")  # segundero

    painter.setBrush(QColor("#fb923c"))
    painter.setPen(_pen("#0f172a", 6))
    painter.drawEllipse(center, 17, 17)
    painter.setBrush(QColor("#fff7ed"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(QPointF(center.x() - 5, center.y() - 5), 5, 5)

    painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    data = QBuffer()
    data.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(data, "PNG")
    data.close()
    return bytes(data.data())


def write_ico(path: Path, sizes: tuple[int, ...]) -> None:
    entries: list[tuple[int, bytes]] = []
    for size in sizes:
        scaled = draw_icon(BASE).scaled(
            size,
            size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        entries.append((size, png_bytes(scaled)))

    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = bytearray()
    payload = bytearray()
    for size, data in entries:
        directory += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        payload += data
        offset += len(data)

    path.write_bytes(header + bytes(directory) + bytes(payload))


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    ASSETS.mkdir(parents=True, exist_ok=True)

    icon = draw_icon(BASE)
    png_path = ASSETS / "timeblock.png"
    ico_path = ASSETS / "timeblock.ico"
    icon.save(str(png_path), "PNG")
    write_ico(ico_path, (16, 24, 32, 48, 64, 128, 256))

    print(f"PNG: {png_path}")
    print(f"ICO: {ico_path} ({ico_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
