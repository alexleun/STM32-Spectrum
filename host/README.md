# STM32-DAQ host application

Windows host software for the STM32-DAQ board: a PySide6 window for bench and
site use, and a command-line interface for scripts and diagnostics.

![Host application](../docs/images/host-app.png)

```bat
python -m pip install -e "host[gui]"
daq ui
```

- `stm32daq/` — core (stdlib only), CLI, simulator, live window and offline viewer
- `packaging/` — PyInstaller specs (window, CLI, viewer) and portable release build
- `tests/` — protocol, recorder, simulator, CLI, viewer and offscreen GUI tests

The user manual is [../docs/HOST_APP.md](../docs/HOST_APP.md); capture-viewer and
`.daq` format notes are in [../docs/CAPTURE_VIEWER.md](../docs/CAPTURE_VIEWER.md).
Install the `[gui]` extra only if you want the graphical tools; the CLI and
tests run without Qt.

```bat
python -m pytest
python packaging\build.py
```
