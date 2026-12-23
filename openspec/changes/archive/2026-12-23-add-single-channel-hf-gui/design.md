# Design

## Firmware HF variant

- Add a dedicated build flag/target, e.g. `SPECTRUM_HF_SINGLE=1` exposed as
  `build.cmd -Hf` / `flash.cmd -Hf`, or a separate `STM32_Spectrum_HF` target.
  It reuses the validated trial single-channel acquisition code:
  - `ADC_TRIPLEMODE_INTERL`, DMA access mode 2, CH0 = PA3/IN3 on ADC1/2/3;
  - clock profiles: default `SYSCLK 216 MHz` / `ADC 27 MHz` → 5.4 MSPS
    aggregate; experimental `SYSCLK 144 MHz` / `ADC 36 MHz` → 7.2 MSPS;
  - dual-interleaved fallback: ADC1+2 same channel, 3.6/4.8 MSPS;
  - on-board mono FFT/decimation: `channels=1 frames=512` raw layout;
    spectrum builds one CH0 FFT and mirrors CH0→CH1/phase 0 so the existing
    v9 host chunk format remains usable; HF GUI treats CH0 as authoritative.
- HF firmware boot defaults: single-channel triple interleaved, 5.4 MSPS,
  `FORMAT SPECTRUM`, FFT 1024, fps 15, raw still selectable via `FORMAT RAW`
  (useful for capture/bench tools). Existing `STM32_Spectrum` build keeps its
  100 kSPS RAW dual-channel boot defaults.
- Commands (idle-only, available in HF/trial build):
  `ADCMODE triple_interl|dual_interl`, `CLOCK 216|144`, `RES 12|10|8`,
  `RATE <hz>`, `FORMAT RAW|SPECTRUM`, `FFT`, `WINDOW`, `AVG`, `FPS`.
  `HELLO`/`STATUS` expose `trial=1 mode=... clk=... adc_clk=... res=...`
  fields as already implemented in trial build.
- 7.2 MSPS/144 MHz is explicitly labeled experimental because measured
  cooperative-loop CPU drops (7k blocks / 2 s); 5.4 MSPS/216 MHz is the
  recommended maximum SPS profile (negligible drops with FFT 1024).

## HF GUI clone

Existing GUI files stay unchanged; add cloned/adapted files:
- `host/stm32spectrum/gui/spectrum_hf_window.py` — single-channel HF window
  cloned from `spectrum_window.py`:
  - remove CH1 checkbox/curve, CH1 waterfall option, diff/ratio checkboxes,
    phase plot/check, CH1 marker channel selector; force trace/waterfall/marker
    channel to CH0;
  - HF control group: Profile combo (`5.4 MSPS (max, 27 MHz ADC)`,
    `3.6 MSPS (dual interl, 27 MHz)`, `4.8 MSPS (dual interl, 36 MHz)`,
    `7.2 MSPS (experimental, 36 MHz)`), FFT (1024 default + 2048/4096),
    Window, Avg, FPS, ADC resolution (12/10/8), Apply;
  - configure sequence: stop → `ADCMODE ...` → `CLOCK ...` → `RES ...` →
    `RATE ...` → `FORMAT SPECTRUM` → `FFT/WINDOW/AVG/FPS` → start; refuses
    clearly if board firmware lacks HF/trial commands;
  - frequency Start/Stop in kHz up to current Nyquist (2700 kHz at 5.4 MSPS,
    3600 kHz at 7.2 MSPS, 1800 kHz at 3.6 MSPS) with dynamic limits and
    Full span; plot/waterfall/markers all use this range;
  - keep existing fixed marker kHz table, in-plot marker label anchoring,
    range-limited Peak Marker, cursor crosshair, Default/Auto, view toggles,
    CSV/PNG export, menus/toolbar/dock, PID lock;
  - CSV export for CH0-only: frequency_hz, ch0_dbfs plus trace columns and
    metadata (retain existing columns for compatibility where applicable);
  - status/peak/readouts show single CH0 and HF profile/clock/adc/rate.
- `host/stm32spectrum/gui/spectrum_hf_app.py` — app launcher/wrapper modeled
  on `spectrum_app.py` with the same `--board`, `--port`, `--data-port`,
  `--smoke`, `--no-connect` options and PID lock.
- CLI: add `stm32-spectrum hf` (lazy Qt import only for `spectrum`/`hf`),
  default board remains `192.168.1.60`; operators pass `--board 192.168.1.61`
  for the trial board.
- Packaging: add HF entry/spec/icon target for `STM32-Spectrum-HF.exe` and
  include it in the portable release ZIP; keep existing `STM32-Spectrum.exe`
  and CLI behavior unchanged.

## Compatibility and tests

- No wire protocol version bump: v9 chunks remain CH0/CH1 planar with phase;
  HF mono firmware mirrors CH0 and zeroes phase, HF GUI hides CH1; existing
  GUI/tools continue to decode conventional dual frames.
- Offscreen pytest additions: HF profile apply command order; single-channel
  widget absence (no CH1/phase/diff/ratio); frequency range up to 2700 kHz and
  dynamic limits per profile; marker kHz/range/anchor; CSV/PNG export; PID
  lock; CLI `hf` dispatch; firmware HF build compile check and live 5.4 MSPS
  spectrum smoke on trial board `.61` when available.

## Risks / limits

- 7.2 MSPS profile may drop at FFT 4096/large frame rates due proven CPU/loop
  limit; label as experimental, default to 5.4 MSPS/FFT 1024.
- Interleave spur/ENOB/ordering with known high-frequency signal still pending
  external signal wiring from the trial; HF GUI can be used for that follow-up.
- Keeping a cloned GUI adds maintenance overhead; isolate shared behavior or
  document differences clearly and keep existing production GUI untouched.
