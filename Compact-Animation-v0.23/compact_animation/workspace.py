import sys

from krita import Extension, Krita

# Krita loads its own Qt binding before importing Python plugins.
if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import QObject, QSize, Qt, QTimer, pyqtSlot
    from PyQt6.QtGui import QColor, QPalette
    from PyQt6.QtWidgets import QDockWidget, QMdiArea, QToolBar, QToolButton, QWidget
else:
    from PyQt5 import sip
    from PyQt5.QtCore import QObject, QSize, Qt, QTimer, pyqtSlot
    from PyQt5.QtGui import QColor, QPalette
    from PyQt5.QtWidgets import QDockWidget, QMdiArea, QToolBar, QToolButton, QWidget


from .panels import ToolOptionsSizing, build_panels
from .timeline import add_timeline_bands, replace_layer_menu
from .shortcuts import AnimationShortcuts


LEFT = Qt.DockWidgetArea.LeftDockWidgetArea
RIGHT = Qt.DockWidgetArea.RightDockWidgetArea
BOTTOM = Qt.DockWidgetArea.BottomDockWidgetArea
SETTINGS_GROUP = "CompactAnimation"
AUTO_START = "AutoStart"
HORIZONTAL = Qt.Orientation.Horizontal
VERTICAL = Qt.Orientation.Vertical

COMPACT_STYLE = """
QMainWindow::separator { width: 3px; height: 3px; background: #292929; }
QMenuBar, QToolBar, QStatusBar { background: #414141; color: #e4e4e4; }
QToolBar { spacing: 1px; padding: 1px 3px; border: 0; }
QMenuBar::item { padding: 2px 6px; }
QMenuBar::item:selected { background: #505050; }
QDockWidget { background: #393939; color: #e4e4e4; }
QDockWidget::title {
    background: #454545; color: #e4e4e4; padding: 2px 5px;
    border-bottom: 1px solid #292929;
}
QToolBar QToolButton, QDockWidget QToolButton {
    background: transparent; color: #e4e4e4; border: 1px solid transparent;
    padding: 1px; margin: 0;
}
QToolBar QToolButton:hover, QDockWidget QToolButton:hover {
    background: #4e4e4e; border-color: #626262;
}
QToolBar QToolButton:pressed, QToolBar QToolButton:checked,
QDockWidget QToolButton:pressed, QDockWidget QToolButton:checked {
    background: #425256; border-color: #708c92;
}
QToolBar QToolButton:disabled, QDockWidget QToolButton:disabled {
    color: #9a9a9a;
}
QTabBar::tab {
    background: #3b3b3b; color: #e4e4e4; padding: 2px 7px;
    border: 1px solid #303030; border-bottom: 2px solid #3b3b3b;
}
QTabBar::tab:selected { background: #454e50; border-bottom-color: #7eb5bf; }
QDockWidget QHeaderView::section, QDockWidget QTableCornerButton::section {
    background: #474747; color: #e4e4e4; padding: 1px 3px;
    border: 0; border-right: 1px solid #333333; border-bottom: 1px solid #333333;
}
QDockWidget QLabel { color: #e4e4e4; }
QDockWidget QAbstractItemView {
    background: #353535; alternate-background-color: #3c3c3c;
    color: #e4e4e4; selection-background-color: #455e64; selection-color: #ffffff;
    border: 1px solid #2a2a2a;
}
QDockWidget QTableView { gridline-color: #484848; }
QDockWidget QListView::item { padding-top: 1px; padding-bottom: 1px; }
QDockWidget QComboBox {
    background: #454545; color: #e4e4e4; border: 1px solid #5e5e5e; padding: 1px 4px;
}
#CompactAnimationSizesScroll, #CompactAnimationSizeTiles { background: #353535; }
QDockWidget#CompactAnimationBrushSizes QToolButton {
    background: #404040; border: 1px solid #303030; padding: 0;
}
QDockWidget#CompactAnimationBrushSizes QToolButton:hover { background: #4e4e4e; }
QDockWidget#CompactAnimationBrushSizes QToolButton:checked {
    background: #425256; border-color: #708c92;
}
#CompactAnimationBrushEditor QToolButton { font-size: 11px; padding: 0 3px; }
QDockWidget#CompactAnimationBrushControls QComboBox { padding: 0 3px; }
#sharedtooldocker QLabel, #sharedtooldocker QCheckBox, #sharedtooldocker QRadioButton,
#sharedtooldocker QComboBox, #sharedtooldocker QAbstractSpinBox, #sharedtooldocker QToolButton {
    font-size: 10px;
}
#sharedtooldocker QComboBox, #sharedtooldocker QAbstractSpinBox {
    padding: 0 2px;
    margin: 0;
}
#sharedtooldocker QAbstractSpinBox {
    background: #414141; color: #e4e4e4; border: 1px solid #565656;
}
#sharedtooldocker QCheckBox, #sharedtooldocker QRadioButton { spacing: 3px; }
#sharedtooldocker QGroupBox { font-size: 10px; margin-top: 4px; padding: 2px; }
QDockWidget QSlider::groove:horizontal { background: #2c2c2c; height: 3px; }
QDockWidget QSlider::handle:horizontal {
    background: #969fa1; width: 6px; margin: -3px 0;
}
QDockWidget QScrollBar { background: #303030; }
QDockWidget QScrollBar:horizontal { height: 10px; }
QDockWidget QScrollBar:vertical { width: 10px; }
QDockWidget QScrollBar::handle { background: #626262; min-width: 12px; min-height: 12px; }
"""


