# Design

- Add a shared `format_frequency_hz()` helper in `spectrum_window.py` and use
  it for marker labels/table, cursor, peak and status readouts. Thresholds:
  below 1 kHz uses Hz, below 1 MHz uses kHz, otherwise MHz; values include the
  unit in table cells and preserve sign for signed deltas.
- Give the marker table row selection (`SingleSelection`, `SelectRows`), track
  the selected marker index, highlight its plot line (width 2), and expose a
  Delete marker button plus Delete-key shortcut. Block marker-table signals
  while rebuilding rows/selection to prevent re-entrant marker updates.
- On marker deletion, remove only the selected marker and refresh table,
  renumbering, plot markers and deltas. Clear markers resets all state.
- In the HF GUI add a `CH0 live` checkbox (default on) that controls visibility
  of the live `curve0` only; Max/Min/Average trace visibility remains
  independent.
- Extend offscreen tests for auto unit formatting, marker select/delete in both
  GUIs and the CH0 live toggle, then update documentation.
