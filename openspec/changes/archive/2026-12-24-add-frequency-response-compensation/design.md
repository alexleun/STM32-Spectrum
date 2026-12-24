# Design

## Shared core: `spectrum_compensation.py`

Standard-library module with versioned response calibration files and pure
math helpers.

### Response calibration file (`*.spectrum-response.json`)

- `schema`: `"stm32-spectrum-response"`, `version`: `1`.
- Metadata: `source_gui` (`spectrum`/`spectrum_hf`), `channel` (`ch0`/`ch1`;
  HF allows `ch0` only), `sample_rate_hz`, `fft_size`, `bins`, `window`, `avg`,
  `saved_at`, `app_version`, `label`.
- `max_hold_dbfs`: list of finite raw max-hold dBFS values, exactly `bins`
  long, bounded to the dBFS code range (`-120..0` dBFS; allow small tolerance if
  future traces carry corrected values? save only raw ≤ 0 dBFS).
- Validation rejects wrong schema/version/GUI/channel, mismatched bins/FFT,
  non-finite values, wrong length and malformed JSON with clear errors.
- Saving always uses raw `TraceAccumulator.max_hold` for the selected live
  trace channel; compensation settings are never baked into calibration files.
  Save with no accumulated frames raises a visible error.

### Compensation settings

Dataclass `CompensationSettings`:

- `enabled` (default `False`)
- `reference_mode`: `"max"` (default), `"fixed"`, `"frequency"`
- `reference_db` (fixed mode, default `0.0`)
- `reference_freq_hz` (frequency mode, default `1_000_000.0`)
- `strength_percent` (`0..100`, default `100`)
- `offset_db` (`-60..60`, default `0`)
- `smoothing_bins` (`0..201`, default `0`)
- `max_boost_db` (`0..120`, default `20`)
- `max_cut_db` (`0..120`, default `20`)

Validation returns canonical values. Project files store these settings and an
optional embedded calibration payload under a new optional `compensation`
section (compatible with older project files when absent).

### Calculation

1. Calibration frequency grid: `f_i = i * cal_rate / cal_fft` for
   `i = 0..cal_bins-1`; DC bin `i=0` is bypassed.
2. Optional smoothing of the raw response using a centered moving average of
   `smoothing_bins` bins (0/1 means no smoothing).
3. Reference level:
   - `max`: maximum smoothed response over positive bins;
   - `fixed`: `reference_db`;
   - `frequency`: smoothed response interpolated at `reference_freq_hz`
     (must lie inside the positive calibrated range).
4. Correction per calibration bin:
   `C_i = clamp(strength/100 * (reference + offset_db - smoothed_i),
   -max_cut_db, +max_boost_db)`, with `C_0 = 0`.
5. Interpolate `C` linearly onto live bin frequencies; live bins outside the
   positive calibration range or at DC get `0` correction.
6. Live corrected level: `corrected_db = raw_db + correction`.

Example: with the saved preview-derived response around -47 dBFS near 0.3 MHz
and -34 dBFS above 0.6 MHz, `reference_mode=max` gives roughly +13 dB boost at
the dip (subject to `max_boost_db` clamp and strength/offset/smoothing).

## GUI integration

Both GUIs:

- File menu: **Save Max Hold...** (also accessible from the Compensation
  panel), **Load Frequency Compensation...**, **Clear Compensation**.
- Add a docked **Compensation** group with:
  - Save Max Hold..., Load..., Clear buttons;
  - Enable compensation checkbox;
  - Reference mode combo (`Max response`, `Fixed level`, `At frequency`) with
    context-enabled fixed dBFS / frequency spin boxes;
  - Strength (%) spin, Offset (dB) spin, Smoothing (bins) spin, Max boost (dB)
    and Max cut (dB) spins;
  - status label showing loaded calibration channel/filename or missing state.
- Changing any parameter recomputes correction immediately for the current
  frame; disabled or missing calibration shows raw data.
- Live rendering helpers compute corrected dB arrays (raw frame codes decoded to
  dB + correction) for:
  - spectrum CH0/CH1 curves (and HF CH0);
  - peak/THD and cursor readouts;
  - live-channel marker readings and M1-relative deltas (reference-channel
    markers remain based on raw reference captures);
  - Max/Min/Average trace displays (accumulators remain raw; correction is
    applied at render/readout time);
  - CSV export values/metadata (include compensation settings; raw frames and
    notebook exports remain unchanged when disabled).
- Raw frames, reference capture files/overlays, saved waterfall logs and the
  saved Max hold calibration remain raw/unmodified. Max hold saves raw
  accumulators even while compensation is enabled, preventing double
  correction.
- Production uses the selected live trace channel's accumulator/file for Save
  Max Hold; HF always uses CH0. Loading a response whose channel is not valid
  for the GUI (production/HF or HF CH1) is rejected.
- Project save/load includes compensation settings and optional embedded
  calibration; loading a project restores enabled state only when calibration
  data is present and valid. Clear resets calibration/disabled state.
- Visible status errors for missing calibration, invalid/wrong-GUI files,
  out-of-range reference frequency, or save without Max hold data; none of these
  alter raw captured data or stream state.

## Tests and documentation

- Core tests: response file round trip/validation, smoothing, all reference
  modes, strength/offset/clamps, interpolation across differing FFT/rate, DC
  bypass, out-of-range zero correction, invalid settings/reference.
- Offscreen production GUI tests: Save Max Hold from CH0/CH1, no-data error,
  load calibration, live setting changes/clamping, enable/disable, marker and
  cursor/peak corrected values, raw traces/waterfall untouched, project
  save/load with embedded calibration, corrupt/wrong-GUI errors.
- Offscreen HF GUI tests: CH0 max-hold save/load, adjustable calculation,
  corrected HF spectrum/traces/markers/CSV, error paths.
- Update `README.md`, `host/README.md`, `CHANGELOG.md`, `RELEASE_NOTES.md` and
  OpenSpec specs; no CLI or firmware changes.

## Out of scope

- Firmware/ADC/AFE hardware changes.
- Absolute calibration against a physical reference generator/spectrum
  analyzer.
- Applying compensation to saved reference captures, waterfall log files or
  historical waterfall rows.
- New CLI commands.
