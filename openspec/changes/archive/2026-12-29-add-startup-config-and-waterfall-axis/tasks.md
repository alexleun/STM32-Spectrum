# Tasks

## 1. Startup project/config loading

- [x] 1.1 Add `--config` (alias `--project`) startup loading to the production and HF GUI entry points; explicit `--board` overrides the project board; invalid/missing files show an error dialog, close the window, release the PID lock and exit 1.
- [x] 1.2 Add `--config`/`--project` to `stm32-spectrum spectrum|hf`, pass it to the GUI runner and forward it (expanded) through the frozen CLI hand-off to `STM32-Spectrum.exe`/`STM32-Spectrum-HF.exe`.
- [x] 1.3 Add CLI and offscreen GUI tests for valid config startup, `--board` override, `--project` alias, forwarding and invalid/missing config error exit.
- [x] 1.4 Document the startup config option in README, host README, quick commands and CHANGELOG.

## 2. Waterfall elapsed history axis

- [x] 2.1 Size the shared `_render_waterfall()` image and Y range to the elapsed logged span while the configured history window is still filling; keep the full window for empty/single-row history and once the history is full.
- [x] 2.2 Add production and HF offscreen GUI tests covering elapsed-span growth, timestamp labels, single-row full window and full-history restoration.
- [x] 2.3 Update waterfall tooltip, README and CHANGELOG; run host tests and OpenSpec strict validation.
