import sys

if "PyQt6.QtCore" in sys.modules:
    from PyQt6.QtCore import QItemSelection, QItemSelectionModel, Qt
    from PyQt6.QtWidgets import QDockWidget, QTreeView
else:
    from PyQt5.QtCore import QItemSelection, QItemSelectionModel, Qt
    from PyQt5.QtWidgets import QDockWidget, QTreeView

from .shortcuts import native_action

LAYERS = {"paintlayer", "grouplayer", "vectorlayer", "clonelayer", "filelayer"}
SELECT = QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows


def node_ids(view):
    return {node.uniqueId().toString() for node in view.selectedNodes()}


def clip_below(main, view):
    document = view.document() if view is not None else None
    layer = document.activeNode() if document is not None else None
    docker = main.findChild(QDockWidget, "KisLayerBox")
    tree = docker.findChild(QTreeView, "listLayers") if docker is not None else None
    inherit = native_action(main, "toggle_layer_inherit_alpha")
    if tree is None or inherit is None or layer is None or layer.type() not in LAYERS or layer.locked():
        return "Select an unlocked layer in the Layers docker."

    cursor = tree.currentIndex()
    selection = tree.selectionModel()
    if not cursor.isValid() or selection is None:
        return "Select the layer in the Layers docker first."

    target_id = layer.uniqueId().toString()
    original = selection.selection()
    selection.select(cursor, SELECT)
    if node_ids(view) != {target_id}:
        selection.select(original, SELECT)
        return "Select the layer in the Layers docker first."

    if layer.inheritAlpha():
        inherit.trigger()
        return ""

    parent = layer.parentNode()
    siblings = parent.childNodes() if parent is not None else []
    stack = []
    for sibling in reversed(siblings):
        if not stack and sibling.uniqueId().toString() != target_id:
            continue
        if sibling.type() not in LAYERS:
            break
        stack.append(sibling)
        if len(stack) > 1 and not sibling.inheritAlpha():
            break
    if len(stack) < 2 or stack[-1].inheritAlpha():
        selection.select(original, SELECT)
        return "There is no unclipped layer immediately below this layer."

    pass_through = getattr(parent, "passThroughMode", None)
    if (parent.uniqueId() != document.rootNode().uniqueId() and pass_through is not None
            and not pass_through() and siblings[0].uniqueId() == stack[-1].uniqueId()):
        inherit.trigger()
        return ""

    group = native_action(main, "create_quick_group")
    if group is None or not group.isEnabled() or any(node.locked() for node in stack):
        selection.select(original, SELECT)
        return "The selected layers could not be grouped for clipping."
    bottom = cursor.sibling(cursor.row() + len(stack) - 1, 0)
    if not bottom.isValid():
        selection.select(original, SELECT)
        return "The clipping base is unavailable in the Layers list."

    selection.select(QItemSelection(cursor, bottom), SELECT)
    expected = {node.uniqueId().toString() for node in stack}
    if node_ids(view) != expected:
        selection.select(original, SELECT)
        return "The Layers list does not show the full clipping stack."
    group.trigger()
    document.waitForDone()

    grouped_layer = document.nodeByUniqueID(layer.uniqueId())
    if grouped_layer is None or grouped_layer.parentNode().uniqueId() == parent.uniqueId():
        return "Krita could not create the clipping group."
    document.setActiveNode(grouped_layer)
    selection.select(tree.currentIndex(), SELECT)
    if node_ids(view) != {target_id}:
        return "Group created. Select the top layer and click Clip Below again."
    inherit.trigger()
    return ""
