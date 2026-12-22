# Tasks

## 1. Rename package and CLI

- [x] 1.1 Move `host/stm32daq` to `host/stm32spectrum`; update all Python imports and application module paths; update `cli.py` prog/version to `stm32-spectrum`.
- [x] 1.2 Update `host/pyproject.toml` distribution name `stm32-spectrum`, script `stm32-spectrum = "stm32spectrum.cli:main"`, package find and docs; update tests for new names/version.
- [x] 1.3 Update packaging: rename specs/icon, set portable CLI exe `stm32-spectrum-cli.exe`, update `build.py`, `README.txt`, entry files; update GitHub workflows and `scripts/package-firmware.ps1` version lookup.

## 2. Documentation and verification

- [x] 2.1 Update README/host README/AGENTS/CONTRIBUTING/RELEASE_NOTES/docs command and module examples from `daq`/`stm32daq` to `stm32-spectrum`/`stm32spectrum`; scan for stale references and broken links.
- [x] 2.2 Run host tests, verify `stm32-spectrum --version` and live CLI info/status (installed editable or module invocation), GUI smoke; validate and archive change. (43 tests pass; editable install/console script verified live `stm32-spectrum 0.3.0` and `info`.)
