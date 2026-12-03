import sys

from krita import Krita

if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import QObject
    from PyQt6.QtGui import QAction, QKeySequence, QShortcut
    from PyQt6.QtWidgets import QApplication, QLineEdit, QMenu, QPlainTextEdit, QTextEdit
else:
    from PyQt5 import sip
    from PyQt5.QtCore import QObject
    from PyQt5.QtGui import QKeySequence
    from PyQt5.QtWidgets import (
        QAction, QApplication, QLineEdit, QMenu, QPlainTextEdit, QShortcut, QTextEdit,
    )


BRUSH = "KritaShape/KisToolBrush"
GRADIENT = "KritaFill/KisToolGradient"
FILL = "KritaFill/KisToolFill"


def native_action(main, name):
    action = main.findChild(QAction, name)
    if action is not None:
        return action
    application = Krita.instance()
    window = application.activeWindow()
    if window is not None and window.qwindow() is main:
        return application.action(name)
    return None


class AnimationShortcuts(QObject):
    def __init__(self, main, active_view):
        super().__init__(main)
        self.main = main
        self.active_view = active_view
        self.paint_brush = None
        self.eraser_size = None
        self.next_fill_tool = GRADIENT
        bindings = (
            ("Ctrl+Q", self.previous_frame, True),
            ("Ctrl+E", self.next_frame, True),
            ("E", self.eraser, False),
            ("B", self.brush, False),
            ("G", self.cycle_fill, False),
        )
        reserved = {key for key, _, _ in bindings}
        self.displaced = []
        actions = [*main.actions(), *main.findChildren(QAction)]
        application = Krita.instance()
        window = application.activeWindow()
        if window is not None and window.qwindow() is main:
            # Krita's action collection also owns actions outside the window
            # QObject tree, including the native Quit shortcut.
            actions.extend(application.actions())
        for action in dict.fromkeys(actions):
            original = action.shortcuts()
            remaining = [sequence for sequence in original
                         if sequence.toString(QKeySequence.SequenceFormat.PortableText) not in reserved]
            if len(original) != len(remaining):
                action.setShortcuts(remaining)
                self.displaced.append((action, original, remaining))

        self.shortcuts = []
        for key, handler, repeat in bindings:
            shortcut = QShortcut(QKeySequence(key), main)
            shortcut.setAutoRepeat(repeat)
            shortcut.activated.connect(handler)
            self.shortcuts.append(shortcut)
        QApplication.instance().focusChanged.connect(self.update_focus)
        self.update_focus(None, QApplication.focusWidget())

    def stop(self):
        QApplication.instance().focusChanged.disconnect(self.update_focus)
        for shortcut in self.shortcuts:
            shortcut.setEnabled(False)
            shortcut.activated.disconnect()
            shortcut.deleteLater()
        for action, original, remaining in self.displaced:
            if not sip.isdeleted(action) and action.shortcuts() == remaining:
                action.setShortcuts(original)
        if self.paint_brush is not None:
            self.brush()
        self.deleteLater()

    def update_focus(self, previous, current):
        editing = isinstance(current, (QLineEdit, QPlainTextEdit, QTextEdit, QMenu))
        for shortcut in self.shortcuts:
            shortcut.setEnabled(not editing)

    def invoke(self, name):
        action = native_action(self.main, name)
        if action is None or not action.isEnabled():
            return False
        action.trigger()
        return True

    def previous_frame(self):
        self.invoke("previous_frame")

    def next_frame(self):
        self.invoke("next_frame")

    def eraser(self):
        view = self.active_view()
        if view is None or view.document() is None:
            return
        self.invoke(BRUSH)
        self.next_fill_tool = GRADIENT
        if self.paint_brush is not None:
            return
        presets = Krita.instance().resources("preset")
        name = next((name for name in presets if "eraser circle" in name.casefold()), None)
        if name is None:
            name = next((name for name in presets if "eraser" in name.casefold()), None)
        if name is None:
            self.main.statusBar().showMessage("No eraser brush preset found", 4000)
            return
        self.paint_brush = (view.currentBrushPreset(), view.brushSize(), view.paintingOpacity())
        view.setCurrentBrushPreset(presets[name])
        view.setEraserMode(True)
        if self.eraser_size is not None:
            view.setBrushSize(self.eraser_size)

    def brush(self):
        self.invoke(BRUSH)
        self.next_fill_tool = GRADIENT
        view = self.active_view()
        if view is None or view.document() is None:
            return
        if self.paint_brush is not None:
            self.eraser_size = view.brushSize()
            preset, size, opacity = self.paint_brush
            if preset is not None:
                view.setCurrentBrushPreset(preset)
            view.setBrushSize(size)
            view.setPaintingOpacity(opacity)
            self.paint_brush = None
        view.setEraserMode(False)

    def cycle_fill(self):
        if self.paint_brush is not None:
            self.brush()
        if self.invoke(self.next_fill_tool):
            self.next_fill_tool = FILL if self.next_fill_tool == GRADIENT else GRADIENT
