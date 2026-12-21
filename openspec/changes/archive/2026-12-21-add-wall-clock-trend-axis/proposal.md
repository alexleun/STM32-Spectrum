# Proposal

## Why

The trend x-axis currently shows only seconds relative to the start of the
stream. During long logging sessions an operator who sees an event in the
waveform cannot tell what time of day it happened without manually combining
the relative time with the session start. Operators need local hour/minute/
second labels on the chart without labeling every sample point.

## What Changes

- Anchor each board's trend to a host wall-clock timestamp when its first
  sample block arrives (the client records the host receipt time on each
  `SampleBlock`).
- Show sparse local wall-clock labels (`HH:MM:SS`) on the trend bottom axis via
  a custom pyqtgraph axis; only automatic tick positions are labeled, not every
  point. Dates are prefixed (`MM-DD HH:MM:SS`) when visible ticks cross midnight
  and fractional seconds appear when zoomed below one second.
- Show the full local date/time (`YYYY-MM-DD HH:MM:SS.mmm`) in the hover cursor
  readout alongside the channel value.
- Apply the same wall-clock axis to the Overlay chart and align overlaid curves
  by their board wall anchors when available.
- Keep relative seconds internally so downsampling, zoom/pan, trigger markers
  and capture behavior remain unchanged; fall back to relative time when no
  anchor exists.

## Impact

- Host GUI only: `gui/trend.py`, `gui/views.py`, `gui/main_window.py`, plus
  additive `SampleBlock.received_at` in `client.py`.
- No firmware, protocol, CSV/meta schema, recording or trigger-semantics changes.
