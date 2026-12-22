# Proposal

## Why

M1-M4 moved the repository from the inherited 17-channel STM32-DAQ to the
dual-channel STM32-Spectrum analyzer with an on-board FFT engine, protocol v8
and a Windows 11 PySide6 spectrum GUI. Several maintained documents still
describe the old STM32-DAQ project, reference deleted files (`docs/HOST_APP.md`,
`docs/PROGRAMMING_GUIDE.md`, etc.), or carry stale protocol/port/default-IP
details. This is confusing for new work and for release packaging.

## What Changes

- Rewrite `RELEASE_NOTES.md` as current STM32-Spectrum M4 release notes.
- Rewrite `CONTRIBUTING.md` for STM32-Spectrum, removing STM32-DAQ wording,
  dead documentation links and obsolete commands.
- Rewrite the host packaging README and GitHub issue templates; update the
  firmware packaging README text/default board IP for STM32-Spectrum.
- Update remaining stale firmware/protocol documentation in `docs/ADC_CONFIG.md`
  and `docs/PINOUT.md` to describe protocol v8/on-board FFT and the M4 results.
- Update host package metadata wording (`pyproject.toml`, package docstring).
- Verify OpenSpec strict validation and host tests; archive the change and
  commit the repository state (the user explicitly requested commit).

## Capabilities

### New Capabilities

- `project-documentation`: maintained documentation and metadata describe
  STM32-Spectrum accurately and link only to existing documents.

### Modified Capabilities

None. Firmware, protocol and host runtime behavior are unchanged.

## Impact

- Documentation/meta files only: `RELEASE_NOTES.md`, `CONTRIBUTING.md`,
  `host/packaging/README.txt`, `.github/ISSUE_TEMPLATE/*.yml`,
  `scripts/package-firmware.ps1` (README text and default board IP),
  `docs/ADC_CONFIG.md`, `docs/PINOUT.md`, `host/pyproject.toml`, host package
  docstring. No firmware or protocol logic changes.
