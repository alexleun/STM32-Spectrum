# Proposal

## Why

The STM32-Spectrum board currently boots at `192.168.1.50`, the same default
address as the STM32-DAQ board. Both boards will be connected to the same
`192.168.1.0/24` LAN, so the spectrum board needs a distinct default address
(`192.168.1.60`) and the fork's host/tools should default to it.

## What Changes

- Change the STM32-Spectrum fork default board IPv4 from `192.168.1.50` to
  `192.168.1.60` in the CMake build default and flash the board with it.
- Update host/CLI, GUI config and standalone tool defaults to `192.168.1.60`.
- Update documentation and board notes for the new default; `-BoardIp` remains
  available for other fleet members.
- Verify the board is reachable at `.60`, no longer occupies `.50`, and both
  DAQ v6 and spectrum v7 still work.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-streaming`: default static IPv4 identity changes from `192.168.1.50` to
  `192.168.1.60`; per-board `-BoardIp` override behavior is unchanged.

## Impact

- `CMakeLists.txt` default `DAQ_BOARD_IP`; firmware rebuilt and flashed.
- Host defaults in `host/stm32daq/{cli.py,client.py,gui/config.py}`; tool
  default `--board` in `tools/` and `examples/quickstart/`; updated test
  expectation.
- Docs: README, AGENTS, UDP protocol, board/pinout notes and spectrum examples.