def graphite_palette(base):
    palette = QPalette(base)
    colors = {
        "Window": "#393939",
        "WindowText": "#e4e4e4",
        "Base": "#353535",
        "AlternateBase": "#3c3c3c",
        "Text": "#e4e4e4",
        "Button": "#454545",
        "ButtonText": "#e4e4e4",
        "Highlight": "#455e64",
        "HighlightedText": "#ffffff",
        "Light": "#5e5e5e",
        "Midlight": "#515151",
        "Mid": "#3b3b3b",
        "Dark": "#2a2a2a",
        "Shadow": "#202020",
    }
    for role, color in colors.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in ("WindowText", "Text", "ButtonText", "HighlightedText"):
        palette.setColor(
            QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor("#9a9a9a")
        )
    return palette


def place_dockers(main, dockers, panels):
    by_name = {docker.objectName(): docker for docker in (*dockers, *panels)}
    rail_colors = by_name["CompactAnimationRailColors"]
    # Use the stable object names so Krita's display language does not matter.
    grouped = by_name.get("CompactAnimationGroupedTools")
    toolbox = grouped or by_name.get("ToolBox")
    palette_docker = by_name.get("PaletteDocker")
    color_selector = by_name.get("ColorSelectorNg")
    subtools = by_name.get("CompactAnimationSubtools")
    presets = by_name.get("PresetDocker")
    timeline = by_name.get("TimelineDocker")
    left = [
        by_name[name] for name in (
            "PresetDocker", "CompactAnimationBrushControls", "sharedtooldocker", "CompactAnimationBrushEditor",
            "CompactAnimationEffects",
            "CompactAnimationBrushSizes", "CompactAnimationColorResources", "PaletteDocker",
        )
        if name in by_name
    ]
    overview = by_name.get("OverviewDocker")
    layers = by_name.get("KisLayerBox")
    onion_skins = by_name.get("OnionSkinsDocker")
    right = [docker for docker in (
        overview, by_name.get("CompactAnimationMirror"), by_name["CompactAnimationSelectedLayer"],
        by_name["CompactAnimationLayerButtons"], layers,
    ) if docker is not None]
    # A missing timeline should never hide the user's current workspace.
    if timeline is None or not timeline.isAreaAllowed(BOTTOM):
        return False

    left = [docker for docker in left if docker.isAreaAllowed(LEFT)]
    right = [docker for docker in right if docker.isAreaAllowed(RIGHT)]
    if toolbox is not None and not toolbox.isAreaAllowed(LEFT):
        toolbox = None
    if onion_skins is not None and not onion_skins.isAreaAllowed(RIGHT):
        onion_skins = None

    if toolbox is None:
        left.append(rail_colors)
    selected = left + right + [timeline]
    if toolbox is not None and toolbox is not grouped:
        selected.append(rail_colors)
    if palette_docker not in left or color_selector is None or not color_selector.isAreaAllowed(LEFT):
        color_selector = None
    if presets not in left or subtools is None or not subtools.isAreaAllowed(LEFT):
        subtools = None
    selected.extend(docker for docker in (toolbox, onion_skins, color_selector, subtools) if docker is not None)
    for docker in dockers:
        docker.hide()
    for docker in selected:
        if docker.isFloating():
            docker.setFloating(False)
        main.removeDockWidget(docker)

    # Keep side panels level with the timeline, framing the animation canvas.
    main.setCorner(Qt.Corner.BottomLeftCorner, LEFT)
    main.setCorner(Qt.Corner.BottomRightCorner, RIGHT)
    if toolbox is not None:
        main.addDockWidget(LEFT, toolbox)
    if left:
        if toolbox is None:
            main.addDockWidget(LEFT, left[0])
        else:
            main.splitDockWidget(toolbox, left[0], HORIZONTAL)
        for upper, lower in zip(left, left[1:]):
            main.splitDockWidget(upper, lower, VERTICAL)
    if color_selector is not None:
        main.tabifyDockWidget(palette_docker, color_selector)
    if subtools is not None:
        main.tabifyDockWidget(presets, subtools)
    if toolbox is not None and toolbox is not grouped:
        main.splitDockWidget(toolbox, rail_colors, VERTICAL)
    if right:
        main.addDockWidget(RIGHT, right[0])
        for upper, lower in zip(right, right[1:]):
            main.splitDockWidget(upper, lower, VERTICAL)
        if onion_skins is not None:
            main.tabifyDockWidget(overview if overview in right else right[0], onion_skins)
    main.addDockWidget(BOTTOM, timeline)
    for docker in selected:
        docker.show()
    if right:
        right[0].raise_()
    if color_selector is not None:
        palette_docker.raise_()
    if subtools is not None:
        presets.raise_()
    main.layout().activate()

    # Keep more horizontal room for the frame grid and canvas.
    left_width = max(149, min(220, round(main.width() * 0.105)))
    right_width = max(155, min(270, round(main.width() * 0.13)))
    tool_rail_width = 27
    horizontal_docks = [docker for docker in (toolbox, *left[:1], *right[:1]) if docker is not None]
    widths = []
    if toolbox is not None:
        widths.append(tool_rail_width)
    if left:
        widths.append(left_width - tool_rail_width if toolbox is not None else left_width)
    if right:
        widths.append(right_width)
    if horizontal_docks:
        main.resizeDocks(horizontal_docks, widths, HORIZONTAL)
    if len(left) > 1:
        desired = {
            "PresetDocker": 250, "CompactAnimationBrushControls": 83, "sharedtooldocker": 195,
            "CompactAnimationBrushSizes": 232, "PaletteDocker": 118, "CompactAnimationRailColors": 51,
            "CompactAnimationColorResources": 27, "CompactAnimationBrushEditor": 25, "CompactAnimationEffects": 53,
        }
        main.resizeDocks(left, [desired[docker.objectName()] for docker in left], VERTICAL)
    if len(right) > 1:
        desired = {
            "OverviewDocker": 220, "CompactAnimationMirror": 28, "CompactAnimationSelectedLayer": 145,
            "CompactAnimationLayerButtons": 27, "KisLayerBox": 470,
        }
        main.resizeDocks(right, [desired[docker.objectName()] for docker in right], VERTICAL)
    height = max(110, min(250, round(main.height() * 0.19)))
    main.resizeDocks([timeline], [height], VERTICAL)
    return True


