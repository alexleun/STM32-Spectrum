# Tasks

## 1. Firmware on-board FFT and protocol v8

- [x] 1.1 Add `App/Inc/spectrum_analysis.h` and `App/Src/spectrum_analysis.c` with config (format raw/spectrum, FFT 1024/2048/4096, Hann/Blackman-Harris/flat-top, avg 1-64, fps 1-50), DC removal, windowing, radix-2 float FFT, dBFS scaling/encoding, exponential averaging and frame metadata; link `libm`; verify build and RAM/FLASH table within limits. (Incremental service state machine keeps App_Loop bounded: 0 drops at 1 MSPS; RAM 213,712 B, FLASH 79,648 B.)
- [x] 1.2 Integrate analysis into `App/Src/app.c` (feed blocks in spectrum format, service analyzer per pass, send v8 frames via `Net_SendSpectrumFrame`, keep raw v7 `Net_SendBlock` selectable), add v8 chunk sender and control commands `FORMAT/FFT/WINDOW/AVG/FPS` plus `STATUS`/`HELLO` fields in `net_udp.c`/`net_udp.h`, and matching serial CLI commands in `ui.c`; verify build and command replies on hardware.

## 2. Host protocol, client and tests

- [x] 2.1 Extend `host/stm32daq/protocol.py` for v8 chunk validation/build/parse and DeviceInfo analysis fields; add `host/stm32daq/spectrum_client.py` with chunk reassembly, counters and config/start/stop commands; add v8 fixture and unit tests for decode/reject/reassembly.
- [x] 2.2 Update existing tools (`spectrum_check.py`, `udp_receiver.py`) to tolerate/select raw format and HELLO proto 7/8 as needed; verify raw v7 regression tools still pass. (Both auto-switch proto=8 to STOP + FORMAT RAW; `udp_receiver` lost-seq off-by-one fixed.)

## 3. PySide6 desktop spectrum GUI

- [x] 3.1 Implement `host/stm32daq/gui/spectrum_window.py` and `spectrum_app.py`: PySide6 window with connection/analyzer controls, dual-channel spectrum plot (linear/log frequency, dBFS/dBc, span/zoom), peak/THD/cursor readouts, waterfall with CH0/CH1 selection, status/error area, PID lock and clean close; add `daq spectrum` CLI entry and offscreen smoke.
- [x] 3.2 Add offscreen tests for GUI construction, synthetic spectrum frame update, peak/THD math, control validation/apply, waterfall update and lock refusal; run full host pytest. (253 passed.)

## 4. Docs, bench verification and archive

- [x] 4.1 Update README/AGENTS/docs (protocol v8, analyzer commands, spectrum GUI usage, FFT/update/format notes, defaults) and OpenSpec specs; verify `openspec validate --specs --strict`.
- [x] 4.2 Flash final firmware; verify on-board FFT with PA4 5 kHz and 31.25 kHz tones at 100 kSPS and 1 MSPS: expected peak bin/frequency ±1 bin, dBFS ±0.5 dB, dual-channel match, 0 board drops; verify raw `FORMAT RAW` v7 capture regression and GUI live/offscreen smoke; record evidence. (5 kHz @100k: bin 205 / 4999.66 Hz / -1.07 dBFS vs -1.12 expected; 31.25 kHz @100k and 1M: 31250.00 Hz / -1.13..-1.14 dBFS; 1024 flat-top @1M: -1.13 dBFS; Blackman-Harris avg 8: -1.17 dBFS; all CH0=CH1 bins/levels, 0 drops/invalid/lost. Raw regression PASS with skew +0.0003 us. GUI offscreen live smoke PASS. Serial CLI PASS. FPS 12.11/14.31.)
- [x] 4.3 Archive change with synced specs; leave board in default RAW or chosen state documented, clean build artifacts, no commit/push. (Board left RAW, 100 kSPS, 4096 Hann avg 4 fps 15, SIG off; uncommitted as requested.)
