import sys

if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import Qt, pyqtSlot
    from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget
else:
    from PyQt5 import sip
    from PyQt5.QtCore import Qt, pyqtSlot
    from PyQt5.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget


LABELS = {"cmbFill": ("None", "FG", "BG", "Pattern"), "cmbOutline": ("None", "Brush", "BG brush")}


class ShapeButtons(QWidget):
    def __init__(self, combo):
        super().__init__(combo.parentWidget())
        self.combo = combo
        self.was_hidden = combo.isHidden()
        self.setObjectName("CompactShape" + combo.objectName())
        self.group = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        labels = LABELS[combo.objectName()]
        for index in range(combo.count()):
            text = combo.itemText(index)
            button = QPushButton(labels[index] if index < len(labels) else text, self)
            button.setCheckable(True)
            button.setFixedHeight(19)
            button.setToolTip(text)
            button.setAccessibleName(text)
            button.setStyleSheet(
                "QPushButton { padding: 0 3px; } "
                "QPushButton:checked { background: palette(highlight); color: palette(highlighted-text); }"
            )
            self.group.addButton(button, index)
            layout.addWidget(button)
        self.group.idClicked.connect(combo.setCurrentIndex)
        combo.currentIndexChanged.connect(self.sync)
        self.sync(combo.currentIndex())

    @pyqtSlot(int)
    def sync(self, index):
        button = self.group.button(index)
        if button is not None:
            button.setChecked(True)

    def restore(self):
        if not sip.isdeleted(self.combo):
            layout = self.combo.parentWidget().layout()
            if layout is not None:
                layout.replaceWidget(self, self.combo, Qt.FindChildOption.FindDirectChildrenOnly)
            self.combo.setVisible(not self.was_hidden)
        self.hide()
        self.deleteLater()


def install_shape_buttons(combo):
    parent = combo.parentWidget()
    layout = parent.layout()
    if layout is None:
        return None
    proxy = ShapeButtons(combo)
    if layout.replaceWidget(combo, proxy, Qt.FindChildOption.FindDirectChildrenOnly) is None:
        proxy.deleteLater()
        return None
    combo.hide()
    proxy.show()
    return proxy