def compact_icons(main, timeline, sizes):
    toolbars = main.findChildren(QToolBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
    toolbars.extend(timeline.findChildren(QToolBar))
    buttons = timeline.findChildren(QToolButton)
    for control in (*toolbars, *buttons):
        size = control.iconSize()
        if size.isValid():
            sizes.append((control, size))
            control.setIconSize(size.boundedTo(QSize(16, 16)))


def hide_main_toolbars(main, toolbars):
    for toolbar in main.findChildren(QToolBar, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if not toolbar.isHidden():
            toolbars.append(toolbar)
            toolbar.hide()


def hide_dock_headers(dockers, timeline, headers):
    for docker in dockers:
        if docker is timeline or docker.isHidden() or docker.isFloating():
            continue
        old_title = docker.titleBarWidget()
        if type(old_title) is QWidget and old_title.layout() is None and not old_title.children():
            continue
        spacer = QWidget(docker)
        spacer.setFixedHeight(0)
        headers.append((docker, old_title, spacer))
        docker.setTitleBarWidget(spacer)


def restore_dock_headers(headers):
    for docker, original, spacer in headers:
        if not sip.isdeleted(docker):
            docker.setTitleBarWidget(original if original is None or not sip.isdeleted(original) else None)
        if not sip.isdeleted(spacer):
            spacer.hide()
            spacer.deleteLater()


class WorkspaceState:
    def __init__(self, main):
        self.layout = main.saveState()
        self.style = main.styleSheet()
        self.palette = QPalette(main.palette())
        self.panels = ()
        self.timer = None
        self.overlays = ()
        self.shortcuts = None
        self.timeline_buttons = None
        self.tool_sizing = None
        self.selector = None
        self.selector_title = None
        self.headers = []
        self.sizes = []
        self.toolbars = []


class CompactWorkspace(QObject):
    def __init__(self, window, main):
        super().__init__(main)
        self.main = main
        self.action = window.createAction(
            "compact_animation_toggle", "Compact Animation Workspace (v0.23)", "tools/scripts"
        )
        self.action.setCheckable(True)
        self.previous = None
        self.live_window = None
        self.native_dockers = set()
        self.action.triggered.connect(self.toggle)
        self.auto_action = window.createAction(
            "compact_animation_auto_start", "Compact Animation on Startup", "tools/scripts"
        )
        self.auto_action.setCheckable(True)
        self.auto_action.setChecked(Krita.instance().readSetting(SETTINGS_GROUP, AUTO_START, "true") == "true")
        self.auto_action.triggered.connect(self.change_auto_start)
        self.auto_armed = True
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.timeout.connect(self.apply_auto_start)
        document_area = main.findChild(QMdiArea)
        if document_area is not None:
            document_area.subWindowActivated.connect(self.schedule_auto_start)
        self.schedule_auto_start()

    @pyqtSlot(bool)
    def change_auto_start(self, enabled):
        Krita.instance().writeSetting(SETTINGS_GROUP, AUTO_START, "true" if enabled else "false")
        self.auto_armed = enabled
        self.schedule_auto_start()

    @pyqtSlot()
    def schedule_auto_start(self):
        if self.auto_armed and self.auto_action.isChecked():
            self.auto_timer.start(0)

    @pyqtSlot()
    def apply_auto_start(self):
        if not self.auto_armed or not self.auto_action.isChecked():
            return
        if self.previous is not None:
            self.auto_armed = False
            return
        view = self.active_view()
        if view is not None and view.document() is not None:
            self.action.trigger()

    def resolve_window(self):
        # The Window passed to createActions is temporary. Resolve a separate
        # wrapper for this QMainWindow when the user enables the workspace.
        if self.live_window is None or sip.isdeleted(self.live_window):
            application = Krita.instance()
            candidate = application.activeWindow()
            if candidate is not None and candidate.qwindow() is self.main:
                self.live_window = candidate
            else:
                self.live_window = next(
                    (item for item in application.windows() if item.qwindow() is self.main),
                    None,
                )
        return self.live_window

    def active_view(self):
        current = self.resolve_window()
        return current.activeView() if current is not None else None

    @pyqtSlot(bool)
    def toggle(self, enabled):
        self.auto_armed = False
        main = self.main
        if enabled == (self.previous is not None):
            return
        if enabled:
            view = self.active_view()
            if view is None or view.document() is None:
                self.reject("Open a document before enabling Compact Animation.")
                return

        animated, updates = main.isAnimated(), main.updatesEnabled()
        main.setUpdatesEnabled(False)
        main.setAnimated(False)
        try:
            if enabled:
                self.enable()
            else:
                self.restore()
                main.statusBar().showMessage("Previous workspace restored", 3500)
        except Exception:
            if self.previous is not None:
                self.restore()
            self.action.setChecked(False)
            raise
        finally:
            main.setAnimated(animated)
            main.setUpdatesEnabled(updates)

    def reject(self, message):
        self.action.setChecked(False)
        self.main.statusBar().showMessage(message, 5000)

    def enable(self):
        main = self.main
        dockers = main.findChildren(QDockWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
        current = self.resolve_window()
        if current is not None:
            registered = current.dockers()
            # Krita retains native docker pointers after a layout change.
            self.native_dockers.update(registered)
            dockers = list(dict.fromkeys([*dockers, *registered]))
        by_name = {docker.objectName(): docker for docker in dockers}
        timeline = by_name.get("TimelineDocker")
        if timeline is None or not timeline.isAreaAllowed(BOTTOM):
            self.reject("Animation Timeline docker unavailable")
            return

        self.previous = saved = WorkspaceState(main)
        main.setStyleSheet(saved.style + COMPACT_STYLE)
        main.setPalette(graphite_palette(saved.palette))
        saved.panels, saved.timer = build_panels(main, self.active_view)
        saved.timeline_buttons = replace_layer_menu(main, timeline)
        place_dockers(main, dockers, saved.panels)
        saved.tool_sizing = ToolOptionsSizing(by_name.get("sharedtooldocker"))
        saved.tool_sizing.refresh()
        hide_dock_headers((*dockers, *saved.panels), timeline, saved.headers)
        for panel in saved.panels:
            panel.refresh()
        saved.overlays = add_timeline_bands(timeline, saved.timer)
        if saved.timeline_buttons is not None:
            saved.timeline_buttons.activate()
        saved.selector = by_name.get("ColorSelectorNg")
        if saved.selector is not None:
            saved.selector_title = saved.selector.windowTitle()
            saved.selector.setWindowTitle("Color")
        saved.shortcuts = AnimationShortcuts(main, self.active_view)
        hide_main_toolbars(main, saved.toolbars)
        compact_icons(main, timeline, saved.sizes)
        saved.timer.start()
        message = "Compact Animation v0.23 active"
        if not saved.overlays:
            message += " · timeline view unavailable"
        main.statusBar().showMessage(message, 10000)

    def restore(self):
        main = self.main
        saved, self.previous = self.previous, None
        if saved.timer is not None:
            saved.timer.stop()
            saved.timer.deleteLater()
        if saved.timeline_buttons is not None and not sip.isdeleted(saved.timeline_buttons):
            saved.timeline_buttons.stop()
        if saved.selector is not None and not sip.isdeleted(saved.selector):
            saved.selector.setWindowTitle(saved.selector_title)
        if saved.shortcuts is not None and not sip.isdeleted(saved.shortcuts):
            saved.shortcuts.stop()
        for overlay in saved.overlays:
            if not sip.isdeleted(overlay):
                overlay.stop()
        if saved.tool_sizing is not None and not sip.isdeleted(saved.tool_sizing):
            saved.tool_sizing.restore()
        restore_dock_headers(saved.headers)
        for panel in saved.panels:
            if not sip.isdeleted(panel):
                panel.hide()
                main.removeDockWidget(panel)
                panel.setParent(None)
                panel.deleteLater()
        for control, size in saved.sizes:
            if not sip.isdeleted(control):
                control.setIconSize(size)
        main.setStyleSheet(saved.style)
        main.setPalette(saved.palette)
        main.restoreState(saved.layout)
        for toolbar in saved.toolbars:
            if not sip.isdeleted(toolbar):
                toolbar.show()
        self.live_window = None


class CompactAnimation(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.workspaces = {}

    def setup(self):
        pass

    def createActions(self, window):
        main = window.qwindow()
        if main is None:
            return
        self.workspaces = {parent: workspace for parent, workspace in self.workspaces.items()
                           if not sip.isdeleted(workspace)}
        if main not in self.workspaces:
            self.workspaces[main] = CompactWorkspace(window, main)
