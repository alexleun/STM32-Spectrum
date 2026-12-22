# Design

## Default / Auto

- **Default** resets analyzer controls to rate 100000, FFT 4096, Hann, avg 4,
  fps 15; display to dBFS, linear frequency, no legend, cursor on, Full span,
  CH0/CH1 visible, no diff/ratio/holds/average, phase on, avg frames 16, trace
  channel CH0, views visible; clears traces/markers/cursor. If streaming,
  re-applies config via `apply_config`; if idle but connected (`device` set),
  sends `configure`; otherwise just resets UI. Status shows `Defaults restored`
  or error.
- **Auto** sets span to Full, then fits Y range to the current selected trace
  display values: `y_low=max(-120, floor(min-5))`,
  `y_high=min(5, ceil(max+5))`, enforcing ≥20 dB span. Shows `Auto scale: ...`.

## Cursor

- `Cursor` checkbox default on; `cursor_vline` (angle 90) and `cursor_hline`
  (angle 0) added to plot, hidden until mouse move.
- `_on_mouse_moved` only runs when cursor enabled; maps scene to view point,
  computes freq (respecting log axis), calls `_update_cursor(freq, view_x)`.
- `_update_cursor` shows `Cursor: f kHz CH0 dBFS CH1 dBFS [phase]`; horizontal
  line sits at selected trace display level (dBFS or dBc); vertical line at
  cursor x (log10(freq) in log mode). Frame updates refresh the cursor if
  active; disabling cursor hides lines and shows `Cursor: off`.

## Waterfall orientation

`pyqtgraph.ImageItem` defaults to column-major `(column,row)`. Our history
array is `(history_rows, bins)`, which made history map to X and frequency to Y.
Construct `ImageItem(axisOrder="row-major")` so array axis 0 (rows/history) maps
to Y and axis 1 (bins/frequency) maps to X; existing rect
`(0, -history*0.1, max_freq, history*0.1)` and axis labels (bottom Frequency,
left History s) then display correctly.

## View toggles

`Spectrum view`, `Waterfall view`, `Marker view` checkboxes (default checked)
toggle `plot.setVisible`, `waterfall_plot.setVisible`, and marker table/graphics
visibility. Marker data is retained while hidden; `_update_markers` respects the
marker view checkbox on frame updates.

## Tests / docs

Offscreen GUI tests for Default/Auto, crosshair on/off, view toggles (including
marker line/label visibility), row-major waterfall; README/host README updated.
