# Design

## Startup project/config loading

- Both GUI entry points (`spectrum_app.py`, `spectrum_hf_app.py`) add
  `--config` / `--project` mapped to the same `config` destination.
- After constructing the window and acquiring the data-port PID lock but before
  `show()`, the entry point loads the project through the existing
  `window.load_project()` path. On any load error it prints the error to stderr,
  shows a `QMessageBox.critical` dialog, closes the window, releases the lock
  and returns exit code 1.
- If `--board` was explicitly supplied, the entry point re-applies it to
  `window.board_edit` after project loading so the command-line board wins over
  the project file's board.
- The CLI adds the same option to `spectrum` and `hf` subcommands. In-process it
  passes `config_path=args.config`; when frozen (`sys.frozen`) it forwards
  `--config <expanded path>` (and `--board` when explicit) to the sibling GUI
  executable.

## Waterfall elapsed history axis

- `_render_waterfall()` remains the single shared renderer (the HF window
  inherits it unchanged, so both GUIs are fixed at once).
- Compute `timestamps = self._waterfall_history.timestamps()` and, when at least
  two rows exist, `elapsed = timestamps[-1] - timestamps[0]`. If
  `0 < elapsed < history_seconds`, use `view_seconds = elapsed`; otherwise use
  the configured `history_seconds`. Empty and single-row histories therefore
  keep showing the full configured window.
- Size the waterfall image rect and Y range to `[-view_seconds, 0.0]`. Because
  `WaterfallTimeAxis.tickStrings` maps labels relative to the latest timestamp,
  the shortened range yields truthful clock labels from the first rows and the
  axis grows smoothly until it reaches the configured history duration.
