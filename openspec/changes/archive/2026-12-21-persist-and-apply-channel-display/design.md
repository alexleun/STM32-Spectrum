# Design

## Context

`AppConfig.channel_names` maps canonical names to aliases; `channel_formats`
maps canonical names to linear override dicts. `MainWindow` applies them to live
widgets and keeps `_overrides`, while `Session._build_meta` previously emitted
only the board descriptor fields.

## Decisions

- Add `Session.set_channel_display(channel_names, channel_formats)`; MainWindow
  calls it on connect and whenever a rename or scaling edit changes config
  (`_sync_session_channel_display`). Since the trigger engine and console share
  the same Session, normal, console and triggered captures all use it.
- `Session._build_meta` writes per-channel additive fields:
  `display_name` (alias or canonical), `format` (effective `ChannelFormat`:
  user override or `units.default_format(desc.scale_uv, desc.unit)`), and
  `format_source` (`override`/`default`). Existing `name`, `unit`, `scale_uv`,
  `logged`, CSV columns, `.daq` payloads and raw counts stay unchanged.
- Viewer `CaptureDocument` builds `display_names` and `formats` from metadata,
  falling back to canonical names and descriptor defaults for older captures.
  Curves/table/cursor use display names and `ChannelFormat.text()`/linear
  conversion by default. A **Raw counts** checkbox switches plot y values,
  units and cursor values back to raw counts. Left y label shows the common
  unit, `value (mixed units)`, or `counts`.
- Non-linear TEMP/VREF special processing remains live-only; a saved linear
  override on any channel (including TEMP) is honored by the viewer.

## Non-Goals

- Do not alter CSV headers/values or `.daq` binary sample encoding.
- No new scaling editor in the viewer and no non-linear formula editor.
