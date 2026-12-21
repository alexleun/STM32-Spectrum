# Proposal

## Why

The channel legend box in the trend area is large and covers part of the
waveform, especially with 17 channels. Operators need a way to hide it when
they only need to inspect traces, while still being able to show a compact
legend when channel colors matter.

## What Changes

- Add **View -> Show legend** (checkable, off by default) to the host window.
- Apply the setting to every board trend pane and the Overlay comparison chart.
- Make the legend compact when shown (smaller 8 pt labels, tighter spacing).
- Persist `show_legend` in `AppConfig` and restore it on the next run.
- Keep existing legend labels/renames working when the legend is shown.
- Update `docs/HOST_APP.md` and add config/view tests.

## Impact

- Host GUI only: `gui/config.py`, `gui/trend.py`, `gui/views.py`,
  `gui/main_window.py`.
- No firmware, protocol, capture format, CSV schema or trigger behavior changes.
