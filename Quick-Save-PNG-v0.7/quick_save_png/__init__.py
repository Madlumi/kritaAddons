from errno import ENOSYS, ENOTSUP, EPERM, EXDEV
from itertools import count
import os
from pathlib import Path
from shutil import copyfileobj
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from krita import Extension, InfoObject, Krita

from .start_presets import add_start_presets

if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import QObject, QStandardPaths, pyqtSlot
    from PyQt6.QtGui import QAction, QKeySequence, QShortcut
else:
    from PyQt5 import sip
    from PyQt5.QtCore import QObject, QStandardPaths, pyqtSlot
    from PyQt5.QtGui import QKeySequence
    from PyQt5.QtWidgets import QAction, QShortcut


def publish_without_overwriting(source, destination):
    if os.name == "nt":
        os.rename(source, destination)
        return
    try:
        # A hard link publishes the already complete PNG in one operation.
        os.link(source, destination)
        return
    except OSError as error:
        if error.errno not in (ENOSYS, ENOTSUP, EPERM, EXDEV):
            raise

    # Filesystems without hard links still support exclusive creation.
    with source.open("rb") as png:
        output = destination.open("xb")
        try:
            with output:
                copyfileobj(png, output)
        except OSError:
            destination.unlink(missing_ok=True)
            raise


def publish_png(source, directory, stem):
    for number in count(1):
        suffix = "" if number == 1 else f"-{number}"
        name = f"{stem}{suffix}" if stem else str(uuid4())
        destination = directory / f"{name}.png"
        try:
            publish_without_overwriting(source, destination)
        except FileExistsError:
            continue
        return destination


def export_png(document):
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    downloads = Path(location) if location else Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    stem = Path(document.fileName()).stem
    configuration = InfoObject()
    for name, value in {
        "alpha": True, "compression": 3, "forceSRGB": True,
        "indexed": False, "interlaced": False, "saveSRGBProfile": True,
    }.items():
        configuration.setProperty(name, value)

    with TemporaryDirectory(prefix=".krita-quick-save-", dir=downloads) as temporary:
        png = Path(temporary) / "snapshot.png"
        original_batch_mode = document.batchmode()
        document.setBatchmode(True)
        try:
            if not document.exportImage(str(png), configuration):
                raise OSError("Krita could not export the PNG")
        finally:
            document.setBatchmode(original_batch_mode)
        return publish_png(png, downloads, stem)


class QuickSaveWindow(QObject):
    def __init__(self, window, main):
        super().__init__(main)
        self.main = main
        self.start_panel = add_start_presets(main)
        self.toggle = window.createAction(
            "quick_save_png_toggle", "Quick Save PNG to Downloads", "tools/scripts"
        )
        self.toggle.setCheckable(True)
        self.toggle.setToolTip("Export a PNG to Downloads before Ctrl+S runs Krita's Save command.")
        self.key = QKeySequence("Ctrl+S")
        self.shortcut = QShortcut(self.key, main)
        self.shortcut.setAutoRepeat(False)
        self.shortcut.setEnabled(False)
        self.save_action = None
        self.displaced_position = None
        self.saving = False

        self.toggle.toggled.connect(self.configure)
        self.shortcut.activated.connect(self.save)
        self.shortcut.activatedAmbiguously.connect(self.show_conflict)

    @pyqtSlot(bool)
    def configure(self, enabled):
        if enabled:
            self.save_action = self.main.findChild(QAction, "file_save")
            if self.save_action is None and self.active_window() is not None:
                self.save_action = Krita.instance().action("file_save")
            if self.save_action is None:
                self.toggle.setChecked(False)
                self.main.statusBar().showMessage("Quick Save PNG could not find Krita's Save command.", 6000)
                return
            keys = self.save_action.shortcuts()
            if self.key in keys:
                self.displaced_position = keys.index(self.key)
                self.save_action.setShortcuts([sequence for sequence in keys if sequence != self.key])
            self.shortcut.setEnabled(True)
            return

        self.shortcut.setEnabled(False)
        action = self.save_action
        if action is not None and not sip.isdeleted(action) and self.displaced_position is not None:
            keys = action.shortcuts()
            if self.key not in keys:
                keys.insert(self.displaced_position, self.key)
                action.setShortcuts(keys)
        self.save_action = None
        self.displaced_position = None

    def active_window(self):
        if sip.isdeleted(self.main):
            return None
        current = Krita.instance().activeWindow()
        if current is not None and current.qwindow() is self.main:
            return current
        return None

    def active_document(self):
        current = self.active_window()
        view = current.activeView() if current is not None else None
        return view.document() if view is not None else None

    def show_status(self, message, duration):
        if not sip.isdeleted(self.main):
            self.main.statusBar().showMessage(message, duration)

    @pyqtSlot()
    def save(self):
        action = self.save_action
        if self.saving or action is None or sip.isdeleted(action) or not action.isEnabled():
            return
        document = self.active_document()
        if document is None:
            return

        self.saving = True
        try:
            try:
                path = export_png(document)
            except (OSError, RuntimeError) as error:
                self.show_status(f"Quick Save PNG failed: {error}", 10000)
            else:
                self.show_status(f"Saved PNG to {path}", 7000)
            # The export can process Qt events. Save only the document that
            # received Ctrl+S, even if another tab opened during the export.
            if (not sip.isdeleted(action) and action.isEnabled()
                    and not sip.isdeleted(document) and self.active_document() == document):
                action.trigger()
        finally:
            self.saving = False

    @pyqtSlot()
    def show_conflict(self):
        self.show_status(
            "Quick Save PNG could not run because another action also uses Ctrl+S.", 6000
        )


class QuickSavePng(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        # Keep the Python wrappers alive for their registered Qt slots.
        self.windows = {}

    def setup(self):
        pass

    def createActions(self, window):
        main = window.qwindow()
        if main is None:
            return
        self.windows = {parent: controller for parent, controller in self.windows.items()
                        if not sip.isdeleted(controller)}
        if main not in self.windows:
            self.windows[main] = QuickSaveWindow(window, main)


application = Krita.instance()
application.addExtension(QuickSavePng(application))
