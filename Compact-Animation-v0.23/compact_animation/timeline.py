from bisect import bisect_left
import struct
import sys

if "PyQt6.QtCore" in sys.modules:
    from PyQt6 import sip
    from PyQt6.QtCore import QByteArray, QEvent, QMetaObject, QObject, QPoint, Q_ARG, QTimer, QPersistentModelIndex, QRect, QSize, Qt, pyqtSlot
    from PyQt6.QtGui import QColor, QPainter, QPixmap, QRegion
    from PyQt6.QtWidgets import (
        QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QTableView, QToolButton, QVBoxLayout, QWidget, QWidgetAction,
    )
else:
    from PyQt5 import sip
    from PyQt5.QtCore import QByteArray, QEvent, QMetaObject, QObject, QPoint, Q_ARG, QTimer, QPersistentModelIndex, QRect, QSize, Qt, pyqtSlot
    from PyQt5.QtGui import QColor, QPainter, QPixmap, QRegion
    from PyQt5.QtWidgets import (
        QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QTableView, QToolButton, QVBoxLayout, QWidget, QWidgetAction,
    )


from .shortcuts import native_action
from .icons import tool_icon


# Roles shared by Krita's KisTimeBasedItemModel and KisAnimTimelineFramesModel.
USER_ROLE = int(Qt.ItemDataRole.UserRole)
ACTIVE_FRAME = USER_ROLE + 101
FRAME_EXISTS = USER_ROLE + 105
SPECIAL_KEYFRAME = USER_ROLE + 106
FRAME_EDITABLE = USER_ROLE + 108
FRAME_HAS_CONTENT = USER_ROLE + 110
FRAME_MIME = "application/x-krita-frame"
HANDLE_HEIGHT = 5


def visible_columns(header, width):
    if width <= 0 or not header.count():
        return None
    first, last = header.logicalIndexAt(0), header.logicalIndexAt(width - 1)
    if header.layoutDirection() == Qt.LayoutDirection.RightToLeft:
        first, last = last, first
    return max(0, first), last if last >= 0 else header.count() - 1


def section_span(header, first, last):
    start, end = header.sectionViewportPosition(first), header.sectionViewportPosition(last)
    return min(start, end), max(start + header.sectionSize(first), end + header.sectionSize(last))


