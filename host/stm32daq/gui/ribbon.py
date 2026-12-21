"""Small painted command icons for the capture ribbon/toolbar.

No external image files are needed; the icons are simple flat shapes drawn with
QPainter so the portable build and tests stay self-contained.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPen, QPolygonF


def make_icon(name: str) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    name = str(name).lower()
    try:
        if name == "record":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#e5484d"))
            painter.drawEllipse(QRectF(7, 7, 18, 18))
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QRectF(12, 12, 8, 8))
        elif name == "stop":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#e5484d"))
            painter.drawRoundedRect(QRectF(7, 7, 18, 18), 3, 3)
        elif name == "play":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#46a758"))
            painter.drawPolygon(
                QPolygonF([QPointF(10, 7), QPointF(25, 16), QPointF(10, 25)])
            )
        elif name == "pause":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#4c8dff"))
            painter.drawRoundedRect(QRectF(9, 7, 5, 18), 1, 1)
            painter.drawRoundedRect(QRectF(18, 7, 5, 18), 1, 1)
        elif name == "trigger":
            painter.setPen(QPen(QColor("#ffd43b"), 1.5))
            painter.setBrush(QColor("#ff922b"))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(18, 3),
                        QPointF(7, 18),
                        QPointF(14, 18),
                        QPointF(12, 29),
                        QPointF(25, 13),
                        QPointF(17, 13),
                    ]
                )
            )
        elif name == "setup":
            pen = QPen(QColor("#9ecbff"), 2.5)
            painter.setPen(pen)
            for y, knob in ((8, 11), (16, 21), (24, 14)):
                painter.drawLine(QPointF(4, y), QPointF(28, y))
                painter.setBrush(QColor("#ffffff"))
                painter.setPen(QPen(QColor("#4c8dff"), 2))
                painter.drawEllipse(QPointF(knob, y), 3.5, 3.5)
                painter.setPen(pen)
        elif name == "folder":
            painter.setPen(QPen(QColor("#b58900"), 1.5))
            painter.setBrush(QColor("#f2c94c"))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(4, 26),
                        QPointF(4, 8),
                        QPointF(12, 8),
                        QPointF(15, 11),
                        QPointF(28, 11),
                        QPointF(28, 26),
                    ]
                )
            )
        elif name == "marker":
            painter.setPen(QPen(QColor("#c9d1d9"), 2))
            painter.drawLine(QPointF(9, 4), QPointF(9, 29))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#ff922b"))
            painter.drawPolygon(
                QPolygonF([QPointF(10, 5), QPointF(25, 10), QPointF(10, 15)])
            )
        elif name == "scan":
            painter.setPen(QPen(QColor("#c9d1d9"), 2.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QRectF(5, 5, 15, 15))
            painter.drawLine(QPointF(18, 18), QPointF(27, 27))
        elif name == "connect":
            painter.setPen(QPen(QColor("#46a758"), 2.5))
            painter.setBrush(QColor("#46a758"))
            painter.drawLine(QPointF(6, 16), QPointF(26, 16))
            painter.drawEllipse(QPointF(6, 16), 3, 3)
            painter.drawEllipse(QPointF(26, 16), 3, 3)
            painter.drawLine(QPointF(16, 10), QPointF(16, 22))
        elif name == "disconnect":
            painter.setPen(QPen(QColor("#e5484d"), 3))
            painter.drawLine(QPointF(7, 7), QPointF(25, 25))
            painter.drawLine(QPointF(25, 7), QPointF(7, 25))
        elif name == "demo":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#4c8dff"))
            painter.drawEllipse(QRectF(4, 4, 24, 24))
            painter.setBrush(QColor("#ffffff"))
            painter.drawPolygon(
                QPolygonF([QPointF(13, 10), QPointF(23, 16), QPointF(13, 22)])
            )
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#8b98a5"))
            painter.drawEllipse(QRectF(8, 8, 16, 16))
    finally:
        painter.end()
    return QIcon(pixmap)
