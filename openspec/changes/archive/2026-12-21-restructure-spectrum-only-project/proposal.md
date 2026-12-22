# Proposal

## Why

The inherited STM32-DAQ baseline is now proven as a reference and the M2
dual-channel spectrum path is bench-verified. Keeping DAQ mode, 17-channel
acquisition code, DIO/shared-clock modules, DAQ tools/docs/specs and the
mode-switch machinery makes the spectrum project harder to navigate.

## What Changes

- Remove the 17-channel DAQ path (`acq`, `acq_ring`, `clock_sync`, `dio`) and
  `MODE` switching; boot directly into the spectrum acquisition path.
- Rename the firmware target to `STM32_Spectrum` and update build/flash/debug
  scripts and banner/HELLO identity.
- Reduce the control plane to spectrum commands `START`/`STOP`/`STATUS`/
  `HELLO`/`INFO`/`RATE`/`SIG`; simplify UI status/dashboard/CLI and protocol
  streaming to v7 only.
- Remove inherited DAQ tools, examples, docs and obsolete specs/archives; keep
  `tools/udp_receiver.py`, `tools/spectrum_check.py`, and the host core/GUI
  framework for the future spectrum UI.
- Rewrite README, AGENTS, spectrum docs and OpenSpec specs for the spectrum-only
  project; verify build, flash, stream and common-tone check on the board.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-acquisition`: spectrum becomes the boot-default and only firmware
  acquisition path; channel/trigger/DMA/ring/protocol behavior is unchanged.
- `spectrum-streaming`, `spectrum-status-ui`, `spectrum-signal-generator`:
  replacement spectrum-only capability specs; inherited DAQ specs are removed.

## Impact

- Firmware `App/`: `spectrum`, `app`, `net_udp`, `ui`, `sig_gen` remain;
  DAQ modules and mode/clock/DIO code are deleted.
- Build: `STM32_Spectrum.elf/.bin/.hex`, default board IP `192.168.1.60`.
- Tools/docs/OpenSpec: source-tree only; no host Python package changes beyond
  removing the unused `MODE` console helper and defaults already updated.
- Validation: build, SWD flash, serial monitor, UDP capture, common-tone skew.
