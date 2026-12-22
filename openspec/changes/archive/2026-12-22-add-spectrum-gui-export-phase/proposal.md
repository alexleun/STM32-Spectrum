# Proposal

## Why

The M4 spectrum GUI can display magnitude/waterfall data but cannot save a
frame for reports or compare CH0/CH1 beyond visual overlay. Exporting CSV/PNG
and CH0/CH1 magnitude difference/ratio are pure host features. Phase difference
is useful for simultaneous-channel checks but requires phase information that
the current v8 magnitude-only spectrum stream does not carry, so it needs a
small protocol/firmware extension planned as an optional parallel software task.

## What Changes

- Add GUI Export CSV (current frame + metadata) and Save Screenshot (PNG).
- Add optional CH1-CH0 difference (dB) and CH1/CH0 ratio (dB) traces with
  visibility toggles and cursor readouts.
- Add an optional phase-difference feature:
  - firmware computes CH1-CH0 phase per bin from the complex FFTs and emits
    protocol v9 spectrum chunks (phase encoded as int16 centidegrees, ≤192
    bins/chunk to stay under 1200 bytes)
  - host protocol/client accept v7 raw, v8 magnitude chunks and v9
    magnitude+phase chunks; v8 frames still render magnitude-only
  - GUI phase plot (-180°..+180°) with cursor/peak phase readout.
- Update tests, docs and bench verification; firmware/raw v7 behavior remains
  unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: adds export, magnitude comparison and phase display.
- `spectrum-analysis`: adds protocol v9 phase-difference chunks alongside v7
  raw and v8 magnitude chunks.

## Impact

- Host: `protocol.py`, `spectrum_client.py`, `spectrum_window.py`,
  `test_protocol.py`, `test_spectrum_analysis.py`, `test_spectrum_gui.py`.
- Firmware: `spectrum_analysis.c/h`, `net_udp.c/h`, `app.c`, CMake/build (no
  new libraries beyond `atan2f` from libm), RAM increase for CH0 complex bins
  and phase frame (~20 KiB, verify linker headroom).
- Can be implemented independently of M5 / the analog front end; export and
  magnitude comparison can ship before phase.
