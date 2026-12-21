# Design

## Context

Firmware `RATE <hz>` accepts 10000/5000/2000/1000 only while the stream is
stopped and on standalone/master boards; the host `Interpreter` already exposes
`rate <hz>` calling `DaqClient.set_rate()`. `MainWindow` already has a safe
`closeEvent` path that disconnects all boards via `_close_session()`.

## Decisions

- Add a `QComboBox` labeled **Rate** on the main toolbar next to the board
  address, populated from `RATE_PRESETS` with labels showing both frequency and
  sample interval.
- `MainWindow._rate_changed()` calls `self.interpreter.execute("rate <hz>")`,
  updates the active `BoardSession.rate_hz` and refreshes controls. It refuses
  locally with a clear message while streaming/recording/trigger-busy so the
  selector cannot get out of sync; `_sync_rate_control()` disables the combo in
  those states and on a slave clock, syncs from `client.device.rate_hz`/status,
  and updates the tooltip.
- `DaqClient.set_rate()` updates its cached `DeviceInfo.rate_hz` after a valid
  `OK RATE <hz>` reply. `_poll_status()` also updates the active session rate
  from the `STATUS rate=` field.
- Add `File` menu with `Exit` (`Ctrl+Q`) bound to `self.close()`, reusing the
  existing `closeEvent` cleanup (abort trigger, stop recording, stop stream,
  close every client, stop simulator, save config). Add `Help` menu with
  `Help` (`F1`) and `About STM32-DAQ` using standard `QMessageBox` dialogs.

## Non-Goals

- New rate presets, arbitrary rate entry, or persistence of hardware rate in
  `config.json` (the board resets to its boot rate).
- Changing shared-clock rate semantics or adding new protocol commands.
