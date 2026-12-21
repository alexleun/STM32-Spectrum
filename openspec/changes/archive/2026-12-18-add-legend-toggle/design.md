# Design

## Context

`TrendWidget` and `OverlayView` each create a pyqtgraph LegendItem via
`PlotItem.addLegend()` and show every channel/board entry in a single column.
There is no UI toggle, and the legend is visible by default.

## Decision

- Add `show_legend: bool = False` to `AppConfig` (normalized to False on load if
  not a bool). Default off matches the complaint that the legend is too large;
  users can enable it from the View menu.
- `TrendWidget.set_show_legend(visible)` and `OverlayView.set_show_legend(visible)`
  store the flag and call `LegendItem.setVisible()`; `_add_legend()` creates a
  compact legend (`labelTextSize="8pt"`, `horSpacing=4`, `verSpacing=0`) and
  applies the current visibility. `configure()`/`_rebuild()` preserve it.
- `BoardViewArea.set_show_legend(visible)` forwards to all panes and the overlay
  and stores the flag so panes added later inherit it.
- `MainWindow` adds a checkable **View -> Show legend** action bound to
  `_set_show_legend()`, initializes from config, and updates `config.show_legend`.

## Non-Goals

- Per-channel legend selection or legend repositioning.
- Changing the plot axis labels, cursor readout or theme.
