# Design

## Layout and menus

- Central widget: vertical splitter with Spectrum, Waterfall and Phase plots,
  marker table below, then peak/cursor/status labels.
- Right `QDockWidget("Setup & Display")` with a `QScrollArea` containing grouped
  grids: Analyzer (board IP, rate, FFT, window, avg, fps, Apply), Display
  (CH0/CH1, scale, log, legend, cursor, diff/ratio, waterfall channel, frequency
  start/stop, Full span), Traces (channel, max/min/avg, avg frames, clear),
  Markers (Peak marker, click-to-add, clear) and Views (spectrum/waterfall/
  marker table/phase).
- Menu bar: File (Export CSV/Save Screenshot/Exit), Setup (Show Controls Panel,
  Default Settings, Auto Set, Clear Traces, Clear Markers), View (checkable
  actions synced to checkboxes) and Help (About).
- Top `QToolBar` holds on-screen buttons: Connect && Start, Stop, Default, Auto.

## Frequency range

- `freq_start_spin` / `freq_stop_spin` in kHz (0–500 kHz, 0.01 kHz resolution,
  default 0 and current Nyquist = rate/2000 kHz); `Full span` button sets
  0..Nyquist.
- `_apply_frequency_range` sets X range for spectrum and phase (log10 coords
  when Log frequency is enabled) and linear frequency range for waterfall.
  `_push_waterfall` keeps the selected frequency range rather than resetting to
  0..Nyquist. Default/Auto call `_set_full_span()`. Phase curve updates no longer
  override the selected X range.

## Marker overlay fix

- Marker lines/labels on the spectrum plot are always explicitly visible when
  created/updated, independent of the marker table visibility. `show_markers_check`
  (relabeled **Marker table**) only hides/shows the table. `_on_view_toggled`
  hides the spectrum/waterfall plots and marker table; Peak Marker and
  click-to-add continue to work with only Spectrum view enabled.

## Verification

Offscreen GUI tests cover menu bar/toolbar/About, dock show/hide, 10–50 kHz range
on spectrum and waterfall, full span, marker creation with waterfall/marker
table hidden, and all prior GUI/trace/protocol tests.
