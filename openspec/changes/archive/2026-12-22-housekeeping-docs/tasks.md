# Tasks

## 1. Rewrite root and host documents

- [x] 1.1 Rewrite `RELEASE_NOTES.md` for STM32-Spectrum M4, removing all inherited STM32-DAQ v0.2.2 content and dead doc links.
- [x] 1.2 Rewrite `CONTRIBUTING.md` for STM32-Spectrum with current build/test/GUI/OpenSpec commands and valid links.
- [x] 1.3 Rewrite `host/packaging/README.txt`, update `.github/ISSUE_TEMPLATE/*.yml`, `scripts/package-firmware.ps1` release README text/default IP, and host package metadata wording (`host/pyproject.toml`, package docstring).

## 2. Update technical docs

- [x] 2.1 Update `docs/ADC_CONFIG.md` for protocol v7/v8, on-board FFT analyzer configuration and measured M4 results; fix `docs/PINOUT.md` signal naming.
- [x] 2.2 Scan maintained docs for stale STM32-DAQ wording, removed document references and broken local links; fix any remaining issues. (Remaining STM32-DAQ/DIO mentions are intentional coexistence, legacy exe names, pin names/no-DIO-trailer notes; 0 broken local links.)

## 3. Verify, archive and commit

- [x] 3.1 Run `openspec validate --specs --strict` and host tests; archive `housekeeping-docs` with synced specs.
- [x] 3.2 Commit all repository work as explicitly requested by the user (no push); leave the board unchanged in default RAW mode.
