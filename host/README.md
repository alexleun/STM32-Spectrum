# STM32-Spectrum host application

Windows host software for the STM32-Spectrum board: a PySide6 desktop spectrum
window, a spectrum-only CLI, a standard-library protocol/client core
(v7 raw + v8/v9 spectrum) and raw v7 bench tools.

```powershell
python -m pip install -e "host[gui,test]"
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q

# Desktop GUI (takes the data-port PID lock)
stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002
# or: python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002
```

## Package layout

- `stm32spectrum/protocol.py` — protocol v7 raw (256-frame CH0/CH1 blocks), protocol
  v8 magnitude and v9 magnitude+phase spectrum chunks, CRC-16 and `HELLO`.
- `stm32spectrum/spectrum_client.py` — standard-library control commands, v8/v9
  chunk reassembly (including optional phase), receive callbacks and
  packet/frame/loss counters.
- `stm32spectrum/spectrum_math.py` — uint16 dBFS decode and peak/THD estimation.
- `stm32spectrum/cli.py` — spectrum-only CLI:
  - `spectrum` — launch the PySide6 desktop GUI (Qt imported only here)
  - `info` — identity, channels and analyzer config
  - `status` — board status counters
  - `rate --hz` — set sample rate while idle
  - `sig ...` — PA4 test generator
  - `config` — set format/rate/FFT/window/averaging/fps while idle
- `stm32spectrum/gui/spectrum_window.py`, `spectrum_app.py` — PySide6 desktop
  spectrum window (dual-channel plot, dBFS/dBc, linear/log frequency, custom
  frequency Start/Stop + Full span, dockable Setup & Display panel, standard
  File/Setup/View/Help menus, toolbar with Connect/Stop/Default/Auto, optional
  legend toggle, crosshair cursor, spectrum/waterfall/marker-table toggles,
  peak/THD/cursor/phase readouts, CH1-CH0/ratio
  traces, numbered frequency/dB
  markers with M1 deltas, CH0/CH1 Max Hold / Min Hold / linear-power Average
  traces, waterfall + phase plot, CSV/PNG export, analyzer controls, PID lock).
- `stm32spectrum/spectrum_traces.py` — pure-Python marker interpolation/delta
  and hold/average trace math.
- `stm32spectrum/pidlock.py`, `paths.py` — single-owner data-port lock.
- `packaging/` — PyInstaller specs and portable Windows release builder
  (`STM32-Spectrum.exe` + `stm32-spectrum-cli.exe`).
- `tests/` — protocol, spectrum client/reassembly, math, CLI, PID lock and
  offscreen PySide6 GUI tests.

Raw v7 bench tools live in `../tools/` (`udp_receiver.py`, `spectrum_check.py`);
they automatically switch a board left in `FORMAT SPECTRUM` back to `FORMAT RAW`.

See [../README.md](../README.md), [../CHANGELOG.md](../CHANGELOG.md),
[../docs/UDP_PROTOCOL.md](../docs/UDP_PROTOCOL.md),
[../docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md),
[../CONTRIBUTING.md](../CONTRIBUTING.md) and [../SECURITY.md](../SECURITY.md).
