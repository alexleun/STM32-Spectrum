# STM32-Spectrum host application

Windows host software for the STM32-Spectrum board: a PySide6 spectrum desktop
window, a CLI and a standard-library core (protocol v1-v8, spectrum client,
reassembly, peak/THD math). The inherited DAQ GUI/CLI/capture framework remains
in the package for compatibility.

```bat
python -m pip install -e "host[gui]"
daq spectrum --board 192.168.1.60 --data-port 5002
# raw v7 tools:
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
```

- `stm32daq/` — core (stdlib only), CLI, spectrum client, simulator, legacy DAQ
  window/viewer and the new `gui/spectrum_window.py`/`spectrum_app.py`
- `stm32daq/spectrum_client.py` — v8 control/stream client and chunk reassembly
- `stm32daq/spectrum_math.py` — dBFS decode and peak/THD estimation (no Qt)
- `tests/` — protocol v8, reassembly/client, math and offscreen spectrum GUI
  tests plus the retained host tests

The spectrum GUI lives in the `[gui]` extra; the core, CLI and tests run without
Qt. See [../README.md](../README.md) and
[../docs/UDP_PROTOCOL.md](../docs/UDP_PROTOCOL.md) for the current protocol and
GUI usage.

```bat
python -m pytest
```
