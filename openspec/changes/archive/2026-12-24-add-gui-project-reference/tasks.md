# Tasks

## 1. Shared core project/reference module

- [x] 1.1 Add `host/stm32spectrum/spectrum_project.py` with versioned project and reference-capture schemas, dataclasses/serializers, strict validation and clear errors.
- [x] 1.2 Implement project save/load helpers and reference capture save/load helpers (JSON, stdlib-only) including production vs HF GUI-kind validation and optional phase/marker bounds.
- [x] 1.3 Add pure-Python tests for round-trip serialization, malformed/incompatible files, version/schema checks, bounds and marker limits.

## 2. Production GUI project and reference support

- [x] 2.1 Add Save Project / Load Project menu actions and full settings collection/restoration (connection, analyzer, display/range, traces, markers, views) with signal-safe apply and board stop/configure/restart behavior.
- [x] 2.2 Add Save Reference Capture / Load Reference Capture / Clear Reference actions and Reference visibility checkbox; draw dashed CH0/CH1 reference curves using saved metadata/bin spacing with dBFS/dBc and log-axis handling.
- [x] 2.3 Ensure errors leave current state/stream intact; status messages and no-frame save behavior are visible; project load clears live trace/waterfall history and restores marker annotations.

## 3. HF GUI project and reference support

- [x] 3.1 Add HF project save/load with profile/mode/clock/rate/resolution/analyzer/display/trace/view settings and markers; refresh dynamic Nyquist limits and apply profile/analyzer once to connected HF boards.
- [x] 3.2 Add HF reference capture save/load/clear and Reference checkbox with CH0-only dashed overlay independent of `CH0 live`.
- [x] 3.3 Handle wrong-GUI/invalid project files and corrupt reference files with visible errors and no stream disruption.

## 4. Tests, docs and verification

- [x] 4.1 Add offscreen production GUI tests for project round trip, connected-board configure/restart, invalid/wrong-kind errors, reference overlay/toggle/clear and dBc/log handling.
- [x] 4.2 Add offscreen HF GUI tests for profile/range restoration, CH0 project/reference round trip, `CH0 live` independence and error paths.
- [x] 4.3 Update README/host README/CHANGELOG/RELEASE_NOTES and OpenSpec specs; run host tests and OpenSpec strict validation.

## 5. Channel rename and reference markers

- [x] 5.1 Add Setup > Rename Channels dialog and custom channel names for live/reference channels, persisted in project files and applied to checkboxes, legends, readouts and marker labels/table.
- [x] 5.2 Add Marker channel selector (live and reference channels), reference-marker readings using capture metadata/bin spacing, peak/click reference marker support and M1-relative live-vs-reference comparisons.
- [x] 5.3 Update project schema validation defaults for channel names and marker_channel while preserving compatibility with older v1 project files.
- [x] 5.4 Add core/GUI tests and update docs for channel renaming and reference markers.

## 6. Quick-access toolbar buttons

- [x] 6.1 Add checkable toolbar buttons for channel display (CH0/CH1/Ref production; CH0/Ref HF), view enable/disable (Spectrum/Waterfall/Markers/Phase where applicable) and Max/Min hold enable/disable, synchronized two-way with panel checkboxes.
- [x] 6.2 Add toolbar Peak marker button using the selected marker channel, custom channel-name text updates, reference enable/disable sync, and project-load/default refresh.
- [x] 6.3 Add GUI tests for toolbar synchronization/actions and update docs/specs.

## 7. Waterfall history, timestamps, logging and colour

- [x] 7.1 Add stdlib waterfall core (`spectrum_waterfall.py`): bounded timestamped history with trim/adaptive decimation, CH0/CH1 or CH0 rows, gzip-JSON save/load validation, and colour-map LUTs.
- [x] 7.2 Add Waterfall UI controls for history time, timestamps, colour map selection, colour legend toggle and Save/Load/Clear buttons/menu actions in both GUIs.
- [x] 7.3 Render timestamped waterfall axis, colourful lookup table, custom dBFS colour legend, channel-switch history display and persisted waterfall project settings.
- [x] 7.4 Add core/GUI tests for history trimming/decimation, colour maps/legend, timestamps, save/load/error handling and project persistence; update docs/specs.
