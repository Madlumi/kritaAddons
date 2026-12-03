import sys
from math import log2

if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import QEvent, QObject, QRect, QSignalBlocker, QSize, Qt, QTimer, pyqtSlot
    from PyQt6.QtGui import QAction, QColor, QPainter
    from PyQt6.QtWidgets import (
        QAbstractSpinBox, QComboBox, QColorDialog, QDockWidget, QDoubleSpinBox, QFrame, QGridLayout, QInputDialog, QLabel, QLayout,
        QScrollArea, QSizePolicy, QSlider, QSpinBox, QStyle, QStyleOptionToolButton, QToolBar, QToolButton, QWidget,
    )
else:
    from PyQt5 import sip
    from PyQt5.QtCore import QEvent, QObject, QRect, QSignalBlocker, QSize, Qt, QTimer, pyqtSlot
    from PyQt5.QtGui import QColor, QPainter
    from PyQt5.QtWidgets import (
        QAction, QAbstractSpinBox, QComboBox, QColorDialog, QDockWidget, QDoubleSpinBox, QFrame, QGridLayout, QInputDialog, QLabel, QLayout,
        QScrollArea, QSizePolicy, QSlider, QSpinBox, QStyle, QStyleOptionToolButton, QToolBar, QToolButton, QWidget,
    )


from .shortcuts import FILL, GRADIENT, native_action
from .icons import tool_icon
from .effects import EffectsDock
from .clipping import clip_below
from .shape_buttons import LABELS, install_shape_buttons
from krita import Krita


BRUSH_SIZES = (
    0.7, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 10,
    12, 16, 20, 24, 28, 32, 40, 50, 64, 80, 96, 120,
    144, 176, 200, 256, 320, 400,
)
GRID_COLUMNS = 5


def dock_content(docker):
    content = QWidget(docker)
    grid = QGridLayout(content)
    grid.setContentsMargins(4, 4, 4, 4)
    grid.setSpacing(1)
    docker.setWidget(content)
    return grid


