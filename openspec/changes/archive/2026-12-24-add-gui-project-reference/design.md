# Design

## Shared core module

Add `host/stm32spectrum/spectrum_project.py` using only the standard library
(`json`, `dataclasses`, `datetime`, `math`, `pathlib`) so core validation has no
Qt dependency.

- Schema constants:
  - project file: `"schema": "stm32-spectrum-project"`, `"version": 1`
  - reference capture: `"schema": "stm32-spectrum-reference"`, `"version": 1`
- Suggested extensions/filters: `*.spectrum-project.json` and
  `*.spectrum-ref.json` (JSON files are accepted).
- Provide dataclasses/serializers/validators for:
  - `ProjectSettings` (or validated dict model) with GUI kind `"spectrum"` or
    `"spectrum_hf"`;
  - `ReferenceCapture` with frame metadata and magnitude/phase arrays.
- Validation errors raise a dedicated `ProjectFileError` / `ValueError` subclass
  with clear messages. Missing/unsupported schema/version, wrong GUI kind,
  invalid enum values, non-finite numbers and out-of-range bins are rejected.
  Unknown extra JSON keys are ignored for forward compatibility; missing
  optional sections fall back to defaults only where safe.
- Reference arrays must have exact `bins` length, integer magnitude codes
  `0..65535`, and optional phase codes `-18000..18000`.

## Project file contents

Common top-level fields: `schema`, `version`, `gui`, `saved_at` (UTC ISO), and
`app_version`.

Production GUI (`gui="spectrum"`) settings:

- `connection.board`
- `channel_names`: `{"ch0", "ch1", "ref0", "ref1"}` custom display names
  (defaults `CH0`, `CH1`, `Ref CH0`, `Ref CH1`; optional for older files)
- `waterfall`: `history_seconds` (1–86400) and `timestamps`/`colormap`/
  `color_legend` settings (optional defaults for older files)
- `analyzer`: `rate`, `fft_size`, `window`, `avg`, `fps`
- `display`: `amp_scale` (`dBFS`/`dBc`), `log_frequency`, `legend`, `cursor`,
  `ch0_visible`, `ch1_visible`, `diff`, `ratio`, `phase`, `waterfall_channel`
  (`CH0`/`CH1`), `freq_start_khz`, `freq_stop_khz`
- `traces`: `channel` (`CH0`/`CH1`), `max_enabled`, `min_enabled`,
  `avg_enabled`, `avg_frames`
- `markers`: list of `{"bin": int, "channel": 0|1|"ref0"|"ref1"}` (limit 8;
  live-channel bins bounded by FFT size, reference bins by the loaded capture)
- `views`: `spectrum`, `waterfall`, `marker_table`, `marker_click_add`,
  `controls_visible`, `marker_channel` (`ch0`/`ch1`/`ref0`/`ref1`, default
  `ch0`)

HF GUI (`gui="spectrum_hf"`) settings:

- `connection.board`
- `channel_names`: `{"ch0", "ref0"}` custom display names (defaults `CH0`,
  `Ref CH0`; optional for older files)
- `waterfall`: same optional settings section as production
- `analyzer`: `profile` (HF profile id), `mode`, `clock`, `rate`, `res`,
  `fft_size`, `window`, `avg`, `fps`
- `display`: `amp_scale`, `log_frequency`, `legend`, `cursor`, `ch0_live`,
  `freq_start_khz`, `freq_stop_khz`
- `traces`: `max_enabled`, `min_enabled`, `avg_enabled`, `avg_frames`
- `markers`: list of `{"bin": int, "channel": 0|"ref0"}` (limit 8)
- `views`: `spectrum`, `waterfall`, `marker_table`, `marker_click_add`,
  `controls_visible`, `marker_channel` (`ch0`/`ref0`, default `ch0`)

Project loading never stores live frame/waterfall/trace history; loading clears
live trace accumulators, waterfall history and cursor state, restores saved
marker annotations, and re-applies analyzer/profile settings when a board is
connected. If the loaded board address differs from the active connected board,
only the address field is restored (the operator chooses when to reconnect).

## Reference capture contents

`ReferenceCapture` JSON stores:

- `schema`, `version`, `saved_at`, `app_version`, `source_gui`
- frame metadata: `sample_rate_hz`, `fft_size`, `bins`, `window`, `avg`,
  `frame_seq`
- `mag_ch0`: list of uint16 dBFS codes (`(dBFS + 120) * 256`)
- `mag_ch1`: optional list for production captures
- `phase_centideg`: optional list of int16 phase codes
- `label` optional display label (defaults to filename stem)

