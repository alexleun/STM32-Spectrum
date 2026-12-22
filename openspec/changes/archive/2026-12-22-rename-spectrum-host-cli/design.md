# Design

## Names

| Item | Old | New |
|---|---|---|
| Console command (pip script) | `daq` | `stm32-spectrum` |
| Python import package | `stm32daq` | `stm32spectrum` |
| Distribution name | `stm32daq` | `stm32-spectrum` |
| Portable CLI executable | `daq.exe` | `stm32-spectrum-cli.exe` |
| Portable GUI executable | `STM32-Spectrum.exe` | unchanged |
| Packaging folder | `host/packaging/stm32daq.spec`, `daq.spec` | `gui.spec`, `cli.spec` |

Windows file names are case-insensitive; `STM32-Spectrum.exe` and
`stm32-spectrum.exe` would collide in the same portable folder, so the
portable CLI uses `stm32-spectrum-cli.exe`. The installed console script is
`stm32-spectrum.exe` in Python's Scripts directory and does not collide with
`STM32-Spectrum.exe` in the release folder.

## Implementation

- Move `host/stm32daq/` to `host/stm32spectrum/`; update relative/absolute
  imports in package, tests and packaging entries.
- `cli.py`: `prog="stm32-spectrum"`, `--version` prints
  `stm32-spectrum <version>`; frozen `spectrum` command still hands off to
  sibling `STM32-Spectrum.exe`.
- `host/pyproject.toml`: `name = "stm32-spectrum"`, script
  `stm32-spectrum = "stm32spectrum.cli:main"`, package find
  `stm32spectrum*`.
- Packaging: rename specs/icon, set CLI exe name `stm32-spectrum-cli`; update
  `build.py` paths/copy names, `README.txt`, workflows and firmware packaging
  version lookup. GUI entry imports `stm32spectrum.gui.spectrum_app`.
- Update maintained docs/README/AGENTS/CONTRIBUTING/RELEASE_NOTES/docs to use
  `stm32-spectrum` and `stm32spectrum`; keep the project name STM32-Spectrum
  and the intentional STM32-DAQ fork/coexistence notes.
- Update tests (`test_cli` version/prog, imports, application module paths);
  verify an installed/imported `stm32spectrum` does not shadow STM32-DAQ's
  `stm32daq` and that `stm32-spectrum --version` works.

## Risks / Trade-offs

- Break for users who previously invoked `daq` from STM32-Spectrum; this is
  intentional to remove the collision and docs will show the new command.
- No protocol/firmware changes; existing `host[gui,test]` extras remain.
