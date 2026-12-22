# Proposal

## Why

The host CLI executable is named `daq` and the Python package/import name is
`stm32daq`, identical to the inherited STM32-DAQ host application. Both
projects must be installable and runnable on the same Windows PC, so the
console script, import package and portable CLI executable must not collide.

## What Changes

- Rename the console command from `daq` to `stm32-spectrum`.
- Rename the Python package/import from `stm32daq` to `stm32spectrum` and the
  distribution from `stm32daq` to `stm32-spectrum`.
- Rename the portable CLI executable from `daq.exe` to
  `stm32-spectrum-cli.exe` (the GUI executable stays `STM32-Spectrum.exe`;
  Windows is case-insensitive so the CLI exe must differ by more than case).
- Update all imports, tests, packaging specs/scripts, CI workflows, README and
  docs command examples to the new names.
- Firmware, protocol v7/v8/v9 behavior and GUI functionality are unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-host-cli`: command/tool name changes from `daq` to
  `stm32-spectrum`.

## Impact

- Rename `host/stm32daq` -> `host/stm32spectrum`; update imports and tests.
- Update `host/pyproject.toml` (project name, console script, package find),
  host packaging specs/build/README, GitHub workflows, `scripts/package-firmware.ps1`
  version lookup, and documentation command examples.
- Does not touch firmware or require re-flashing the board.
