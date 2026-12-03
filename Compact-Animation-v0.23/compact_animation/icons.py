import sys

if "PyQt6.QtCore" in sys.modules:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
else:
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def tool_icon(kind):
    pixels = QPixmap(20, 20)
    pixels.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixels)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#e3e3e3"))
    pen.setWidthF(1.5)
    painter.setPen(pen)
    if kind.startswith("zoom"):
        painter.drawEllipse(2, 2, 11, 11)
        painter.drawLine(11, 11, 17, 17)
        painter.drawLine(5, 7, 10, 7)
        if kind == "zoom-in":
            painter.drawLine(7, 5, 7, 10)
    elif kind in ("mirror-h", "mirror-v", "wrap"):
        if kind == "wrap":
            painter.drawRect(4, 4, 12, 12)
            painter.drawLine(4, 10, 16, 10)
            painter.drawLine(10, 4, 10, 16)
        elif kind == "mirror-h":
            painter.drawLine(10, 3, 10, 17)
            painter.drawLine(3, 14, 7, 6)
            painter.drawLine(7, 6, 7, 14)
            painter.drawLine(13, 6, 17, 14)
            painter.drawLine(13, 6, 13, 14)
        else:
            painter.drawLine(3, 10, 17, 10)
            painter.drawLine(6, 7, 14, 3)
            painter.drawLine(6, 7, 14, 7)
            painter.drawLine(6, 13, 14, 17)
            painter.drawLine(6, 13, 14, 13)
    elif kind == "group":
        painter.drawLine(2, 6, 7, 6)
        painter.drawLine(7, 6, 9, 8)
        painter.drawRect(2, 8, 15, 8)
    elif kind == "clone":
        painter.drawRect(3, 3, 9, 9)
        painter.drawRect(8, 8, 9, 9)
    elif kind == "clip":
        painter.drawLine(4, 4, 4, 12)
        painter.drawLine(4, 12, 14, 12)
        painter.drawLine(10, 8, 14, 12)
        painter.drawLine(10, 16, 14, 12)
    elif kind == "pin":
        painter.drawLine(7, 3, 13, 3)
        painter.drawLine(9, 3, 9, 9)
        painter.drawLine(6, 9, 14, 9)
        painter.drawLine(10, 9, 10, 17)
    else:
        painter.drawRect(3, 3, 12, 14)
        painter.drawLine(6, 10, 12, 10)
        if kind == "paint":
            painter.drawLine(9, 7, 9, 13)
    painter.end()
    return QIcon(pixels)
