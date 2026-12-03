import sys

from krita import Krita

if "PyQt6.QtCore" in sys.modules:
    from PyQt6.QtCore import pyqtSlot
    from PyQt6.QtWidgets import QButtonGroup, QDockWidget, QGridLayout, QLabel, QPushButton, QSpinBox, QWidget
else:
    from PyQt5.QtCore import pyqtSlot
    from PyQt5.QtWidgets import QButtonGroup, QDockWidget, QGridLayout, QLabel, QPushButton, QSpinBox, QWidget

EFFECTS = (
    ("Pixelate", "pixelize", "Pixel size", ("pixelWidth", "pixelHeight"), 8, 2, 256),
    ("Blur", "gaussian blur", "Radius", ("horizRadius", "vertRadius"), 4, 1, 100),
)


class EffectsDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Effects", main)
        self.main = main
        self.active_view = active_view
        self.setObjectName("CompactAnimationEffects")
        self.setWidget(QWidget(self))
        grid = QGridLayout(self.widget())
        grid.setContentsMargins(3, 2, 3, 2)
        self.choices = QButtonGroup(self)
        self.values = [effect[4] for effect in EFFECTS]
        self.effect = None
        for index, (name, *_spec) in enumerate(EFFECTS):
            button = QPushButton(name, self.widget())
            button.setCheckable(True)
            self.choices.addButton(button, index)
            grid.addWidget(button, 0, index * 2, 1, 2)
        self.choices.button(0).setChecked(True)
        self.label = QLabel(self.widget())
        self.size = QSpinBox(self.widget())
        self.size.setSuffix(" px")
        self.apply_button = QPushButton("Apply", self.widget())
        grid.addWidget(self.label, 1, 0)
        grid.addWidget(self.size, 1, 1, 1, 2)
        grid.addWidget(self.apply_button, 1, 3)
        self.choose(0)
        self.choices.idClicked.connect(self.choose)
        self.apply_button.clicked.connect(self.apply_effect)

    def refresh(self):
        pass

    @pyqtSlot(int)
    def choose(self, index):
        if self.effect is not None:
            self.values[self.effect] = self.size.value()
        self.effect = index
        _, _, label, _, _, minimum, maximum = EFFECTS[index]
        self.label.setText(label)
        self.size.setRange(minimum, maximum)
        self.size.setValue(self.values[index])

    @pyqtSlot()
    def apply_effect(self):
        view = self.active_view()
        document = view.document() if view is not None else None
        layer = document.activeNode() if document is not None else None
        if layer is None or layer.type() != "paintlayer" or layer.locked():
            self.main.statusBar().showMessage("Select an unlocked paint layer to apply an effect.", 5000)
            return
        name, identifier, _, properties, *_ = EFFECTS[self.effect]
        effect = Krita.instance().filter(identifier)
        if effect is None:
            self.main.statusBar().showMessage(f"{name} filter is unavailable.", 5000)
            return
        configuration = effect.configuration()
        for prop in properties:
            configuration.setProperty(prop, self.size.value())
        bounds = document.bounds()
        self.apply_button.setEnabled(False)
        try:
            if not effect.startFilter(layer, bounds.x(), bounds.y(), bounds.width(), bounds.height()):
                self.main.statusBar().showMessage(f"{name} could not be applied.", 5000)
        finally:
            self.apply_button.setEnabled(True)
