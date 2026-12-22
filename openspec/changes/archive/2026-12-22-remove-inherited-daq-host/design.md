# Design

## Context

The repository is a spectrum-only fork of STM32-DAQ, but `host/` still contains
the complete inherited DAQ host application. The on-board firmware speaks only
protocol v7 raw (2×256 samples, default) and protocol v8 spectrum chunks, plus
the ASCII control plane. The desktop GUI is the M4 `spectrum_window` app.

## Host package after cleanup

- `protocol.py`: 32-byte DAQ1 header (v7/v8), CRC-16, v7 raw packet build/parse,
  v8 spectrum chunk build/parse, HELLO parser. No v1-v6/17-channel/DIO support.
- `spectrum_client.py`: `SpectrumError`, control commands, v8 receive thread,
  reassembly and stats. `close()` sends STOP only if a data socket was opened.
- `spectrum_math.py`: dBFS/peak/THD helpers (unchanged).
- `pidlock.py`, `paths.py`: data-port PID lock under `STM32-Spectrum` app data;
  env override `STM32SPECTRUM_LOCK`.
- `cli.py`: control-only commands using `SpectrumClient`:
  - `daq info` — HELLO + STATUS summary/config fields
  - `daq status` — STATUS key=values
  - `daq rate --hz 100000|200000|500000|1000000`
  - `daq sig <args...>` — PA4 generator
  - `daq config [--format raw|spectrum] [--rate Hz] [--fft size]
    [--window name] [--avg n] [--fps n]`
  - `daq spectrum [--no-connect] [--smoke sec]` — launch PySide6 GUI
  Common `--board/--port/--data-port`; errors -> ERR and exit 1.
- `gui/`: only `__init__.py`, `spectrum_window.py`, `spectrum_app.py`.
- `tools/udp_receiver.py`: raw v7 CH0/CH1 validator/CSV writer; auto-switches
  proto=8 boards to FORMAT RAW. `spectrum_check.py` remains v7 skew tool.
- `host/packaging`: PyInstaller specs build `STM32-Spectrum.exe` (spectrum GUI)
  and `daq.exe` (CLI); release name `STM32-Spectrum-<version>-win64`; README
  and docs copied match current repository; remove viewer spec/entry.
- Tests: keep `test_pidlock`, `test_spectrum_analysis`, `test_spectrum_gui`,
  `test_spectrum_tool`; rewrite `test_protocol` (v7/v8/HELLO only) and
  `test_cli` (parser/fake control client). Delete all DAQ tests, support helper
  and v5/v6 fixtures.
- OpenSpec: delete `openspec/specs/daq-capture-session` and `daq-host-app`;
  archive change adds `spectrum-host-cli` and the repository-content
  requirement in `project-documentation`.

## Risks / Trade-offs

- This is a deliberate removal of the old DAQ host/capture features; the
  project no longer intentionally supports STM32-DAQ boards beyond coexistence
  of the spectrum board IP.
- Spectrum GUI/CLI/tools behavior and firmware protocol remain unchanged;
  offscreen GUI and protocol tests verify the retained path.
- No firmware rebuild/flash needed; host tests + OpenSpec strict validation
  verify the cleanup.
