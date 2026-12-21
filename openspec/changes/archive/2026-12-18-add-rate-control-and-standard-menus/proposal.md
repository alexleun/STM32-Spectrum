# Proposal

## Why

The board firmware, simulator, CLI and console already support runtime sampling
rate presets (`RATE 10000/5000/2000/1000`), but the window has no visible
sampling-rate control. Operators who want to change sampling time have to open
the console and discover the `rate` command. The window also lacks the standard
File > Exit and Help > Help/About elements found in desktop Windows
applications. An explicit Exit action is useful because it runs the existing
safe disconnect path that stops streams, aborts triggers, stops recordings and
disconnects every board before closing.

## What Changes

- Add a **Rate** selector to the main toolbar with presets `10000 Hz (0.1 ms)`,
  `5000 Hz (0.2 ms)`, `2000 Hz (0.5 ms)` and `1000 Hz (1 ms)`.
- Wire it to the active board through the shared interpreter `rate <hz>`
  command; keep the selected value synchronized with board status/console
  commands and persist no hardware state (the board owns its rate).
- Disable the selector while streaming, recording, trigger capture is active,
  or the board is a shared-clock slave, with an explanatory tooltip; restore
  the selection if the board refuses a change.
- Add a **File** menu with **Exit** (`Ctrl+Q`) that closes via the normal
  disconnect-all path, and a **Help** menu with **Help** (`F1`) and
  **About STM32-DAQ** dialogs.
- Update the host docs and add GUI/client tests.

## Impact

- Host GUI only: `gui/main_window.py`; core client keeps `DeviceInfo.rate_hz`
  current after `RATE`. No firmware, protocol, CSV/meta schema, recording or
  trigger-semantics changes.
