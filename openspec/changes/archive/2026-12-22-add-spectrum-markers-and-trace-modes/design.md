# Design

## Trace/marker math (`spectrum_traces.py`, stdlib only)

- `code_to_db` / decode: `dBFS = max(-120, code/256 - 120)`.
- `marker_reading(mags, rate, fft, bin)`:
  - clamp bin; use y0/y1/y2 dBFS values around bin (edge uses same value);
  - parabolic interpolation `delta = 0.5*(y0-y2)/(y0-2y1+y2)` clamped |delta|≤0.5;
  - frequency `(bin+delta)*rate/fft`; dBFS `y1 - 0.25*(y0-y2)*delta`;
  - markers are numbered M1..M8; each marker stores `{bin, channel}` so markers
    can belong to CH0 or CH1.
- `marker_delta(ref, target)` returns Δfreq and ΔdB from calibrated readings;
  dBFS/dBc display offset cancels.
- `TraceAccumulator(avg_frames=16, bins=2049)`:
  - per-bin `max_hold`, `min_hold` arrays in dBFS;
  - linear-power average over rolling last `avg_frames` frames:
    `power = 10**(dB/10)`, keep sum + deque of per-frame power arrays, average
    power then `10*log10(mean_power)` floor -120 dBFS;
  - `set_avg_frames` trims/recomputes; `reset()` clears holds/average/count.
  - GUI keeps one accumulator per channel (CH0/CH1), pushed on every frame.

## GUI changes (`SpectrumWindow`)

- New second control row:
  - Trace/Marker channel combo CH0/CH1
  - `Max hold`, `Min hold`, `Avg trace` checkboxes
  - `Avg frames` spin 1–256 (default 16)
  - `Clear traces`, `Peak marker`, `Click to add marker`, `Clear markers`
- New overlay curves on the spectrum plot: max hold (red), min hold (blue),
  avg trace (yellow), all using same x-axis/log handling as CH0/CH1.
- Marker graphics: vertical dashed InfiniteLine + TextItem label per marker
  (`M1 CH0 5.005kHz -6.00dB`); marker table with columns Marker, Ch, Freq (Hz),
  dBFS, dFreq (Hz), d dB. Reference = M1; delta columns shown for M2..M8.
- Peak Marker uses `find_peak_bin` on the selected trace channel (excludes DC).
- Click-to-add marker mode maps click scene x to nearest frequency/bin on the
  selected channel; capped at 8 markers; Clear markers removes items/table.
- Log axis updates marker x positions using log10(freq) and slices trace arrays
  like CH curves.
- CSV export:
  - metadata comments include `# trace_channel=CHn` and `# marker M1 ch=...
    freq_hz=... dbfs=...` plus `delta_freq_hz/delta_db` for markers after M1;
  - columns add `max_hold_dbfs,min_hold_dbfs,avg_dbfs` for the selected trace
    channel (blank when no trace data).
- PNG screenshot already captures the rendered plot/table/marker overlays.

## Tests

- `test_spectrum_traces.py`: marker interpolation/delta, peak search ignoring
  DC, max/min hold, linear-power average over rolling window, set_avg_frames,
  reset.
- `test_spectrum_gui.py`: peak marker/click marker/delta table/labels/clear,
  max/min/avg traces update + clear + visibility, avg frames change, CSV
  columns/marker comments; existing export/phase tests updated.
- No firmware/board changes required; live GUI smoke optional using existing v9
  firmware.
