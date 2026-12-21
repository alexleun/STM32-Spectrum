# Design

## Context

`TrendWidget` stores x values as seconds relative to the first block's board
timestamp. `SampleBlock` has only board uptime `timestamp_ms`; there is no RTC
or wall-clock field in the protocol. The client receive thread already times
packet arrivals with `time.monotonic()` for statistics, so it can also record
`time.time()` per packet.

## Decisions

- Add `received_at: float = 0.0` (host epoch seconds) to `SampleBlock`, set in
  `DaqClient._rx_loop()` right after `recvfrom`. Existing constructors/tests keep
  the default.
- `MainWindow._on_blocks_gui()` sets `BoardSession.wall_anchor` on the first
  block of a connection to `block.received_at` (fallback `time.time()`), calls
  `trend.set_wall_anchor(anchor)`, and keeps the Overlay axis anchored to the
  active board (falling back to the first anchored board). On disconnect the
  anchor is cleared.
- `WallClockAxis(pg.AxisItem)` keeps data coordinates unchanged and overrides
  `tickStrings()` to convert `anchor + value*scale` with
  `datetime.fromtimestamp()` into local `%H:%M:%S` labels. Multi-day visible
  ticks add `%m-%d `; sub-second spacing adds fractional seconds. With no anchor
  it delegates to the default relative-seconds formatting.
- `TrendWidget.set_wall_anchor()` updates the axis, sets the bottom label to
  `Local time`, and marks a redraw; configure/theme preserves the axis. Cursor
  readout uses `format_wall_timestamp()` for `YYYY-MM-DD HH:MM:SS.mmm`.
- `OverlayView.set_wall_anchor()` updates its axis and shifts each board's
  relative curve x by `trend.wall_anchor - axis_anchor` so anchored boards align
  on wall time; unanchored trends stay at offset 0.

## Non-Goals

- Adding an RTC/NTP firmware clock or changing protocol/CSV/meta schemas.
- Labeling individual sample points or storing extra per-point timestamps.
