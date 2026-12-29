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
# Auto-load a saved project/config at startup (production or HF): --config PATH
stm32-spectrum spectrum --config "C:\Spectrum\site.spectrum-project.json"
stm32-spectrum hf --config "C:\Spectrum\hf.spectrum-project.json"
```

## Package layout

- `stm32spectrum/protocol.py` — protocol v7 raw (256-frame CH0/CH1 blocks), protocol
  v8 magnitude and v9 magnitude+phase spectrum chunks, CRC-16 and `HELLO`.
- `stm32spectrum/spectrum_client.py` — standard-library control commands, v8/v9
  chunk reassembly (including optional phase), receive callbacks and
  packet/frame/loss counters.
- `stm32spectrum/spectrum_math.py` — uint16 dBFS decode and peak/THD estimation.
- `stm32spectrum/cli.py` — spectrum-only CLI:
  - `spectrum` — launch the production dual-channel PySide6 GUI
  - `hf` — launch the single-channel High-Frequency (max SPS) GUI
  - `info` — identity, channels and analyzer config
  - `status` — board status counters
  - `rate --hz` — set sample rate while idle
  - `sig ...` — PA4 test generator
  - `config` — set format/rate/FFT/window/averaging/fps while idle
- `stm32spectrum/spectrum_project.py` — standard-library versioned project
  settings (`*.spectrum-project.json`) and reference capture
  (`*.spectrum-ref.json`) serialization/validation shared by both GUIs.
- `stm32spectrum/spectrum_waterfall.py` — standard-library timestamped bounded
  waterfall history, adaptive long-duration decimation, gzip-JSON waterfall
  log persistence (`*.spectrum-waterfall.json.gz`) and colour-map LUTs.
- `stm32spectrum/spectrum_compensation.py` — standard-library Max-hold response
  calibration files (`*.spectrum-response.json`) and adjustable frequency
  response compensation math.
- `stm32spectrum/gui/spectrum_window.py`, `spectrum_app.py` — PySide6 desktop
  spectrum window (dual-channel production GUI: dual-channel plot, dBFS/dBc, linear/log frequency, custom
  frequency Start/Stop + Full span, dockable Setup & Display panel, standard
  File/Setup/View/Help menus, toolbar with Connect/Stop/Default/Auto, optional
  legend toggle, crosshair cursor, spectrum/waterfall/marker-table toggles,
  peak/THD/cursor/phase readouts, CH1-CH0/ratio
  traces, numbered frequency/dB
  markers with M1 deltas, selectable marker rows with Delete marker button or
  Delete key, auto Hz/kHz/MHz frequency readouts, CH0/CH1 Max Hold / Min Hold /
  linear-power Average traces, waterfall + phase plot, Setup > Rename Channels
  custom names, marker-channel selector including reference CH0/CH1 markers for
  live-vs-reference comparisons, quick-access toolbar buttons for Peak marker,
  CH0/CH1/Ref display, Spectrum/Waterfall/Markers/Phase views and Max/Min hold,
  project save/load, reference capture save/load/overlay with Reference
  toggle/Clear Reference, configurable history time, timestamp axis, colour
  maps/legend and waterfall log save/load, max-hold response calibration and
  adjustable frequency-response compensation, CSV/PNG export, analyzer
  controls, PID lock).
- `stm32spectrum/gui/spectrum_hf_window.py`, `spectrum_hf_app.py` — cloned
  single-channel High-Frequency GUI (CH0-only, `CH0 live` toggle to hide the
  live trace and show only Max/Min/Avg traces, auto Hz/kHz/MHz frequency
  readouts/markers, selectable marker deletion, CH0-only spectrum/waterfall,
  profiles for 5.4 MSPS max/2.7 MHz, 3.6/4.8 dual-interleaved fallbacks and
  experimental 7.2 MSPS/3.6 MHz, ADC resolution/FFT/window/avg/fps controls,
  custom CH0/reference names, marker-channel selector with reference CH0
  marker comparisons, quick-access toolbar buttons for Peak marker, CH0/Ref
  display, views and Max/Min hold, HF project save/load with dynamic Nyquist
  limits, CH0 reference capture save/load/clear overlay, timestamped colourful
  waterfall history with colour legend/log save/load, max-hold response
  calibration and adjustable compensation, CSV/PNG export, PID lock).
- `stm32spectrum/spectrum_traces.py` — pure-Python marker interpolation/delta
  and hold/average trace math.
- `stm32spectrum/pidlock.py`, `paths.py` — single-owner data-port lock.
- `packaging/` — PyInstaller specs and portable Windows release builder
  (`STM32-Spectrum.exe` + `STM32-Spectrum-HF.exe` + `stm32-spectrum-cli.exe`).
- `tests/` — protocol, spectrum client/reassembly, math, CLI, PID lock and
  offscreen PySide6 GUI tests.

Raw v7 bench tools live in `../tools/` (`udp_receiver.py`, `spectrum_check.py`);
they automatically switch a board left in `FORMAT SPECTRUM` back to `FORMAT RAW`.

See [../README.md](../README.md), [../CHANGELOG.md](../CHANGELOG.md),
[../docs/UDP_PROTOCOL.md](../docs/UDP_PROTOCOL.md),
[../docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md),
[../CONTRIBUTING.md](../CONTRIBUTING.md) and [../SECURITY.md](../SECURITY.md).
