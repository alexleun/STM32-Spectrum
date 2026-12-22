# Design

## Export and magnitude comparison (host-only)

- Add a small toolbar/menu or buttons `Export CSV`, `Save PNG`, and toggles
  `CH1-CH0`, `CH1/CH0` in `SpectrumWindow`.
- Keep pure plotting/export helpers testable without Qt dialogs:
  - `build_export_csv(frame, diff_db, ratio_db, phase_deg)` returns text with
    a metadata comment/header (`sample_rate_hz`, `fft_size`, `window`, `avg`,
    `frame_seq`) and columns `frequency_hz,ch0_dbfs,ch1_dbfs,ch1_minus_ch0_db,
    ch1_over_ch0_db,phase_deg` (phase empty/NaN-free marker when absent).
  - `export_csv(path)` writes the latest frame; `save_screenshot(path)` uses
    the window/plot grab; UI actions use `QFileDialog` and call these methods.
  - Errors update `status_label` without stopping streaming.
- Magnitude traces: compute from decoded dBFS arrays:
  - difference: `ch1_db - ch0_db` (dB)
  - ratio: `ch1_db - ch0_db` is also ratio in dB; to avoid duplicate semantic,
    present `CH1-CH0` as signed dB difference and `CH1/CH0` as dB ratio
    (same numeric difference in dB, labelled/exported separately? Use ratio
    as linear factor? Better: difference in dB and ratio as linear magnitude
    factor? Spec says ratio in dB; numeric same; still offer two labels?
    Define `ch1_minus_ch0_db` and `ch1_over_ch0_db`; UI can show one selectable
    "Math" trace to avoid clutter, with both columns exported.)
  - Hide/disable math trace when selected; cursor readout shows value.
- Export uses current plotted frame magnitudes (not smoothed pixels).

## Phase-difference protocol v9

Current v8 chunk payload (16 B header + planar magnitudes) has no phase. Add v9
chunks:

- Header: same 32-byte DAQ1 header, `version=9`, `channels=2`,
  `frames=total_bins`, `sample_rate_hz`, `payload_bytes`, CRC-16, `sync_tick`.
- Spectrum metadata: same 16-byte `<HHHHHHI` (`bin_start, bin_count,
  total_bins, fft_size, window, avg, frame_seq`).
- Payload: `bin_count` CH0 uint16 magnitudes, `bin_count` CH1 uint16
  magnitudes, then `bin_count` int16 phase difference values.
  - `bin_count <= 192` so `payload_bytes = 16 + 6*bin_count <= 1168` and the
    datagram is `<= 1200` bytes (fits Ethernet MTU with headroom).
  - 4096 FFT (2049 bins): 11 chunks (10 × 192 + 129 bins).
  - Phase is `arg(X1 * conj(X0))` (CH1 minus CH0) in degrees in (-180, +180],
    encoded as int16 centidegrees `round(deg * 100)`, clamped
    `[-18000, +18000]`. Host decodes `centideg / 100.0`.
  - All bins carry phase; GUI hides/greys phase where either magnitude is below
    a configurable floor (default -100 dBFS) to avoid noise-angle clutter.
- Stored phase difference corresponds to the FFT window's complex bins; with
  averaging enabled, phase is computed from the current window (magnitude
  averaging stays as in v8) and documented as instantaneous phase.
- `HELLO` reports `proto=9` in `FORMAT SPECTRUM`; raw remains `proto=7`.
  Host protocol accepts v7/v8/v9; v8 remains supported for regression and
  older firmware. `SpectrumFrame` gains `phase_centideg: tuple[int, ...] | None`
  (`None` for v8). `SpectrumReassembler` validates chunk shape/size; chunk
  count and loss counters behave as before. `SpectrumClient` reports
  phase-capable frames without breaking v8.
- Firmware implementation: during channel-0 magnitude conversion save the
  complex bins into `s_ch0_re[SA_BINS_MAX]` / `s_ch0_im[SA_BINS_MAX]` (~16 KiB);
  during channel-1 conversion compute cross-phase with `atan2f`, store int16
  phase in `SpectrumFrame` (~4 KiB) and encode v9 chunks in
  `Net_SendSpectrumFrame` (chunk size 192 for v9). Current RAM is 213,712 B;
  estimated ~234 KiB of 320 KiB after additions, verify build headroom and
  CPU slices remain bounded at 1 MSPS.

## GUI phase view and tests

- Add a `Phase CH1-CH0` `PlotWidget` in the vertical splitter (or a tab) with
  y range -180..180°, same x frequency/span/log behavior as magnitude plot.
  Phase curve visible only when `frame.phase_centideg is not None`; otherwise
  hide/placeholder "Phase data not available (v8 stream)".
- Cursor readout includes phase when available; peak readout may show phase at
  peak bin.
- Offscreen tests:
  - protocol v9 round-trip/rejections (bad phase payload/length/CRC)
  - reassembler with phase and mixed v8/v9
  - GUI export CSV content/PNG creation with tmp path; magnitude trace update
  - synthetic frame with 90° phase shows ~90° phase plot/cursor; v8 frame
    hides phase view without error
  - loopback fake board optionally emits v9 to verify client/client stats.
- Bench verification: common PA4 tone gives phase near 0° across CH0/CH1 at
  100 kSPS/1 MSPS; external split signal with RC delay verifies nonzero phase;
  0 board drops and packet loss.

## Risks / Trade-offs

- `atan2f`/CH0 complex storage slightly increases RAM and CPU per frame; keep
  magnitude conversion incremental chunks (e.g. 128 bins) and verify 1 MSPS
  0-drop behavior.
- v9 is optional; export/magnitude features can ship independently on v8.
- Phase is sensitive to channel gain/phase mismatch and analog front end;
  document as measured CH1-CH0 phase and verify with M5 front end when present.
- Screenshot depends on Qt grab in offscreen tests; fallback save plot image
  via `pyqtgraph.exporters` if needed.