Reference magnitude values are decoded using the same dBFS formula as live
frames. Display uses the reference's own bin spacing
(`k * sample_rate_hz / fft_size`) so captures with different rates/FFTs still
render on a frequency axis. On the log axis, bin 0 is omitted. In `dBc` mode
each displayed reference channel is normalized to its own peak, matching live
channel normalization. Phase is preserved in the file for future use/export but
is not required to draw the magnitude overlay.

## GUI integration

Both GUIs:

- File menu additions: `Save Project...`, `Load Project...`,
  `Save Reference Capture...`, `Load Reference Capture...`,
  `Clear Reference`, plus existing Export CSV / Screenshot / Exit.
- Display panel: `Reference` checkbox (default unchecked; enabled/visible only
  when a reference is loaded or always visible and disabled until loaded).
- Reference curves: dashed overlay traces added to the spectrum PlotWidget,
  drawn independently of the live-frame curves; production can show CH0 and
  CH1 reference curves, HF shows CH0 only. Reference visibility is independent
  of live CH0/CH1 visibility and `CH0 live`.
- Reference curves update on load, clear, log-axis/amp-scale changes,
  frequency-range changes and frame-axis changes; live frame updates also
  redraw them.
- Save Reference can be used only when a current frame exists (`No spectrum
  frame to save` status error otherwise). Loading a corrupt/incompatible file
  shows an error in the status bar and preserves the existing reference and
  stream.
- Project load must block widget signals while restoring controls, set HF
  profile first to refresh dynamic frequency limits, then restore range, apply
  once to the board (stop/restart if streaming), and restore markers. Errors
  must not leave streaming stopped.
- Project save/load dialogs report success/failure in the status label and do
  not break active streaming. If the project board differs from the active
  client board, restore the field but keep the active connection/stream intact
  and surface a status hint.
- Setup > Rename Channels opens a dialog for the GUI's channel display names
  (`ch0`/`ch1`/`ref0`/`ref1` in production, `ch0`/`ref0` in HF). Applying names
  updates checkboxes, legend labels, peak/cursor readouts, marker table/labels
  and the marker-channel combo; project load restores names and Default resets
  defaults.
- Markers group has a **Marker channel** combo (live and reference channels).
  Peak marker and click-to-add use the selected channel; reference markers read
  from `ReferenceCapture` with its own rate/FFT/bin indexing and M1-relative
  delta math including live-vs-reference comparisons. Markers on reference
  channels are stored as `"ref0"`/`"ref1"` in project files; placeholder
  `-120 dBFS` readings are shown until a reference is loaded.
- Top toolbar adds quick-access buttons after the existing Connect/Stop/
  Default/Auto controls: **Peak marker**, channel display toggles (CH0/CH1/Ref
  in production; CH0/Ref in HF), view toggles (Spectrum/Waterfall/Markers, plus
  Phase in production) and **Max hold / Min hold** toggles. Checkable buttons
  are two-way synchronized with the corresponding panel checkboxes, reflect
  custom channel names, respect the reference-enabled state, and are refreshed
  after project load and Default reset.
- Add `host/stm32spectrum/spectrum_waterfall.py` (stdlib-only) with a bounded
  `WaterfallHistory` (uint16 dBFS codes per row, timestamps, configurable
  history seconds, adaptive row decimation while preserving newest timestamp),
  gzip-JSON waterfall log save/load with schema/version/GUI-kind validation,
  and 256-entry colour-map LUTs (turbo/viridis/plasma/inferno/jet/grayscale).
- Waterfall UI: History spin (1–86400 s), Timestamps checkbox (absolute
  wall-clock labels vs relative seconds via custom axis), Colors combo, Color
  legend checkbox plus Save/Load/Clear buttons and File menu actions. Production
  stores CH0/CH1 rows in history; HF stores CH0 only. Waterfall settings persist
  in project files (`waterfall` section). Custom legend widget draws the dBFS
  gradient; Waterfall view/legend visibility toggles control display.

## Tests and documentation

- Core tests for project/reference JSON round trip, schema/version/GUI-kind
  rejection, bounds checks, corrupt JSON, marker limits and optional fields.
- Offscreen production GUI tests: save/load full settings and markers, board
  configure/restart when connected, invalid/incompatible files leave state
  unchanged, save/load reference curves and toggles, no-frame error, log/dBc
  handling, channel rename and live-vs-reference marker comparisons.
- Offscreen HF GUI tests: profile/queue/range restoration with dynamic Nyquist
  limits, single-channel project kind, CH0-only reference overlay, CH0 live
  independence, error handling, custom names and reference-marker comparison.
- Update `README.md`, `host/README.md`, `CHANGELOG.md`, `RELEASE_NOTES.md` and
  OpenSpec specs; no CLI or firmware changes required.

## Out of scope

- Raw time-domain capture or firmware-side persistence.
- Persisting live waterfall/trace history inside project files.
- Reference phase plot overlay (magnitude reference overlay and marker
  comparison only).
- New CLI commands.
