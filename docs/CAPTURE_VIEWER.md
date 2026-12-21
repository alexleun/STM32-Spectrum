# Capture Viewer and `.daq` Binary Logs

The host application records a session folder containing `meta.json`,
`events.log` and either `data.csv` (CSV format) or `data.daq` (compact binary
format). The capture viewer opens either format offline for waveform analysis
without connecting a board.

## Launching the viewer

- Main window: **File -> Open capture in viewer...** (`Ctrl+Shift+O`)
- CLI: `daq view <capture-folder | data.daq | data.csv>`
- Installed script: `daq-viewer [path]`
- Portable release: `STM32-DAQ-Viewer.exe [path]`

No capture path opens an empty viewer; use **File -> Open capture folder...**
or **File -> Open capture file...** (`Ctrl+O`). The viewer does not bind UDP
ports or take the capture lock, so it can stay open while the live window or a
recording is running.

## What the viewer shows

- Session summary: format, file size, board address, status, rate, duration,
  frame count, channel count, run metadata and trigger summary when present.
- Channel table with visibility checkboxes, colors, display names, units and
  the cursor value at the hovered sample (formatted with the saved channel
  calculation, or raw ADC counts when **Raw counts** is checked). Click a
  checkbox to hide/show a channel.
- Waveform plot with the shared local wall-clock axis (`HH:MM:SS`; full
  `YYYY-MM-DD HH:MM:SS.mmm` in the cursor readout, `(t=...)` capture-relative
  seconds alongside). Event lines are dashed orange; clicking an event in the
  left list centres the window on it.
- Time navigation controls: **Start** and **Window** (seconds), **Load**,
  **Prev**, **Next** and **Fit** (whole capture). Zoom and pan inside the loaded
  window with the mouse as in the live trend.
- Optional **View -> Show legend** / **Legend** checkbox for channel names.
- Saved user channel names and linear calculations from `meta.json` are applied
  by default (`display_name`; `format.scale/offset/unit/decimals`). Use the
  **Raw counts** checkbox to view/plot raw ADC counts; older captures without
  display metadata fall back to canonical channel names and the board's nominal
  descriptor conversion.
- **File -> Exit** (`Ctrl+Q`) and **Help -> About STM32-DAQ Viewer**.

## Capture formats

### CSV (`data.csv`)

Unchanged full-rate text format: one row per frame with `time_s`, `sequence`,
`frame`, optional `tick`, logged analog channels and optional `DIO` hex column.
The viewer loads the row columns into memory; good for shorter sessions and
maximum portability.

### Binary `.daq` (`data.daq`)

A compact little-endian record stream written by `DaqSink`:

```text
file header   magic "STMDAQF1" (8 B), version u16, header_len u16, flags u32
record header type u8, payload_len u32

type 1 block  time_s f64, sequence u32, timestamp_ms u32, sample_rate_hz u32,
              sync_tick u32, first_frame u16, frame_count u16, block_frames u16,
              source_channels u16, logged_channels u16, flags u16
              + frame-major u16 payload: logged analog channels, then one DIO
                word per frame when the DIO flag is set
type 2 event  time_s f64 + UTF-8 text
type 3 anchor t0_board_ms u64 + started_at f64
```

- Analog samples are stored as raw 16-bit little-endian counts, losslessly,
  only for the channels selected in **Log** (`meta.json` records the channel
  order/mapping under `daq` and `csv`). `meta.json` channel entries also carry
  the effective user `display_name` and `format` calculation so the viewer and
  analysis tools can reproduce the live display without altering raw values or
  canonical CSV/`.daq` channel names.
- Triggered captures store the same pre/post frame slices as CSV through the
  same recorder path; `first_frame` and `frame_count` preserve exact frame
  indices and DIO values.
- Records are length-prefixed and flushed on events/anchor and the recorder
  flush interval. A crash can leave at most one truncated tail record; the
  reader keeps every complete record and `meta.json` remains at `recording`
  until a normal close.
- A session folder is:

```text
2026-12-21_140512_192.168.1.51\
  data.daq      binary block log (or data.csv for CSV format)
  meta.json     session metadata, channel dictionary and daq format descriptor
  events.log    readable time_s event lines (start/stop, marks, gaps, trigger)
```

The recorder writes `data.daq` and `meta.json` with `"format": "daq"` and a
`"daq"` descriptor (`file`, `version`, `channels`, `indices`, `encoding`,
`layout`). Existing `meta.json` keys used by CSV remain present for tools that
read common session metadata.

### Format selection

- Ribbon **Format** selector: `CSV (beta)` or `.daq (binary)`; persisted in
  `config.json` as `capture_format`.
- CLI: `daq capture --format csv` (default) or `daq capture --format daq`.
- Programmatic: `make_sink("daq", root)` / `Session(capture_format="daq")`.
- Unsupported format names are rejected with a clear error instead of silently
  writing another format.

### `.daq` viewer loading

The viewer indexes `.daq` records on open (`offset`, time, frame count, flags)
without reading sample payloads, then loads only the requested time window
(minus/plus one block boundary) into numpy arrays. This keeps long logs
navigable with **Start / Window / Prev / Next / Fit** instead of forcing the
whole file into memory. CSV captures are loaded fully and filtered by the same
range controls.

## Limitations (current beta)

- The viewer applies the saved linear per-channel calculation (scale, offset,
  unit, decimals) and offers a Raw counts toggle; non-linear temperature/VREF
  special processing and live scaling editing are not in the offline window yet.
- The viewer is read-only: no event editing, export/convert or database
  ingestion yet.
- CSV loading is whole-file; use `.daq` for long sessions.
- Triggered captures are single-board host-side captures; multi-board triggered
  capture remains future work with the shared clock.