class FilledBrushSlider(QSlider):
    def __init__(self, label, value_field, parent):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.label = label
        self.value_field = value_field
        self.setAccessibleName(label)
        self.setFixedHeight(19)
        self.setMinimumWidth(70)

    def paintEvent(self, event):
        painter = QPainter(self)
        track = self.rect().adjusted(0, 0, -1, -1)
        painter.fillRect(track, QColor("#333333"))
        ratio = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        fill = QColor("#54767d") if self.isEnabled() else QColor("#494949")
        painter.fillRect(QRect(1, 1, round((self.width() - 2) * ratio), self.height() - 2), fill)
        painter.setPen(QColor("#90aeb4") if self.hasFocus() else QColor("#585858"))
        painter.drawRect(track)
        painter.setPen(QColor("#eeeeee") if self.isEnabled() else QColor("#999999"))
        painter.drawText(track, Qt.AlignmentFlag.AlignCenter, f"{self.label}: {self.value_field.text()}")

    def set_from_pointer(self, event):
        point = event.position() if hasattr(event, "position") else event.localPos()
        proportion = min(1.0, max(0.0, point.x() / max(1, self.width() - 1)))
        self.setValue(round(self.minimum() + proportion * (self.maximum() - self.minimum())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self.set_from_pointer(event)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.set_from_pointer(event)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.isSliderDown():
            self.set_from_pointer(event)
            self.setSliderDown(False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseDoubleClickEvent(event)
            return
        self.setSliderDown(False)
        field = self.value_field
        decimals = field.decimals() if isinstance(field, QDoubleSpinBox) else 0
        value, ok = QInputDialog.getDouble(
            self, f"Brush {self.label.lower()}", self.label, field.value(),
            field.minimum(), field.maximum(), decimals,
        )
        if ok:
            field.setValue(value if isinstance(field, QDoubleSpinBox) else round(value))


class BrushControlsDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Brush controls", main)
        self.setObjectName("CompactAnimationBrushControls")
        self.active_view = active_view
        self.setTitleBarWidget(QWidget(self))
        grid = dock_content(self)
        self.grid = grid
        grid.setContentsMargins(4, 2, 4, 2)
        self.size = QDoubleSpinBox(self.widget())
        self.size.hide()
        self.size.setRange(0.01, 10000)
        self.size.setDecimals(2)
        self.size.setSuffix(" px")
        self.opacity = QSpinBox(self.widget())
        self.opacity.hide()
        self.opacity.setRange(0, 100)
        self.opacity.setSuffix("%")
        self.size_slider = FilledBrushSlider("Size", self.size, self.widget())
        self.size_slider.setRange(-664, 1329)
        self.opacity_slider = FilledBrushSlider("Opacity", self.opacity, self.widget())
        self.opacity_slider.setRange(0, 100)
        grid.addWidget(self.size_slider, 0, 0)
        grid.addWidget(self.opacity_slider, 1, 0)
        self.widget().setFixedHeight(64)
        self.blend = QComboBox()
        for label, mode in (
            ("Normal", "normal"), ("Multiply", "multiply"), ("Screen", "screen"),
            ("Overlay", "overlay"), ("Darken", "darken"), ("Lighten", "lighten"),
            ("Addition", "add"), ("Subtract", "subtract"), ("Erase", "erase"),
            ("Behind", "behind"), ("Difference", "diff"),
        ):
            self.blend.addItem(label, mode)
        self.blend.setAccessibleName("Brush blending mode")
        self.blend.setFixedHeight(19)
        grid.addWidget(self.blend, 2, 0)
        preserve = native_action(main, "preserve_alpha")
        if preserve is not None:
            self.preserve_alpha = QToolButton(self.widget())
            self.preserve_alpha.setDefaultAction(preserve)
            self.preserve_alpha.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.preserve_alpha.setText("Preserve alpha")
            self.preserve_alpha.setIconSize(QSize(13, 13))
            self.preserve_alpha.setFixedHeight(19)
            grid.addWidget(self.preserve_alpha, 3, 0)
            self.widget().setFixedHeight(83)
        self.blend.activated.connect(self.set_blend)
        self.size_slider.valueChanged.connect(self.set_slider_size)
        self.opacity_slider.valueChanged.connect(self.opacity.setValue)
        self.size.valueChanged.connect(self.set_size)
        self.opacity.valueChanged.connect(self.set_opacity)

    @pyqtSlot(int)
    def set_slider_size(self, value):
        self.size.setValue(2 ** (value / 100))

    def set_blend(self, index):
        view = self.active_view()
        if view is not None and view.document() is not None:
            view.setCurrentBlendingMode(self.blend.itemData(index))

    def set_size(self, value):
        view = self.active_view()
        if view is not None and view.document() is not None:
            view.setBrushSize(value)
            with QSignalBlocker(self.size_slider):
                self.size_slider.setValue(round(100 * log2(max(0.01, value))))
            self.size_slider.update()

    def set_opacity(self, percent):
        view = self.active_view()
        if view is not None and view.document() is not None:
            view.setPaintingOpacity(percent / 100)
            with QSignalBlocker(self.opacity_slider):
                self.opacity_slider.setValue(percent)
            self.opacity_slider.update()

    def refresh(self):
        view = self.active_view()
        enabled = view is not None and view.document() is not None
        self.widget().setEnabled(enabled)
        if not enabled:
            return
        size, opacity = view.brushSize(), round(view.paintingOpacity() * 100)
        for slider, value in ((self.size_slider, round(100 * log2(max(0.01, size)))),
                              (self.opacity_slider, opacity)):
            if not slider.isSliderDown() and slider.value() != value:
                with QSignalBlocker(slider):
                    slider.setValue(value)
        if hasattr(view, "currentBlendingMode"):
            mode = view.currentBlendingMode()
            row = self.blend.findData(mode)
            if row < 0 and mode:
                self.blend.addItem(mode.replace("_", " ").title(), mode)
                row = self.blend.count() - 1
            if row >= 0 and row != self.blend.currentIndex():
                self.blend.setCurrentIndex(row)
        for field, slider, value in (
            (self.size, self.size_slider, size), (self.opacity, self.opacity_slider, opacity),
        ):
            # Leave half-typed values alone while the user is editing.
            original = field.value()
            if original != value and not field.hasFocus() and not field.lineEdit().hasFocus():
                with QSignalBlocker(field):
                    field.setValue(value)
            if field.value() != original:
                slider.update()


class ColorSwatch(QToolButton):
    def __init__(self, name, parent):
        super().__init__(parent)
        self.color = QColor()
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setFixedSize(19, 19)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.color.isValid():
            painter = QPainter(self)
            painter.setPen(QColor("#929292") if self.hasFocus() else QColor("#777777"))
            painter.setBrush(self.color)
            painter.drawRect(self.rect().adjusted(2, 2, -3, -3))


class EraserModeButton(QToolButton):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        track = self.rect().adjusted(3, 3, -3, -3)
        for row in range(3):
            for column in range(4):
                painter.fillRect(
                    track.x() + column * 3, track.y() + row * 3, 3, 3,
                    QColor("#bebebe") if (row + column) % 2 else QColor("#656565"),
                )
        painter.setPen(QColor("#8dc2cf") if self.isChecked() else QColor("#6c6c6c"))
        painter.drawRect(track.adjusted(-1, -1, 0, -1))


class RailColorsDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Brush colors", main)
        self.setObjectName("CompactAnimationRailColors")
        self.active_view = active_view
        self.setTitleBarWidget(QWidget(self))
        grid = dock_content(self)
        grid.setContentsMargins(1, 2, 1, 2)
        swatches = QWidget()
        swatches.setFixedSize(27, 47)
        self.foreground = ColorSwatch("Foreground color", swatches)
        self.background = ColorSwatch("Background color", swatches)
        self.background.move(8, 11)
        self.foreground.raise_()
        grid.addWidget(swatches, 0, 0, Qt.AlignmentFlag.AlignHCenter)
        self.widget().setFixedHeight(51)
        self.swatches = swatches
        self.eraser = EraserModeButton(swatches)
        self.eraser.setAccessibleName("Eraser mode")
        self.eraser.setToolTip("Toggle eraser mode for this brush")
        self.eraser.setCheckable(True)
        self.eraser.setFixedSize(19, 16)
        self.eraser.move(1, 31)
        self.eraser.clicked.connect(self.toggle_eraser)
        self.foreground.clicked.connect(self.open_color_picker)
        self.background.clicked.connect(self.open_color_picker)

    @pyqtSlot()
    def open_color_picker(self):
        self.choose_color(self.sender() is self.foreground)

    def toggle_eraser(self, enabled):
        view = self.active_view()
        if view is not None and view.document() is not None:
            view.setEraserMode(enabled)

    def choose_color(self, foreground):
        from krita import ManagedColor

        view = self.active_view()
        if view is None or view.document() is None:
            return
        document_id = view.document().rootNode().uniqueId()
        swatch = self.foreground if foreground else self.background
        color = QColorDialog.getColor(swatch.color, self, swatch.accessibleName())
        if not color.isValid():
            return
        # The dialog runs its own event loop. Use the view only if its document
        # is still active when the dialog closes.
        view = self.active_view()
        document = view.document() if view is not None else None
        if document is None or document.rootNode().uniqueId() != document_id:
            return
        managed = ManagedColor.fromQColor(color, view.canvas())
        if foreground:
            view.setForeGroundColor(managed)
        else:
            view.setBackGroundColor(managed)
        self.refresh()

    def refresh(self):
        view = self.active_view()
        canvas = view.canvas() if view is not None and view.document() is not None else None
        self.swatches.setEnabled(canvas is not None)
        if canvas is not None:
            getter = getattr(view, "eraserMode", None)
            if getter is not None:
                self.eraser.setChecked(getter())
        colors = (QColor(), QColor())
        if canvas is not None:
            colors = (
                view.foregroundColor().colorForCanvas(canvas),
                view.backgroundColor().colorForCanvas(canvas),
            )
        for swatch, color in zip((self.foreground, self.background), colors):
            if swatch.color != color:
                swatch.color = color
                swatch.update()


class BrushSizeButton(QToolButton):
    def __init__(self, size, parent):
        super().__init__(parent)
        self.brush_size = size
        self.setText(f"{size:g}")
        self.setToolTip(f"Set brush size to {size:g} px")
        self.setAccessibleName(f"{size:g} pixels")
        self.setCheckable(True)
        self.setMinimumHeight(33)
        self.setMinimumWidth(21)
        # Keep the swatches snug while letting the docker use its available width.
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        self.setSizePolicy(policy)

    def sizeHint(self):
        return QSize(max(23, self.fontMetrics().horizontalAdvance(self.text()) + 6), 33)

    def paintEvent(self, event):
        painter = QPainter(self)
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ""
        self.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option, painter, self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = max(1, round(10 * (self.brush_size / max(BRUSH_SIZES)) ** 0.40))
        radius = min(radius, max(1, (self.width() - 4) // 2))
        center_x = self.width() // 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e4e4e4") if self.isEnabled() else QColor("#929292"))
        painter.drawEllipse(center_x - radius, 11 - radius, radius * 2, radius * 2)
        painter.setPen(QColor("#e4e4e4") if self.isEnabled() else QColor("#929292"))
        painter.drawText(
            self.rect().adjusted(0, 20, 0, -1),
            Qt.AlignmentFlag.AlignCenter,
            self.text(),
        )


class BrushSizesDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Brush Sizes", main)
        self.setObjectName("CompactAnimationBrushSizes")
        self.active_view = active_view
        self.buttons = []
        self.checked = None
        self.last_size = None
        scroll = QScrollArea(self)
        scroll.setObjectName("CompactAnimationSizesScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tiles = QWidget()
        tiles.setObjectName("CompactAnimationSizeTiles")
        scroll.setWidget(tiles)
        self.setWidget(scroll)
        grid = QGridLayout(tiles)
        grid.setContentsMargins(3, 3, 3, 3)
        grid.setSpacing(1)
        for index, size in enumerate(BRUSH_SIZES):
            button = BrushSizeButton(size, tiles)
            button.clicked.connect(self.select_size)
            row, column = divmod(index, GRID_COLUMNS)
            grid.addWidget(button, row, column)
            self.buttons.append(button)
        grid.setRowStretch(len(BRUSH_SIZES) // GRID_COLUMNS, 1)

    @pyqtSlot()
    def select_size(self):
        self.apply_size(self.sender().brush_size)

    def apply_size(self, size):
        view = self.active_view()
        if view is not None and view.document() is not None:
            view.setBrushSize(size)
        self.refresh()

    def refresh(self):
        view = self.active_view()
        has_document = view is not None and view.document() is not None
        self.widget().setEnabled(has_document)
        size = view.brushSize() if has_document else 0
        if size != self.last_size:
            if self.checked is not None:
                self.checked.setChecked(False)
            self.checked = next((button for button in self.buttons if abs(button.brush_size - size) < 0.001), None)
            self.last_size = size
        if self.checked is not None and not self.checked.isChecked():
            self.checked.setChecked(True)


class SelectedLayerDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Selected Layer", main)
        self.setObjectName("CompactAnimationSelectedLayer")
        self.active_view = active_view
        grid = dock_content(self)
        self.name = QLabel()
        self.details = QLabel()
        self.state = QLabel()
        self.last_summary = ()
        for row, label in enumerate((self.name, self.details, self.state)):
            label.setTextFormat(Qt.TextFormat.PlainText)
            policy = label.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
            label.setSizePolicy(policy)
            grid.addWidget(label, row, 0)
        action = main.findChild(QAction, "layer_properties")
        if action is not None:
            self.properties = QToolButton()
            self.properties.setDefaultAction(action)
            grid.addWidget(self.properties, 3, 0, Qt.AlignmentFlag.AlignLeft)
        grid.setRowStretch(4, 1)

    def refresh(self):
        view = self.active_view()
        document = view.document() if view is not None else None
        node = document.activeNode() if document is not None else None
        if node is None:
            if self.last_summary is None:
                return
            self.last_summary = None
            self.name.setText("No layer selected")
            self.name.setToolTip("")
            self.details.clear()
            self.state.clear()
            self.state.setToolTip("")
            return
        name = node.name()
        width = max(100, self.widget().width() - 12)
        mode = node.blendingMode().replace("_", " ").title()
        details = f"{node.opacity() / 255:.0%}  ·  {mode}"
        flags = ["Visible" if node.visible() else "Hidden", "Locked" if node.locked() else "Unlocked"]
        if node.animated():
            flags.append("Animated")
        status = "  ·  ".join(flags)
        summary = name, details, status, width
        if summary == self.last_summary:
            return
        self.last_summary = summary
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width))
        self.name.setToolTip(name)
        self.details.setText(details)
        self.state.setText(self.state.fontMetrics().elidedText(status, Qt.TextElideMode.ElideRight, width))
        self.state.setToolTip(status)


class LayerButtonsDock(QDockWidget):
    def __init__(self, main, active_view):
        super().__init__("Add layers", main)
        self.setObjectName("CompactAnimationLayerButtons")
        self.active_view = active_view
        self.main = main
        self.setTitleBarWidget(QWidget(self))
        grid = dock_content(self)
        grid.setContentsMargins(3, 2, 3, 2)
        self.widget().setFixedHeight(27)
        for column, (label, action_id) in enumerate((
            ("Paint", "add_new_paint_layer"),
            ("Group", "add_new_group_layer"),
            ("Clone", "add_new_clone_layer"),
        )):
            button = QToolButton()
            button.setText(label)
            button.setAccessibleName(f"Add {label.lower()} layer")
            button.setIcon(tool_icon(label.lower()))
            button.setIconSize(QSize(17, 17))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setToolTip(f"Add {label.lower()} layer")
            button.setProperty("layerAction", action_id)
            button.clicked.connect(self.invoke)
            grid.addWidget(button, 0, column)

        clip = QToolButton(self.widget())
        clip.setText("Clip ↓")
        clip.setIcon(tool_icon("clip"))
        clip.setAccessibleName("Clip Below")
        clip.setToolTip("Clip the active layer to the first unclipped layer below, or remove clipping")
        clip.clicked.connect(self.clip_layer)
        grid.addWidget(clip, 0, 3)

    @pyqtSlot()
    def clip_layer(self):
        message = clip_below(self.main, self.active_view())
        if message:
            self.main.statusBar().showMessage(message, 6000)

    @pyqtSlot()
    def invoke(self):
        action = native_action(self.main, self.sender().property("layerAction"))
        if action is not None and action.isEnabled():
            action.trigger()

    def refresh(self):
        view = self.active_view()
        self.widget().setEnabled(view is not None and view.document() is not None)


TOOL_GROUPS = (
    ("Paint", "B", (
        ("Freehand brush", "KritaShape/KisToolBrush"), ("Dynamic brush", "KritaShape/KisToolDyna"),
        ("Multibrush", "KritaShape/KisToolMultiBrush"), ("Color sampler", "KritaSelected/KisToolColorSampler"),
    )),
    ("Fill", "G", (
        ("Fill", "KritaFill/KisToolFill"), ("Gradient", "KritaFill/KisToolGradient"),
        ("Enclose and fill", "KisToolEncloseAndFill"),
    )),
    ("Selection", "S", (
        ("Freehand selection", "KisToolSelectOutline"), ("Rectangular selection", "KisToolSelectRectangular"),
        ("Elliptical selection", "KisToolSelectElliptical"), ("Polygonal selection", "KisToolSelectPolygonal"),
        ("Contiguous selection", "KisToolSelectContiguous"), ("Similar color", "KisToolSelectSimilar"),
        ("Bezier selection", "KisToolSelectPath"), ("Magnetic selection", "KisToolSelectMagnetic"),
    )),
    ("Shapes", "◇", (
        ("Line", "KritaShape/KisToolLine"), ("Rectangle", "KritaShape/KisToolRectangle"),
        ("Ellipse", "KritaShape/KisToolEllipse"), ("Text", "SvgTextTool"),
    )),
    ("Transform", "↔", (
        ("Transform", "KisToolTransform"), ("Move", "KritaTransform/KisToolMove"),
        ("Crop", "KisToolCrop"),
    )),
    ("View", "V", (("Pan", "PanTool"), ("Zoom", "ZoomTool"))),
)


class SubtoolsDock(QDockWidget):
    def __init__(self, main):
        super().__init__("Subtools", main)
        self.setObjectName("CompactAnimationSubtools")
        self.grid = dock_content(self)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.buttons = []

    def show_tools(self, tools):
        for button in self.buttons:
            self.grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons.clear()
        for row, (name, action) in enumerate(tools):
            button = QToolButton(self.widget())
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setText(name)
            policy = button.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
            button.setSizePolicy(policy)
            self.grid.addWidget(button, row, 0)
            self.buttons.append(button)
        self.raise_()

    def refresh(self):
        pass


class GroupedToolsDock(QDockWidget):
    def __init__(self, main, subtools, groups, colors):
        super().__init__("Grouped Tools", main)
        self.setObjectName("CompactAnimationGroupedTools")
        self.main = main
        self.subtools = subtools
        self.groups = {}
        self.setTitleBarWidget(QWidget(self))
        grid = dock_content(self)
        grid.setContentsMargins(1, 3, 1, 3)
        for row, (label, fallback, actions) in enumerate(groups):
            button = QToolButton(self.widget())
            button.setFixedSize(24, 25)
            button.setText(fallback)
            button.setIcon(actions[0][1].icon())
            button.setIconSize(QSize(16, 16))
            if button.icon().isNull():
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setAccessibleName(label)
            button.setToolTip(label)
            self.groups[button] = label, actions
            button.clicked.connect(self.select)
            grid.addWidget(button, row, 0, Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(colors.swatches, len(groups), 0, Qt.AlignmentFlag.AlignHCenter)
        grid.setRowStretch(len(groups) + 1, 1)
        self.colors = colors

    def refresh(self):
        pass

    @pyqtSlot()
    def select(self):
        label, tools = self.groups[self.sender()]
        self.subtools.show_tools(tools)
        if label == "Paint":
            presets = self.main.findChild(QDockWidget, "PresetDocker")
            if presets is not None and not presets.isHidden():
                presets.raise_()
        if tools[0][1].isEnabled():
            tools[0][1].trigger()



def grouped_tools(main, colors):
    groups = []
    for label, glyph, entries in TOOL_GROUPS:
        actions = []
        for name, action_id in entries:
            action = native_action(main, action_id)
            if action is not None:
                actions.append((name, action))
        if actions:
            groups.append((label, glyph, actions))
    if len(groups) < 3:
        return ()
    subtools = SubtoolsDock(main)
    return GroupedToolsDock(main, subtools, groups, colors), subtools


class CommandDock(QDockWidget):
    def __init__(self, main, title, name, commands):
        super().__init__(title, main)
        self.setObjectName(name)
        self.setTitleBarWidget(QWidget(self))
        grid = dock_content(self)
        grid.setContentsMargins(3, 0, 3, 0)
        grid.setHorizontalSpacing(3)
        self.widget().setFixedHeight(25)
        self.buttons = []
        for column, (label, action, icon) in enumerate(commands):
            button = QToolButton()
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if icon else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setText(label)
            button.setAccessibleName(label)
            button.setToolTip(label)
            if icon:
                button.setIcon(tool_icon(icon))
            button.setIconSize(QSize(15, 15))
            button.setFixedHeight(22)
            if name == "CompactAnimationBrushEditor":
                policy = button.sizePolicy()
                policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
                button.setSizePolicy(policy)
                button.setMinimumWidth(110)
            grid.addWidget(button, 0, column)
            self.buttons.append(button)
        grid.setColumnStretch(0 if name == "CompactAnimationBrushEditor" else len(commands), 1)

    def refresh(self):
        pass


class ColorResourcesDock(CommandDock):
    def __init__(self, main, commands):
        super().__init__(main, "Color resources", "CompactAnimationColorResources", commands)
        names = (FILL, GRADIENT)
        actions = tuple(action for name in names if (action := native_action(main, name)) is not None)
        toolbox = main.findChild(QDockWidget, "ToolBox")
        buttons = toolbox.findChildren(QToolButton) if toolbox is not None else ()
        self.tools = (*actions, *(button for button in buttons if
                       button.objectName() in names or button.defaultAction() in actions))

    def refresh(self):
        show_picker = any(not sip.isdeleted(tool) and tool.isChecked() for tool in self.tools)
        if self.isHidden() == show_picker:
            self.setVisible(show_picker)


def toolbar_docks(main):
    panels = []
    for label, name, entries in (
        ("Color resources", "CompactAnimationColorResources", (
            ("Pattern", "patterns", None), ("Gradient", "gradients", None),
        )),
        ("Mirror and wrap", "CompactAnimationMirror", (
            ("Mirror H", "hmirror_action", "mirror-h"), ("Mirror V", "vmirror_action", "mirror-v"),
            ("Wrap", "wrap_around_mode", "wrap"),
        )),
        ("Brush editor", "CompactAnimationBrushEditor", (
            ("Edit Brush Settings", "show_brush_editor", None),
        )),
    ):
        commands = [(text, action, icon) for text, action_id, icon in entries
                    if (action := native_action(main, action_id)) is not None]
        if commands:
            panels.append(
                ColorResourcesDock(main, commands) if name == "CompactAnimationColorResources"
                else CommandDock(main, label, name, commands)
            )
    return panels


class ToolOptionsSizing(QObject):
    def __init__(self, docker):
        super().__init__(docker)
        self.docker = docker
        self.watched = set()
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.setInterval(40)
        self.pending.timeout.connect(self.refresh)
        self.controls = {}
        self.layouts = {}
        self.labels = {}
        self.shape_buttons = {}

    def eventFilter(self, receiver, event):
        if event.type() in (QEvent.Type.ChildAdded, QEvent.Type.ChildRemoved, QEvent.Type.Show):
            if not self.pending.isActive():
                self.pending.start()
        return False

    def refresh(self):
        if self.docker is None or sip.isdeleted(self.docker):
            return
        self.controls = {widget: state for widget, state in self.controls.items() if not sip.isdeleted(widget)}
        self.layouts = {layout: state for layout, state in self.layouts.items() if not sip.isdeleted(layout)}
        self.labels = {label: state for label, state in self.labels.items() if not sip.isdeleted(label)}
        root = self.docker.widget()
        if root is None:
            return
        self.shape_buttons = {combo: buttons for combo, buttons in self.shape_buttons.items()
                              if not sip.isdeleted(combo) and not sip.isdeleted(buttons)}
        for combo in root.findChildren(QComboBox):
            if combo.objectName() in LABELS and combo not in self.shape_buttons:
                buttons = install_shape_buttons(combo)
                if buttons is not None:
                    self.shape_buttons[combo] = buttons
        self.watched = {widget for widget in self.watched if not sip.isdeleted(widget)}
        for widget in (root, *root.findChildren(QWidget)):
            if widget not in self.watched and (widget is root or widget.layout() is not None):
                widget.installEventFilter(self)
                self.watched.add(widget)
        for layout in root.findChildren(QLayout):
            if layout not in self.layouts:
                self.layouts[layout] = layout.contentsMargins(), layout.spacing()
                layout.setContentsMargins(2, 2, 2, 2)
                layout.setSpacing(2)
        for label in root.findChildren(QLabel):
            if label not in self.labels and " " in label.text():
                self.labels[label] = label.wordWrap()
                label.setWordWrap(True)
        for kind in (QComboBox, QAbstractSpinBox):
            for widget in root.findChildren(kind):
                if widget in self.controls:
                    continue
                combo = isinstance(widget, QComboBox)
                options = (widget.sizeAdjustPolicy(), widget.minimumContentsLength()) if combo else None
                self.controls[widget] = widget.minimumSize(), widget.maximumSize(), widget.sizePolicy(), options
                policy = widget.sizePolicy()
                policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
                widget.setSizePolicy(policy)
                if combo:
                    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    widget.setMinimumContentsLength(6)
                widget.setMinimumWidth(48 if combo else 37)
                widget.setMinimumHeight(16)
                widget.setMaximumHeight(21)

    def restore(self):
        self.pending.stop()
        for widget in self.watched:
            if not sip.isdeleted(widget):
                widget.removeEventFilter(self)
        self.watched.clear()
        for buttons in self.shape_buttons.values():
            if not sip.isdeleted(buttons):
                buttons.restore()
        for widget, (minimum, maximum, policy, options) in self.controls.items():
            if not sip.isdeleted(widget):
                widget.setMaximumSize(maximum)
                widget.setMinimumSize(minimum)
                widget.setSizePolicy(policy)
                if options is not None:
                    widget.setSizeAdjustPolicy(options[0])
                    widget.setMinimumContentsLength(options[1])
        for label, wrapped in self.labels.items():
            if not sip.isdeleted(label):
                label.setWordWrap(wrapped)
        for layout, (margins, spacing) in self.layouts.items():
            if not sip.isdeleted(layout):
                layout.setContentsMargins(margins)
                layout.setSpacing(spacing)
        self.deleteLater()


class PanelRefreshTimer(QTimer):
    def __init__(self, main, active_view):
        super().__init__(main)
        self.main = main
        self.active_view = active_view
        self.uncached = object()
        self.cached = self.uncached
        self.timeline_timing = None
        self.setInterval(500)
        self.timeout.connect(self.refresh)

    def view(self):
        return self.active_view() if self.cached is self.uncached else self.cached

    @pyqtSlot()
    def refresh(self):
        if not self.main.isVisible():
            return
        self.cached = self.active_view()
        try:
            if self.main.isActiveWindow():
                for panel in self.panels:
                    if panel.isVisible() or isinstance(panel, (ColorResourcesDock, RailColorsDock)):
                        panel.refresh()
            if self.timeline_timing is not None:
                self.timeline_timing.sync(self.cached)
        finally:
            self.cached = self.uncached


def build_panels(main, active_view):
    timer = PanelRefreshTimer(main, active_view)
    colors = RailColorsDock(main, timer.view)
    effects = (EffectsDock(main, timer.view),) if hasattr(Krita.instance(), "filter") else ()
    timer.panels = (
        BrushControlsDock(main, timer.view),
        BrushSizesDock(main, timer.view),
        colors,
        SelectedLayerDock(main, timer.view),
        LayerButtonsDock(main, timer.view),
        *effects,
        *grouped_tools(main, colors),
        *toolbar_docks(main),
    )
    return timer.panels, timer
