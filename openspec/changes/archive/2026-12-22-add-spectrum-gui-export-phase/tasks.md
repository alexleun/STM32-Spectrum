# Tasks

## 1. Export and magnitude comparison (host-only, can ship first)

- [x] 1.1 Add CSV export helper (`frequency_hz`, `ch0_dbfs`, `ch1_dbfs`, `ch1_minus_ch0_db`, `ch1_over_ch0_db`, `phase_deg`, metadata) and PNG screenshot save to `SpectrumWindow`; add Export CSV / Save PNG UI actions with error handling.
- [x] 1.2 Add optional CH1-CH0 difference and CH1/CH0 magnitude math traces with toggles and cursor readout; include both columns in CSV.
- [x] 1.3 Add offscreen tests for CSV content, screenshot file creation, magnitude traces and export error handling; run host tests.

## 2. Protocol v9 and firmware phase stream

- [x] 2.1 Extend host `protocol.py` for v9 headers/chunks (192-bin chunks, planar CH0/CH1 uint16 magnitudes + int16 centidegree phase, v9 shape/CRC validation), keep v7/v8 parsing; extend `spectrum_client.py` reassembly/`SpectrumFrame` with optional phase; add fixtures/tests (`v9_packet_1200.bin`, v9 round-trip/reassembly/client loopback).
- [x] 2.2 Extend firmware `spectrum_analysis.c/h` to retain CH0 complex bins, compute CH1-CH0 cross-phase with `atan2f` during channel-1 magnitude conversion, store int16 centidegrees in `SpectrumFrame`, and send v9 chunks (192 bins) via `net_udp.c`; update `HELLO` proto=9 and verify build RAM/FLASH headroom (RAM 234,336 B / 71.51%, FLASH 80,656 B / 7.69%).
- [x] 2.3 Bench-verify v9 at 100 kSPS and 1 MSPS with PA4 common tone (phase 0.0°, 0 board drops, no loss); verify v8/v7 regression still works.

## 3. GUI phase view, docs and verification

- [x] 3.1 Add phase plot (-180..+180°) and cursor/peak phase readout to `SpectrumWindow`; hide phase view for v8 frames; add phase column/plot data to CSV.
- [x] 3.2 Add offscreen GUI tests for synthetic 90° phase frame/cursor/plot and v8 phase-hidden behavior; run full host tests.
- [x] 3.3 Update README/UDP_PROTOCOL/docs for v9 phase stream and GUI export; run OpenSpec validation and archive when implemented.
