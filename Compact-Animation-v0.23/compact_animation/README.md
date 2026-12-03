# Compact Animation

A Krita Python plugin for a denser frame-by-frame animation workspace. The layout uses
Krita's own tools, controls, layer stack and animation timeline. The toggle also applies neutral-gray chrome, tighter bars and dock headers, and smaller
icons in the main toolbars and native timeline to the current window.

1. In Krita, choose **Tools → Scripts → Import Python Plugin…** and select the ZIP.
2. Restart Krita. In **Settings → Configure Krita → Python Plugin Manager**, enable
   **Compact Animation** and restart again.
3. Open a document. Compact Animation applies itself on the first document in
   each window. Change this in **Tools → Scripts → Compact Animation on Startup**.
   Use **Compact Animation Workspace** in the same menu to toggle the current
   window and restore its previous layout.

The left column holds Brush Presets, compact Size and Opacity sliders and brush blending, Tool
Options, a scrollable Brush Sizes grid, and Palette with a native color-selector tab. Size tiles show increasingly
large dots and highlight the current size. Toggle the workspace to restore the
top toolbar's original sliders. Foreground and background swatches below the
tool icons open color pickers. On the
right, Overview and Onion Skins share a tab group above Selected Layer and Layers.
Selected Layer displays the active layer's blend mode, opacity, visibility, lock
and animation status, with access to Krita's Layer Properties action when available. The native
Timeline spans the bottom of the canvas and bands alternate each second at the
active document’s frame rate. If Tool Options is configured to appear in
the toolbar, it stays there.

Save your usual workspace in Krita before experimenting if you'd like to recall it
across restarts. The toggle captures the previous layout for the current window and
session. Switch it off before choosing another workspace or quitting if you want to
return to your prior layout.

Designed for desktop Krita with Python plugins enabled, including the Qt 5 and Qt 6
builds. This prototype was tested with Qt 5 widgets and a simulated Krita window.
Krita's native widgets and Qt style determine the final panel sizes. Playback controls
and frame cells use Krita's native timeline.

## Timeline and input

A single outlined box spans each raster drawing's exposure. The number at the
start of the box is the drawing's order on that track. Blank keyframes stop the
box and leave a gap until the next drawing. Right-click an empty slot on the
same row and pick a cel from the left side of the popup to link it to a drawing on
that layer. This uses Krita's clone-frame operation. The menu leaves existing
keyframes alone and offers **Krita frame menu…** for the native options. The
top outlined strip of an exposure is a drag handle. It shifts connected drawings and
their ending blank keyframe on the same layer, if the destination is clear.
The frame-wide playhead shows the current frame number in the ruler.
To end a hold, use **Create Blank Frame** at the first frame that should be
empty. Folder cels with independent sublayers are outside Krita's raster frame
model and are not added by this plugin.

With the workspace active:

| Keys | Action |
| --- | --- |
| Ctrl+Q / Ctrl+E | Previous / next frame |
| E | Switch to a separate eraser preset, preferring Eraser Circle |
| B | Restore the painting preset, size and opacity |
| G | Alternate Gradient and Fill |

Use the two timeline zoom buttons marked with zoom tooltips to adjust frame
width. When the compact cel picker links an exposure, both show the source
cel's number during the current workspace session. Krita keeps the actual
clone in the document. The overlay's shared labels are session-only.


The left rail groups common Krita tools. Clicking Selection opens a Subtools
tab with available selection tools. Krita's full Toolbox remains in
**Settings → Dockers**. Paint, Group, and Clone buttons sit above the Layers
docker. The compact workspace hides duplicate foreground and background controls and
moves available gradient and pattern pickers beside the palette. The timeline
also exposes its native New, Remove, and Pin Existing Layer controls directly
when there is room.


The compact filled Size and Opacity bars support dragging and
double-clicking to type a value. The original toolbar widgets stay in place
and are hidden with the toolbar while the compact workspace is active.
The checkerboard square below the color swatches toggles eraser mode for
the current brush. Preserve Alpha sits below brush blending. Mirror and
wrap controls sit below Overview. Pattern and gradient pickers appear only
while Fill or Gradient is active. Tool Options uses smaller labels and
tighter controls without disabling access to wider options.


The New Layer, Remove Layer, and magnifier buttons use the gray area
to the left of the timeline ruler. On narrow docks they can use the existing
title row instead. The playhead is red, aligned to exactly one frame cell
in the grid and ruler. Playback redraws are restricted to the columns it visits.


The workspace hides dock headers and the main toolbars. Edit Brush Settings
opens Krita's native brush editor from the bottom of the Tool Options area.
Toggling off restores the toolbars, headers, and original workspace.

Krita can send a whole-row timeline update when brush strokes change pixels. The
overlay checks the current frame immediately and coalesces full row checks until
the notifications pause. Broad changes outside the current frame can take about
180 ms after the last notification to show on the overlay.

## Shapes, effects and clipping

Shape Fill and Outline settings use exclusive buttons. FG and BG use the
current foreground and background colors. The buttons update Krita's native
shape options, including the Pattern settings.

The Effects panel applies Krita's native Pixelate or Gaussian Blur filter to
the active unlocked paint layer. It uses Krita's filter stroke, which supports
the normal Undo command.

Select a layer and click **Clip Below** in the layer button strip. It looks
down past layers with inherited alpha to find the first unclipped layer. If
that stack is already isolated, the button toggles alpha inheritance on the
selected layer. Otherwise, it uses Krita's Quick Group command to isolate the
stack before enabling inheritance. Clicking again removes inheritance and
leaves the group in place. Krita still displays and saves the real group.
