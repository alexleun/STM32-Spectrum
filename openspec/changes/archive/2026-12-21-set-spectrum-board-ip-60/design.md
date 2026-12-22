# Design

## Context

The shared build setting is `DAQ_BOARD_IP` in `CMakeLists.txt`, defaulting to
`0xC0A80132` (`192.168.1.50`). `scripts/build.ps1 -BoardIp` converts an IPv4
string to the 32-bit value and caches it in CMake; `LWIP/App/lwip.c` overrides
`IP_ADDRESS` from `DAQ_BOARD_IP`. Host CLI, client, GUI config and tools have
their own `192.168.1.50` defaults.

## Decisions

- Set the fork default to `192.168.1.60` (`0xC0A8013C`) and update host/tool
  defaults so commands without `--board` target the spectrum board, while
  explicit `--board` and `-BoardIp` still select any address.
- Rebuild and flash with `flash.cmd -BoardIp 192.168.1.60` (updates the CMake
  cache) and confirm `.60` responds while `.50` does not.
- Keep the inherited per-board override contract and host NIC/static-IP helper
  (`192.168.1.106/24`) unchanged.

## Risks / Trade-offs

- Existing shell history/scripts using `.50` without `--board` will now need
  `--board 192.168.1.50` for the STM32-DAQ board; that is intentional so the
  fork defaults to its own board.
- CMake caches `DAQ_BOARD_IP`; a plain `build.cmd` after this flash reuses the
  cached `.60` value unless `-BoardIp` is explicitly supplied.
