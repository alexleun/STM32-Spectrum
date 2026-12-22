# Design

## Context

M4 is implemented, bench-verified, archived in OpenSpec and left in `RAW` boot
default. The repository root still carries inherited STM32-DAQ release/
contribution docs and the host packaging readme still describes the removed
17-channel board and deleted manuals. The user requested a housekeeping change
to remove/rewrite documents, commit and apply.

## Approach

- Treat documentation as maintained product surface: no code behavior change.
- Keep intentional coexistence notes (STM32-Spectrum at `192.168.1.60` beside an
  STM32-DAQ board at `.50`) where they explain LAN setup.
- Replace stale STM32-DAQ release/contribution/packaging text with current
  STM32-Spectrum M4 content and current commands:
  - build/flash/monitor; raw tools (`udp_receiver.py`, `spectrum_check.py`)
  - host tests with `PYTHONPATH=host`; spectrum GUI
    (`python -m stm32daq.gui.spectrum_app` / `daq spectrum`)
  - protocol v7 raw default and v8 spectrum stream; analyzer commands.
- Remove all references to deleted documents (`docs/HOST_APP.md`,
  `docs/PROGRAMMING_GUIDE.md`, `docs/NETWORK_TROUBLESHOOTING.md`,
  `docs/GUI_PERFORMANCE.md`, `docs/CAPTURE_VIEWER.md`,
  `docs/TRIGGER_CAPTURE.md`, old images).
- Update generated firmware release README text in `package-firmware.ps1`:
  default board IP `.60`, no DIO check, accurate raw UDP rate/start guidance.
- Update GitHub issue templates to spectrum components (on-board FFT/spectrum
  stream, spectrum GUI/host CLI) and remove stale DIO/clock option.
- Add a new `project-documentation` capability spec with requirements for
  current naming, rewritten docs, valid links, and verification.
- Commit all work after archiving the change, as explicitly requested.

## Risks / Trade-offs

- Host packaging executables still use the inherited `STM32-DAQ` filenames and
  legacy window/viewer; the packaging README will describe that accurately and
  point to source-run spectrum GUI rather than claiming a renamed package.
- Docs-only change does not need firmware rebuild/flash; verify OpenSpec,
  documentation link scan and host tests still pass.
- No push; local commit only.
