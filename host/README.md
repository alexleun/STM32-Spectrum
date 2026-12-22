# STM32-Spectrum host application

Windows host software for the STM32-Spectrum board: a PySide6 desktop spectrum
window, a spectrum-only CLI, a standard-library protocol/client core
(v7 raw + v8 spectrum) and raw v7 bench tools.

```powershell
python -m pip install -e "host[gui,test]"
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q

# Desktop GUI (takes the data-port PID lock)
daq spectrum --board 192.168.1.60 --data-port 5002
# or: python -m stm32daq.gui.spectrum_app --board 192.168.1.60 --data-port 5002
```

## Package layout

- `stm32daq/protocol.py` — protocol v7 raw (256-frame CH0/CH1 blocks) and
  protocol v8 spectrum chunk parsing/builders, CRC-16 and `HELLO` parsing.
- `stm32daq/spectrum_client.py` — standard-library control commands, v8
  chunk reassembly, receive callbacks and packet/frame/loss counters.
- `stm32daq/spectrum_math.py` — uint16 dBFS decode and peak/THD estimation.
- `stm32daq/cli.py` — spectrum-only CLI:
  - `spectrum` — launch the PySide6 desktop GUI (Qt imported only here)
  - `info` — identity, channels and analyzer config
  - `status` — board status counters
  - `rate --hz` — set sample rate while idle
  - `sig ...` — PA4 test generator
  - `config` — set format/rate/FFT/window/averaging/fps while idle
- `stm32daq/gui/spectrum_window.py`, `spectrum_app.py` — PySide6 desktop
  spectrum window (dual-channel plot, dBFS/dBc, linear/log frequency, span,
  peak/THD/cursor readouts, waterfall, analyzer controls, PID lock).
- `stm32daq/pidlock.py`, `paths.py` — single-owner data-port lock.
- `packaging/` — PyInstaller specs and portable Windows release builder
  (`STM32-Spectrum.exe` + `daq.exe`).
- `tests/` — protocol, spectrum client/reassembly, math, CLI, PID lock and
  offscreen PySide6 GUI tests.

Raw v7 bench tools live in `../tools/` (`udp_receiver.py`, `spectrum_check.py`);
they automatically switch a board left in `FORMAT SPECTRUM` back to `FORMAT RAW`.

See [../README.md](../README.md), [../docs/UDP_PROTOCOL.md](../docs/UDP_PROTOCOL.md)
and [../docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md).
