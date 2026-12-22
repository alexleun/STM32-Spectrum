# Tasks

## 1. Remove legacy host code and specs

- [x] 1.1 Delete inherited DAQ host modules (`client.py`, `daqfile.py`, `interp.py`, `netcheck.py`, `recorder.py`, `session.py`, `sim.py`, `timeline.py`, `trigger.py`, `units.py`) and legacy GUI modules (`app.py`, `main_window.py`, `viewer.py`, `trend.py`, `views.py`, `numeric.py`, `channels.py`, `console.py`, `config.py`, `digital.py`, `dio.py`, `netcheckdialog.py`, `perf.py`, `ribbon.py`, `scaling.py`, `signal.py`, `trigger.py`); keep only spectrum GUI/client/math/pidlock/paths/CLI.
- [x] 1.2 Delete legacy DAQ tests, support helper and v5/v6 fixtures; delete obsolete OpenSpec specs `daq-capture-session` and `daq-host-app`.

## 2. Rewrite spectrum-only host protocol, CLI, tools and packaging

- [x] 2.1 Rewrite `host/stm32daq/protocol.py` for v7 raw + v8 spectrum + HELLO only; update `spectrum_client.py` with `SpectrumError` and stop-only-if-stream-open; rewrite `paths.py`/`pidlock.py` naming for STM32-Spectrum.
- [x] 2.2 Rewrite `host/stm32daq/cli.py` spectrum-only (`spectrum`, `info`, `status`, `rate`, `sig`, `config`); rewrite `tools/udp_receiver.py` for raw v7 only; update `tools/spectrum_check.py` wording; rewrite `test_protocol.py` and `test_cli.py`; remove legacy references in remaining tests. (37 tests pass; live CLI info/status and GUI smoke verified.)
- [x] 2.3 Rewrite `host/packaging` for `STM32-Spectrum.exe` + `daq.exe`, remove legacy viewer/spec files; update `.github/workflows/host.yml` and `release.yml`; update `host/pyproject.toml`, host package docstring/version (0.3.0).

## 3. Documentation and verification

- [x] 3.1 Rewrite `host/README.md`, `host/packaging/README.txt`; update `README.md`, `RELEASE_NOTES.md`, `AGENTS.md`, `CONTRIBUTING.md`, docs as needed; scan for legacy DAQ host/viewer/session/trigger/DIO references and broken links. (0 broken links; remaining STM32-DAQ mentions are fork/coexistence history.)
- [x] 3.2 Run host tests, OpenSpec strict validation, archive change; verify no inherited DAQ host/spec files remain.