def second_bands(header, width, fps):
    """Yield the horizontal bounds of odd-numbered seconds in the viewport."""
    columns = visible_columns(header, width)
    if not columns or fps <= 0:
        return
    first, last = columns
    for second in range(first // fps | 1, last // fps + 1, 2):
        low, high = section_span(header, second * fps, min((second + 1) * fps, header.count()) - 1)
        if high > 0 and low < width:
            yield max(0, low), min(width, high)


def scan_keyframes(model, row, start, end, number, keyframes, aliases=None):
    for column in range(start, end + 1):
        cell = model.index(row, column)
        if not cell.data(FRAME_EXISTS):
            continue
        if cell.data(FRAME_HAS_CONTENT):
            alias = aliases.get((row, column)) if aliases else None
            if alias is None:
                number += 1
            keyframes.append((column, number if alias is None else alias))
        else:
            keyframes.append((column, None))
    return number


def exposure_spans(keyframes, first, last):
    start_index = max(0, bisect_left(keyframes, (first,)) - 1)
    for index in range(start_index, len(keyframes)):
        start, number = keyframes[index]
        if start > last:
            break
        end = keyframes[index + 1][0] - 1 if index + 1 < len(keyframes) else last
        if number is not None and end >= first:
            yield max(start, first), min(end, last), number if start >= first else None


def link_cel(model, source, destination):
    if source.row() != destination.row() or not source.data(FRAME_EXISTS):
        return False
    if (destination.data(FRAME_EXISTS) or destination.data(SPECIAL_KEYFRAME)
            or not destination.data(FRAME_EDITABLE)):
        return False
    return drop_keyframes(model, [source], destination, Qt.DropAction.LinkAction)


def drop_keyframes(model, sources, destination, action):
    mime = model.mimeData(sources)
    if mime is None or not mime.hasFormat(FRAME_MIME):
        return False
    payload = bytearray(mime.data(FRAME_MIME))
    size = 32 + 28 * len(sources)
    if len(payload) not in (size, size + 4) or struct.unpack_from(">i", payload)[0] != 16:
        return False
    count, row, column = struct.unpack_from(">3i", payload, 20)
    if count != len(sources):
        return False
    origin = sources[0]
    for index, source in enumerate(sources):
        offset = 32 + 28 * index
        row_delta, column_delta, uuid_size = struct.unpack_from(">3i", payload, offset)
        if (row + row_delta, column + column_delta, uuid_size) != (source.row(), source.column(), 16):
            return False
        struct.pack_into(">2i", payload, offset, source.row() - origin.row(), source.column() - origin.column())
    struct.pack_into(">2i", payload, 24, origin.row(), origin.column())
    mime.setData(FRAME_MIME, QByteArray(bytes(payload)))
    return model.dropMimeData(mime, action, -1, -1, destination)


def move_connected_cels(model, row, keyframes, frame, delta):
    index = bisect_left(keyframes, (frame,))
    if index == len(keyframes) or keyframes[index][0] != frame or not delta:
        return False
    start = index
    while start and keyframes[start - 1][1] is not None:
        start -= 1
    if keyframes[start][1] is None:
        return False
    end = start
    while end + 1 < len(keyframes) and keyframes[end][1] is not None:
        end += 1
    group = keyframes[start:end + 1]
    frames = {column for column, number in group}
    first, last = group[0][0] + delta, group[-1][0] + delta
    if first <= 0 or last >= model.columnCount():
        return False
    preceding = [item for item in keyframes[:start] if item[0] < first]
    if preceding and preceding[-1][1] is not None:
        return False
    if any(first <= column <= last and column not in frames for column, number in keyframes):
        return False
    destination = model.index(row, first)
    if not destination.data(FRAME_EDITABLE):
        return False
    for column in range(first, last + 1):
        if model.index(row, column).data(SPECIAL_KEYFRAME):
            return False
    sources = [model.index(row, column) for column, number in group]
    if any(source.data(SPECIAL_KEYFRAME) for source in sources):
        return False
    return drop_keyframes(model, sources, destination, Qt.DropAction.MoveAction)


class LinkedCelMenu(QMenu):
    def __init__(self, parent):
        super().__init__(parent)
        self.chosen = None

    @pyqtSlot(QListWidgetItem)
    def choose_cel(self, item):
        self.chosen = item.data(Qt.ItemDataRole.UserRole)
        self.close()

    @pyqtSlot()
    def choose_command(self):
        self.chosen = self.sender().property("frameCommand")
        self.close()


class TimelineOverlay(QWidget):
    def __init__(self, viewport, table, header_only=False):
        # The overlay is a sibling of the viewport so Qt's optimized scrolling
        # cannot move it with the painted cells.
        super().__init__(viewport.parentWidget())
        self.viewport = viewport
        self.table = table
        self.header = table.horizontalHeader()
        self.header_only = header_only
        self.fps = 0
        self.current_frame = None
        self.native_frame = None
        self.row_frames = {}
        self.linked_labels = {}
        self.pending_rows = {}
        self.recheck_timer = QTimer(self)
        self.recheck_timer.setSingleShot(True)
        self.recheck_timer.setInterval(180)
        self.recheck_timer.timeout.connect(self.recheck_pending_rows)
        self.document_id = None
        self.drag_start = None
        self.drag_column = None
        self.background = None
        self.background_geometry = None
        self.connections = []
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        viewport.installEventFilter(self)
        if table.model() is not None:
            self.connect_signal(table.model().headerDataChanged, self.header_changed)
            self.connect_signal(table.model().dataChanged, self.follow_active_column)
        if not header_only and table.model() is not None:
            model = table.model()
            self.connect_signal(model.dataChanged, self.model_data_changed)
            for signal in (
                model.modelReset, model.layoutChanged, model.rowsInserted,
                model.rowsRemoved, model.columnsRemoved,
            ):
                self.connect_signal(signal, self.invalidate_exposures)
            self.connect_signal(model.columnsInserted, self.columns_inserted)
            self.connect_signal(table.selectionModel().selectionChanged, self.redraw)
        self.redraw()
        self.show()
        self.raise_()

    def connect_signal(self, signal, callback):
        signal.connect(callback)
        self.connections.append((signal, callback))

    def stop(self):
        self.recheck_timer.stop()
        self.pending_rows.clear()
        self.cancel_drag()
        for signal, callback in self.connections:
            try:
                signal.disconnect(callback)
            except (RuntimeError, TypeError):
                pass
        self.connections.clear()
        if not sip.isdeleted(self.viewport):
            self.viewport.removeEventFilter(self)
        self.hide()
        self.setParent(None)
        self.deleteLater()

    def eventFilter(self, viewport, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
            self.redraw()
            if event.type() == QEvent.Type.Show:
                self.raise_()
        if self.header_only:
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            if event.button() == Qt.MouseButton.RightButton:
                return self.offer_linked_cels(event)
            if event.button() == Qt.MouseButton.LeftButton:
                return self.start_drag(event)
        if self.drag_start is not None:
            if kind == QEvent.Type.UngrabMouse:
                self.cancel_drag(release=False)
                self.update()
                return False
            if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                return self.finish_drag(event)
            if kind == QEvent.Type.MouseMove:
                point = event.position().toPoint() if hasattr(event, "position") else event.pos()
                self.drag_column = self.header.logicalIndexAt(point.x())
                self.update()
                return True
        return False

    def start_drag(self, event):
        point = event.position().toPoint() if hasattr(event, "position") else event.pos()
        cell = self.table.indexAt(point)
        if not cell.isValid() or not cell.data(FRAME_EDITABLE) or not cell.data(FRAME_HAS_CONTENT):
            return False
        row, frame = cell.row(), cell.column()
        if not 1 <= point.y() - self.table.rowViewportPosition(row) <= HANDLE_HEIGHT:
            return False
        self.recheck_pending_rows()
        model = self.table.model()
        keys = self.keyframes_through(model, row, frame)
        position = bisect_left(keys, (frame + 1,)) - 1
        source = keys[position] if position >= 0 else None
        if source is None or source[1] is None:
            return False
        self.drag_start = (row, source[0], frame)
        self.drag_column = frame
        self.viewport.grabMouse()
        return True

    def finish_drag(self, event):
        row, source, start = self.drag_start
        self.drag_start = None
        self.drag_column = None
        self.viewport.releaseMouse()
        point = event.position().toPoint() if hasattr(event, "position") else event.pos()
        target = self.header.logicalIndexAt(point.x())
        if target >= 0 and target != start:
            self.recheck_pending_rows()
            model = self.table.model()
            if model is None or row >= model.rowCount():
                self.update()
                return True
            keys = self.keyframes_through(model, row, model.columnCount() - 1)
            if not move_connected_cels(model, row, keys, source, target - start):
                self.table.window().statusBar().showMessage("Can't move those cels to this range", 3500)
        self.update()
        return True

    def cancel_drag(self, release=True):
        if self.drag_start is not None:
            self.drag_start = None
            self.drag_column = None
            if release and not sip.isdeleted(self.viewport):
                self.viewport.releaseMouse()

    def redraw(self):
        if not sip.isdeleted(self.viewport):
            geometry = self.viewport.geometry()
            if self.geometry() != geometry:
                self.setGeometry(geometry)
            self.background = None
            self.update()

    def geometry_key(self):
        return (self.size(), self.devicePixelRatioF(), self.header.offset(), self.header.count(),
                self.table.verticalHeader().offset() if not self.header_only else 0, self.font())

    def header_geometry_changed(self):
        if self.geometry() != self.viewport.geometry() or self.geometry_key() != self.background_geometry:
            self.redraw()

    def set_current_frame(self, frame):
        previous = self.current_frame
        if previous == frame:
            return
        self.current_frame = frame
        for column in (previous, frame):
            if column is None or not 0 <= column < self.header.count():
                continue
            dirty = self.frame_column_rect(column).intersected(self.rect())
            if not dirty.isEmpty():
                if column == previous and not self.header_only:
                    # During scrubbing Krita only invalidates the new grid column.
                    self.viewport.update(dirty)
                self.update(dirty)

    def follow_active_column(self, first, last, roles):
        # Native scrubbing updates the grid on every step, but coalesces
        # headerDataChanged. Both overlays read the same active-frame role.
        if (first.isValid() and last.isValid() and first.column() == last.column()
                and first.column() != self.native_frame and (not roles or ACTIVE_FRAME in roles)
                and first.data(ACTIVE_FRAME)):
            self.native_frame = first.column()
            self.set_current_frame(self.native_frame)

    def header_changed(self, orientation, first, last):
        if orientation != Qt.Orientation.Horizontal or self.table.model() is None:
            return
        model = self.table.model()
        limit = model.columnCount() - 1
        native = self.native_frame
        if native is not None and first <= native <= min(last, limit):
            if model.headerData(native, orientation, ACTIVE_FRAME):
                return
        if last - first > 256:
            visible = visible_columns(self.header, self.width())
            if visible is None:
                return
            first, last = max(first, visible[0]), min(last, visible[1])
        frame = next(
            (column for column in range(max(0, first), min(last, limit) + 1)
             if model.headerData(column, orientation, ACTIVE_FRAME)),
            None,
        )
        if frame is not None:
            self.native_frame = frame
            self.set_current_frame(frame)

    def invalidate_exposures(self):
        self.cancel_drag()
        self.recheck_timer.stop()
        self.pending_rows.clear()
        self.row_frames.clear()
        self.linked_labels.clear()
        self.native_frame = None
        self.redraw()

    def columns_inserted(self, parent, first, last):
        model = self.table.model()
        if model is None or last != model.columnCount() - 1:
            self.invalidate_exposures()
        else:
            self.redraw()

    def model_data_changed(self, first, last, roles):
        if roles and FRAME_EXISTS not in roles and FRAME_HAS_CONTENT not in roles:
            return
        model = self.table.model()
        changed = False
        for row in range(first.row(), last.row() + 1):
            start, end = first.column(), last.column()
            if not roles and end - start >= 32:
                # Krita sends the same whole-row notification for pixel edits.
                # Check the playhead promptly for auto-key, and merge the rest
                # until the stream of notifications settles.
                previous = self.pending_rows.get(row, (start, end))
                self.pending_rows[row] = min(start, previous[0]), max(end, previous[1])
                self.recheck_timer.start()
                frame = self.current_frame
                if frame is None or not start <= frame <= end:
                    continue
                start = end = frame
            changed |= self.recheck_row(model, row, start, end)
        if changed:
            self.redraw()

    def recheck_pending_rows(self):
        if not self.pending_rows:
            return
        self.recheck_timer.stop()
        pending, self.pending_rows = self.pending_rows, {}
        model = self.table.model()
        changed = False
        for row, (start, end) in pending.items():
            changed |= self.recheck_row(model, row, start, end)
        if changed:
            self.redraw()

    def recheck_row(self, model, row, start, end):
        cached = self.row_frames.get(row)
        changed = False
        if cached is not None:
            through, _, keys = cached
            if start <= through and self.keys_changed(model, row, start, min(end, through), keys):
                self.row_frames.pop(row, None)
                changed = True
        for alias in tuple(self.linked_labels):
            alias_row, column = alias
            if alias_row == row and start <= column <= end:
                if not model.index(row, column).data(FRAME_EXISTS):
                    self.linked_labels.pop(alias)
                    changed = True
        return changed

    @staticmethod
    def keys_changed(model, row, start, end, keys):
        # The native playhead emits untyped dataChanged on the old and new
        # frame columns. Keep cached exposures when those columns still match.
        position = bisect_left(keys, (start,))
        for column in range(start, end + 1):
            cell = model.index(row, column)
            old_key = position < len(keys) and keys[position][0] == column
            if bool(cell.data(FRAME_EXISTS)) != old_key:
                return True
            if old_key:
                if bool(cell.data(FRAME_HAS_CONTENT)) != (keys[position][1] is not None):
                    return True
                position += 1
        return False

    def keyframes_through(self, model, row, last):
        through, number, keyframes = self.row_frames.get(row, (-1, 0, []))
        if last > through:
            number = scan_keyframes(model, row, through + 1, last, number, keyframes, self.linked_labels)
            self.row_frames[row] = last, number, keyframes
        return keyframes

    def paintEvent(self, event):
        if sip.isdeleted(self.header):
            return
        geometry = self.geometry_key()
        if self.background is None or self.background_geometry != geometry:
            self.cache_background(geometry)
        painter = QPainter(self)
        if not self.header_only:
            self.paint_frame_column(painter)
        if self.background is not None:
            painter.drawPixmap(0, 0, self.background)
        self.paint_cursor(painter)

    def cache_background(self, geometry):
        bounds = self.rect()
        if bounds.isEmpty():
            return
        ratio = geometry[1]
        pixmap = QPixmap(self.size() * ratio)
        if pixmap.isNull():
            return
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setFont(geometry[-1])
        tint = QColor(165, 185, 213, 63 if self.header_only else 56)
        for start, end in second_bands(self.header, self.width(), self.fps):
            painter.fillRect(start, 0, end - start, self.height(), tint)
        if not self.header_only:
            self.paint_exposures(painter, bounds, QRegion(bounds))
        painter.end()
        self.background, self.background_geometry = pixmap, geometry

    def paint_exposures(self, painter, dirty, region):
        model = self.table.model()
        columns = visible_columns(self.header, self.width())
        if model is None or not columns:
            return
        rows = self.table.verticalHeader()
        first = max(0, rows.logicalIndexAt(max(0, dirty.top())))
        last = rows.logicalIndexAt(min(self.height() - 1, dirty.bottom()))
        if last < 0:
            last = rows.count() - 1
        selection = self.table.selectionModel().selection()
        first_column, last_column = columns
        for row in range(first, last + 1):
            y, height = rows.sectionViewportPosition(row), rows.sectionSize(row)
            if height < 10:
                continue
            keyframes = self.keyframes_through(model, row, last_column)
            for start, end, number in exposure_spans(keyframes, first_column, last_column):
                x, right = section_span(self.header, start, end)
                rect = QRect(x, y + 1, right - x, height - 2)
                if not region.intersects(rect):
                    continue
                painter.setPen(QColor("#a2a2a2"))
                painter.drawRect(rect.adjusted(0, 0, -1, -1))
                if rect.width() > 2:
                    handle_bottom = y + HANDLE_HEIGHT
                    painter.drawLine(rect.left() + 1, handle_bottom, rect.right() - 1, handle_bottom)
                if number is not None:
                    text = str(number)
                    painter.save()
                    font = painter.font()
                    if painter.fontMetrics().horizontalAdvance(text) + 2 > rect.width():
                        font.setPixelSize(max(6, min(rect.height() - 5, (rect.width() - 1) * 10 // (6 * len(text)))))
                        painter.setFont(font)
                    painter.setPen(QColor("#f0f5f6"))
                    label = rect.adjusted(1, HANDLE_HEIGHT, 0, 0)
                    painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
                    painter.drawText(label, Qt.AlignmentFlag.AlignVCenter, text)
                    painter.restore()
                for selected in selection:
                    if selected.top() <= row <= selected.bottom():
                        selection_start = max(start, selected.left())
                        selection_end = min(end, selected.right())
                        if selection_start <= selection_end:
                            left, edge = section_span(self.header, selection_start, selection_end)
                            painter.fillRect(left, rect.bottom() - 1, edge - left, 2, QColor("#9aa5b2"))

    def frame_column_rect(self, frame):
        if self.header_only:
            x = self.header.sectionViewportPosition(frame)
            width = self.header.sectionSize(frame)
        else:
            x = self.table.columnViewportPosition(frame)
            width = self.table.columnWidth(frame)
        return QRect(x, 0, width, self.height())

    def active_frame_rect(self):
        frame = self.current_frame
        if frame is not None and 0 <= frame < self.header.count():
            return self.frame_column_rect(frame)
        return QRect()

    def paint_frame_column(self, painter):
        rect = self.active_frame_rect()
        if self.rect().intersects(rect):
            # Cover Krita's native orange marks, then paint cel outlines and
            # handles from the overlay background over this red column.
            painter.fillRect(rect, QColor("#6c2931"))

    def paint_cursor(self, painter):
        if self.header_only:
            rect = self.active_frame_rect()
            if self.rect().intersects(rect):
                painter.fillRect(rect, QColor("#b52b34"))
                text = str(self.current_frame)
                painter.save()
                painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
                text_width = painter.fontMetrics().horizontalAdvance(text)
                if text_width > rect.width():
                    font = painter.font()
                    font.setPixelSize(max(6, painter.fontMetrics().height() * rect.width() // text_width))
                    painter.setFont(font)
                painter.setPen(QColor("#ffffff"))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
                painter.restore()
        if self.drag_column is not None and self.drag_column >= 0:
            painter.fillRect(self.frame_column_rect(self.drag_column), QColor(178, 178, 178, 90))

    def offer_linked_cels(self, event):
        table = self.table
        position = event.position().toPoint() if hasattr(event, "position") else event.pos()
        cell = table.indexAt(position)
        model = table.model()
        if (model is None or not cell.isValid() or not cell.data(FRAME_EDITABLE)
                or cell.data(FRAME_EXISTS) or cell.data(SPECIAL_KEYFRAME)
                or len(table.selectionModel().selectedIndexes()) > 1):
            return False
        self.recheck_pending_rows()
        row = cell.row()
        sources = [
            (frame, number)
            for frame, number in self.keyframes_through(model, row, model.columnCount() - 1)
            if number is not None
        ]
        if not sources:
            return False
        destination = QPersistentModelIndex(cell)
        menu = LinkedCelMenu(table)
        menu.setObjectName("CompactAnimationCelMenu")
        menu.setStyleSheet("""
            QMenu#CompactAnimationCelMenu {
                background: #333333; border: 1px solid #626262;
            }
            QWidget#CompactAnimationCelMenuContents {
                background: #393939; color: #e4e4e4;
            }
            QWidget#CompactAnimationCelMenuContents QLabel { color: #d0d0d0; }
            QWidget#CompactAnimationCelMenuContents QToolButton {
                color: #eeeeee; padding: 4px 6px;
            }
            QWidget#CompactAnimationCelMenuContents QToolButton:hover { background: #505050; }
        """)
        contents = QWidget()
        contents.setObjectName("CompactAnimationCelMenuContents")
        layout = QHBoxLayout(contents)
        layout.setContentsMargins(6, 6, 6, 6)
        choices = QListWidget()
        choices.setMinimumWidth(95)
        choices.setMinimumHeight(132)
        choices.setAccessibleName("Linked cels")
        for frame, number in sources:
            item = QListWidgetItem(f"Cel {number}  ·  {frame}")
            item.setData(Qt.ItemDataRole.UserRole, frame)
            choices.addItem(item)
        layout.addWidget(choices)
        commands = QVBoxLayout()
        layout.addLayout(commands)
        commands.addWidget(QLabel("Frame actions"))
        choices.itemClicked.connect(menu.choose_cel)
        for label, command in (
            ("New blank frame", "add_blank_frame"),
            ("Duplicate current drawing", "add_duplicate_frame"),
            ("Krita frame menu…", "native"),
        ):
            button = QToolButton(contents)
            button.setText(label)
            button.setProperty("frameCommand", command)
            button.clicked.connect(menu.choose_command)
            commands.addWidget(button)
        commands.addStretch()
        widget_action = QWidgetAction(menu)
        widget_action.setDefaultWidget(contents)
        menu.addAction(widget_action)
        screen_position = (
            event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
        )
        menu.exec(screen_position)
        chosen = menu.chosen
        menu.deleteLater()
        if chosen is None:
            return True
        if chosen == "native":
            return False
        if not sip.isdeleted(model) and destination.isValid():
            target = model.index(destination.row(), destination.column())
            if isinstance(chosen, int):
                source = model.index(destination.row(), chosen)
                if link_cel(model, source, target):
                    names = dict(sources)
                    self.linked_labels[(destination.row(), destination.column())] = names[chosen]
                    self.row_frames.pop(destination.row(), None)
                    self.redraw()
                else:
                    table.window().statusBar().showMessage("Krita could not place the linked cel", 4000)
            else:
                action = native_action(table.window(), chosen)
                if action is not None and action.isEnabled():
                    table.setCurrentIndex(target)
                    action.trigger()
        return True


def timeline_table(docker):
    views = docker.findChildren(QTableView)
    table = next(
        (view for view in views if view.inherits("KisAnimTimelineFramesView")),
        None,
    )
    if table is None:
        table = next(
            (view for view in views if view.model() is not None
             and view.model().inherits("KisAnimTimelineFramesModel")),
            None,
        )
    return table


class TimelineLayerButtons(QWidget):
    def __init__(self, main, docker, table, native_button=None, commands=()):
        super().__init__(docker)
        self.main = main
        self.docker = docker
        self.original_titlebar = None
        self.fallback_titlebar = None
        self.setObjectName("CompactAnimationTimelineCommands")
        self.table = table
        self.native_button = native_button
        self.native_hidden = native_button.isHidden() if native_button is not None else True
        self.buttons = []
        self.native_zoom = next((button for button in table.findChildren(QToolButton)
                                 if button.inherits("KisZoomButton")), None)
        self.native_zoom_hidden = self.native_zoom.isHidden() if self.native_zoom is not None else True
        self.corner_timer = QTimer(self)
        self.corner_timer.setSingleShot(True)
        self.corner_timer.timeout.connect(self.reposition_corner)
        self.in_corner = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 0, 3, 0)
        layout.setSpacing(2)

        self.native_add = commands[0] if commands else None
        self.native_remove = commands[1] if commands else None
        self.pin_menu = commands[2].menu() if commands else None
        add = self.button(layout, "paint", "New layer")
        add.clicked.connect(self.add_layer)
        if commands or table.metaObject().indexOfMethod("slotRemoveLayer()") >= 0:
            remove = self.button(layout, "remove", "Remove layer")
            remove.clicked.connect(self.remove_layer)
        if self.pin_menu is not None:
            pin_button = self.button(layout, "pin", "Pin existing layer")
            pin_button.clicked.connect(self.show_pin_menu)

        layout.addSpacing(4)
        for name, amount in (("out", -0.18), ("in", 0.18)):
            zoom = self.button(layout, f"zoom-{name}", f"Zoom timeline {name}")
            zoom.setProperty("zoomAmount", amount)
            zoom.clicked.connect(self.zoom_from_button)

    def button(self, layout, icon, label):
        button = QToolButton(self)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setAutoRaise(True)
        button.setIcon(tool_icon(icon))
        button.setIconSize(QSize(15, 15))
        button.setFixedSize(19, 19)
        button.setText(label)
        button.setToolTip(label)
        button.setAccessibleName(label)
        layout.addWidget(button)
        self.buttons.append(button)
        return button

    @pyqtSlot()
    def add_layer(self):
        self.invoke_layer("slotAddNewLayer", self.native_add, "add_new_paint_layer")

    @pyqtSlot()
    def remove_layer(self):
        self.invoke_layer("slotRemoveLayer", self.native_remove)

    @pyqtSlot()
    def show_pin_menu(self):
        button = self.sender()
        if not sip.isdeleted(self.pin_menu):
            self.pin_menu.popup(button.mapToGlobal(QPoint(0, button.height())))

    @pyqtSlot()
    def zoom_from_button(self):
        self.zoom(self.sender().property("zoomAmount"))

    def invoke_layer(self, slot, action=None, fallback=None):
        if self.table.model() is None or not self.table.isEnabled():
            return
        if self.table.metaObject().indexOfMethod(f"{slot}()") >= 0:
            QMetaObject.invokeMethod(self.table, slot, Qt.ConnectionType.DirectConnection)
        else:
            if action is None and fallback is not None:
                action = native_action(self.main, fallback)
            if action is not None and not sip.isdeleted(action) and action.isEnabled():
                action.trigger()

    def zoom(self, amount):
        table = self.table
        if table.model() is None or table.model().columnCount() == 0:
            return
        if table.metaObject().indexOfMethod("slotZoom(double)") >= 0:
            QMetaObject.invokeMethod(table, "slotZoom", Qt.ConnectionType.DirectConnection, Q_ARG(float, amount))
        else:
            header = table.horizontalHeader()
            width = header.defaultSectionSize()
            header.setMinimumSectionSize(2)
            header.setDefaultSectionSize(max(3, round(width * (1 + amount))))

    def corner_rect(self):
        ruler = self.table.horizontalHeader().geometry()
        cells = self.table.viewport().geometry()
        if self.table.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            left, right = cells.right() + 1, self.table.width()
        else:
            left, right = 0, cells.left()
        return QRect(left + 2, ruler.top(), max(0, right - left - 4), ruler.height())

    def eventFilter(self, watched, event):
        if self.in_corner and event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
            self.schedule_corner()
        return False

    def schedule_corner(self):
        if not self.corner_timer.isActive():
            self.corner_timer.start(0)

    def reposition_corner(self):
        if not self.in_corner:
            return
        area = self.corner_rect()
        width, height = self.sizeHint().width(), self.sizeHint().height()
        if area.width() < width or area.height() < height:
            # A tiny layer pane can still use the existing title row.
            self.leave_corner()
            self.mount_titlebar()
            self.show()
            return
        geometry = QRect(area.left(), area.top() + (area.height() - height) // 2, width, height)
        if self.geometry() != geometry:
            self.setGeometry(geometry)
            self.raise_()

    def leave_corner(self):
        if self.in_corner:
            self.in_corner = False
            self.corner_timer.stop()
            if sip.isdeleted(self.table):
                return
            self.table.viewport().removeEventFilter(self)
            try:
                self.table.horizontalHeader().geometriesChanged.disconnect(self.schedule_corner)
            except (RuntimeError, TypeError):
                pass

    def activate(self):
        area = self.corner_rect()
        if area.width() >= self.sizeHint().width() and area.height() >= self.sizeHint().height():
            self.setParent(self.table)
            self.in_corner = True
            self.table.viewport().installEventFilter(self)
            self.table.horizontalHeader().geometriesChanged.connect(self.schedule_corner)
            self.reposition_corner()
        else:
            self.mount_titlebar()
        self.show()
        if self.native_button is not None:
            self.native_button.hide()
        if self.native_zoom is not None:
            self.native_zoom.hide()

    def mount_titlebar(self):
        titlebar = self.docker.titleBarWidget()
        layout = titlebar.layout() if titlebar is not None else None
        if isinstance(layout, QHBoxLayout):
            # This is Krita's existing transport/title row. The layout owns
            # the space for every button, including on narrow timelines.
            position = min(2, layout.count()) if titlebar.inherits("KisUtilityTitleBar") else layout.count()
            layout.insertWidget(position, self)
        else:
            self.original_titlebar = titlebar
            self.fallback_titlebar = QWidget(self.docker)
            layout = QHBoxLayout(self.fallback_titlebar)
            layout.setContentsMargins(3, 0, 3, 0)
            layout.setSpacing(4)
            if titlebar is None:
                layout.addWidget(QLabel(self.docker.windowTitle()), 1)
            else:
                self.docker.setTitleBarWidget(None)
                layout.addWidget(titlebar, 1)
                titlebar.show()
            layout.addWidget(self)
            self.docker.setTitleBarWidget(self.fallback_titlebar)

    def stop(self):
        self.leave_corner()
        if self.native_zoom is not None and not sip.isdeleted(self.native_zoom):
            self.native_zoom.setVisible(not self.native_zoom_hidden)
        if self.native_button is not None and not sip.isdeleted(self.native_button):
            self.native_button.setVisible(not self.native_hidden)
        parent = self.parentWidget()
        if parent is not None and parent.layout() is not None:
            parent.layout().removeWidget(self)
        self.hide()
        self.setParent(None)
        if self.fallback_titlebar is not None and not sip.isdeleted(self.docker):
            if self.original_titlebar is not None:
                self.fallback_titlebar.layout().removeWidget(self.original_titlebar)
                self.original_titlebar.setParent(self.docker)
            self.docker.setTitleBarWidget(self.original_titlebar)
            self.fallback_titlebar.deleteLater()
        self.deleteLater()


def replace_layer_menu(main, docker):
    table = timeline_table(docker)
    if table is None:
        return None
    direct = table.findChildren(QToolButton, options=Qt.FindChildOption.FindDirectChildrenOnly)
    candidates = [button for button in direct if button.menu() is not None]
    if not candidates:
        candidates = [
            button for button in table.findChildren(QToolButton)
            if button.menu() is not None and button.menu().parent() is table
        ]
    for button in candidates:
        commands = [action for action in button.menu().actions() if not action.isSeparator()]
        if len(commands) == 3 and commands[-1].menu() is not None:
            if all(action.menu() is None for action in commands[:2]):
                return TimelineLayerButtons(main, docker, table, button, commands)
    native_button = candidates[0] if len(candidates) == 1 else None
    return TimelineLayerButtons(main, docker, table, native_button)


class TimelineTiming(QObject):
    def __init__(self, timer, overlays):
        super().__init__(timer)
        self.overlays = overlays

    def sync(self, view):
        document = view.document() if view is not None else None
        fps = max(0, document.framesPerSecond()) if document is not None else 0
        frame = document.currentTime() if document is not None else None
        root = document.rootNode() if document is not None else None
        identity = root.uniqueId() if root is not None else None
        for overlay in self.overlays:
            if sip.isdeleted(overlay):
                continue
            if overlay.document_id != identity:
                overlay.document_id = identity
                overlay.invalidate_exposures()
            # The document time can lag behind the model while the user scrubs.
            # Once the native ruler supplies a playhead, keep using it.
            displayed = overlay.native_frame if overlay.native_frame is not None else frame
            if overlay.fps != fps:
                overlay.fps = fps
                overlay.redraw()
            overlay.set_current_frame(displayed)


def add_timeline_bands(docker, timer):
    table = timeline_table(docker)
    if table is None:
        return ()

    header = table.horizontalHeader()
    overlays = (TimelineOverlay(table.viewport(), table), TimelineOverlay(header.viewport(), table, True))

    for overlay in overlays:
        overlay.connect_signal(table.horizontalScrollBar().valueChanged, overlay.redraw)
        overlay.connect_signal(table.verticalScrollBar().valueChanged, overlay.redraw)
        overlay.connect_signal(header.sectionResized, overlay.redraw)
        overlay.connect_signal(header.geometriesChanged, overlay.header_geometry_changed)
    overlays[0].connect_signal(table.verticalHeader().sectionResized, overlays[0].redraw)
    timer.timeline_timing = TimelineTiming(timer, overlays)
    timer.timeline_timing.sync(timer.view())
    return overlays
