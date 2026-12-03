import sys

from krita import Krita

if "PyQt6.QtCore" in sys.modules:
    from PyQt6.QtCore import pyqtSlot
    from PyQt6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget
else:
    from PyQt5.QtCore import pyqtSlot
    from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget


PRESETS = (
    ("Squares", tuple((str(size), size, size) for size in (1024, 2048, 4096))),
    ("Pixel art", tuple((str(size), size, size) for size in (8, 16, 32, 256))),
    ("Specific", (("GBC", 160, 144), ("GBA", 240, 160))),
)


def add_start_presets(main):
    open_button = main.findChild(QWidget, "openFileLink")
    if open_button is None:
        return
    start_column = open_button.parentWidget()
    if start_column.findChild(QWidget, "QuickStartCanvasPresets") is not None:
        return
    column = start_column.layout()
    if not isinstance(column, QVBoxLayout):
        return

    open_row = column.indexOf(open_button)
    if open_row < 0:
        for index in range(column.count()):
            row = column.itemAt(index).layout()
            if row is not None and row.indexOf(open_button) >= 0:
                open_row = index
                break
    if open_row < 0:
        return

    panel = StartPresets(main, start_column)
    column.insertWidget(open_row + 1, panel)
    return panel


class StartPresets(QWidget):
    def __init__(self, main, parent):
        super().__init__(parent)
        self.main = main
        self.setObjectName("QuickStartCanvasPresets")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)

        for row, (category, presets) in enumerate(PRESETS):
            grid.addWidget(QLabel(category, self), row, 0)
            for column, (name, width, height) in enumerate(presets):
                dimensions = f"{width} × {height}"
                system = width != height
                label = f"{name}\n{dimensions}" if system else name
                button = QPushButton(label, self)
                button.setProperty("canvasWidth", width)
                button.setProperty("canvasHeight", height)
                button.setAccessibleName(f"{category}: {name}, {dimensions} pixels")
                button.setToolTip(f"New {dimensions} px canvas")
                button.setStyleSheet("padding: 3px 4px;")
                button.clicked.connect(self.open_preset)
                span = 2 if system else 1
                grid.addWidget(button, row, 1 + column * span, 1, span)

    @pyqtSlot()
    def open_preset(self):
        button = self.sender()
        width, height = button.property("canvasWidth"), button.property("canvasHeight")
        application = Krita.instance()
        current = application.activeWindow()
        if current is None or current.qwindow() is not self.main:
            return

        self.setEnabled(False)
        try:
            document = application.createDocument(width, height, "Untitled", "RGBA", "U8", "", 72.0)
            if document is None:
                self.main.statusBar().showMessage(f"Couldn't create a {width} × {height} canvas.", 6000)
                return
            if current.addView(document) is None:
                document.close()
                self.main.statusBar().showMessage("Couldn't open the new canvas.", 6000)
        finally:
            self.setEnabled(True)
