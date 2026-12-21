# Design

## Context

Recorder uses a sink protocol (`CsvSink`) behind a writer thread; Session builds
common metadata and triggers call `write_range` for pre/post slices. The host
GUI has a Format combo (previously CSV only) and a capture viewer was absent.

## `.daq` file format

Session folder keeps `meta.json` and `events.log`; data lives in `data.daq`:
- file header `STMDAQF1` magic, version 1, header length, flags;
- record header: type u8 + payload length u32;
- type 1 block: 36-byte descriptor (time_s, sequence, timestamp_ms, rate,
  sync_tick, first_frame, frame_count, block_frames, source_channels,
  logged_channels, flags) then frame-major little-endian u16 logged analog
  values, plus one u16 DIO word per frame when the DIO flag is set;
- type 2 event: time_s f64 + UTF-8 text;
- type 3 anchor: t0_board_ms u64 + started_at f64.
`DaqFileWriter` writes records; `scan_daq` builds a lightweight index (offsets,
times, frame counts, flags, events, anchor) without reading sample payloads;
`iter_block_payloads`/`decode_block_frames` read/decode slices. Truncated tail
records are ignored on read, preserving crash tolerance. `DaqSink` uses the
same folder/metadata/event conventions as `CsvSink` and adds `format: daq` plus
a `daq` descriptor to `meta.json`.

## Viewer

`CaptureDocument` in `gui/viewer.py` resolves a folder or data file, loads
`meta.json`/events and provides `load_range(start_s, end_s)` for both formats.
`.daq` uses the index + block payload reader and numpy `frombuffer`; CSV loads
rows into arrays once and filters by time. `ViewerWindow` builds a `QTableWidget`
channel list, event list, a `pg.PlotWidget` with the shared `WallClockAxis`,
range controls and cursor readout. `.daq` is windowed by default (10 s or full
short capture) with Fit/Prev/Next controls. Viewer launch paths: `daq view`,
`daq-viewer` console script, `STM32-DAQ-Viewer.exe` PyInstaller spec, and a
lazy `ViewerWindow` opened from the main window File menu. No UDP lock is used.

## Non-Goals

- No firmware/protocol/CSV column/meta compatibility break.
- No database/Parquet/SQLite export yet; no viewer editing/export.
