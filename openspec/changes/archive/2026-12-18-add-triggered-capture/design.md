# Design

## Context

The host receives 40-frame `SampleBlock`s from `DaqClient` (17 analog channels
plus the v6 DIO trailer at 10 kHz). Existing `Session` starts a `Recorder` before
the first block arrives and writes complete blocks through a Qt-free recorder
thread to `CsvSink` (`data.csv`, `meta.json`, `events.log`). `TrendBuffer` keeps
50,000 frames for display, but it does not retain full `SampleBlock` metadata
or DIO values, so triggered capture needs its own bounded block-history ring.

V1 is host-side and single-board: the trigger is evaluated in the host while
the board continues streaming normally. This avoids Protocol v6 and firmware
changes and preserves the existing V6-01 alignment limitation. The tradeoff is
that a host trigger reacts after block arrival, so pre-trigger history is
required and trigger timing is frame-accurate within received blocks rather
than an analog comparator gate.

## Goals / Non-Goals

**Goals:**

- Detect analog threshold edges and DIO masked-pattern transitions with
  hysteresis, evaluated per sample frame.
- Save frame-accurate pre/post capture windows with the existing CSV schema and
  additive trigger metadata/events.
- Provide identical configuration/validation through GUI, console interpreter
  and CLI, and make normal continuous recording unchanged.
- Never present a triggered capture that lost its post-trigger stream as
  complete; mark it incomplete/failed with partial data retained.
- Keep the UDP receive thread free of blocking disk I/O.

**Non-Goals:**

- Firmware trigger input, ADC analog watchdog/comparator gating, or hardware
  trigger output.
- Multi-board synchronized triggered capture (V2 via shared-clock offsets).
- Trigger settings persistence across restarts.
- Triggering on engineering-scaled units (V1 thresholds are raw ADC counts).
- Changing Protocol v6, CSV columns, existing `meta.json` fields, timeline
  detection or firmware.

## Decisions

### Trigger configuration and semantics

`TriggerConfig` (pure dataclasses in `trigger.py`) contains:

- Analog: `channel` name, `edge` (`rising|falling|either`), `threshold` raw
  count, `hysteresis` non-negative raw counts.
- DIO: `mask` (1..0xffff), `value` (masked expected pattern), `edge`
  (`rising|falling|either`). A bit trigger is `mask=1<<bit`, `value=1<<bit`
  for rising or `0` for falling; the console accepts `trigger source dio <bit>`
  as a shortcut.
- Capture: `pre_s` (0..5.0), `post_s` (>0, capped at 60 s), `mode`
  (`single|repeat`), `count` (>=1, ignored/forced 1 in single), `holdoff_s`
  (>=0).
- Validation reports `TriggerError`/`ERR trigger ...` without changing the
  current armed configuration.

Analog state uses hysteresis so noise cannot chatter: for rising, track
`armed_below` once `sample <= threshold - hysteresis`, trigger at
`sample >= threshold`; mirror for falling; `either` arms both directions. With
`hysteresis == 0`, crossing is `<= threshold` then `>= threshold` (or mirror).
DIO compares `(word & mask) == value` every frame and triggers on the requested
truth transition (`rising`: false->true, `falling`: true->false, `either`:
change). DIO triggers require protocol v6 DIO data; they are refused with a
clear error on a legacy v4/v5 stream. Analog triggers work on v4/v5/v6.

The trigger frame is the first frame satisfying the condition. The capture
window includes `round(pre_s * rate_hz)` frames before the trigger frame and
`max(1, round(post_s * rate_hz))` frames starting with the trigger frame.
`meta.json.trigger.time_s` is the trigger frame's capture-relative time
(`pre_frames / rate_hz`); the CSV starts at `time_s=0` for the first captured
frame.

### Trigger engine and history ring

A new `TriggerEngine` (in `trigger.py`) subscribes to `DaqClient` blocks on the
active board. Each callback:

1. Appends the block reference to a bounded deque sized for `pre_s` plus one
   block, dropping the oldest blocks by timestamp/frame budget.
2. Evaluates the configured condition over each frame of the new block,
   recording the first trigger frame and its block/`frame` index.
3. On firing, marks the trigger event and passes the needed history and live
   blocks to the capture writer without blocking the receive thread on disk.

The engine's state starts `idle`, becomes `arming` on arm until enough history
covers `pre_s`, then `armed`, then `triggered -> saving -> complete` (or
`incomplete`). `cancel` disarms and creates no session folder; if no trigger
has fired there is no capture folder. When the trigger fires, the engine
creates the session folder and enqueues the pre-window plus post-window blocks
through the existing recorder thread. Prefer submitting block references and
small range jobs over copying complete block payloads. The recorder queue and
`lost` counter remain the explicit backpressure mechanism; `lost` is surfaced in
capture counts/summary and must not be silent.

To preserve frame accuracy without changing CSV columns, `CsvSink`/`Recorder`
gain an additive range-write operation (e.g. `submit_range(time_s, block,
first_frame, frame_count)`) that writes selected frame indices with original
`sequence`, original `frame` index, per-frame `tick` and DIO word, and
capture-relative `time_s`. Normal full-block writes continue to use the existing
path. The capture start timestamp is the board timestamp of the first saved
frame so `meta.json.t0_board_ms` anchors the saved window and `time_s` starts at
zero.

Repeat mode re-arms after a capture completes and `holdoff_s` has elapsed since
the trigger (or after save completion as documented in UI help), stops after
`count` captures, and creates a new session folder per capture with normal
folder-collision suffixing. Only the active board is bound at arm time;
switching/disconnecting that board cancels the active engine safely.

### Incomplete/failed captures

A stream stall timeout (no valid blocks for about 1 s while the post-trigger
window is incomplete) or stopping/disconnecting the active stream finalizes the
partial capture rather than waiting forever. The folder remains on disk with
partial rows, and records:

```json
"status": "incomplete",
"trigger": {
  "state": "failed",
  "error": "stream stopped before post-trigger window completed",
  ...
}
```

`events.log` gets a capture-relative `trigger incomplete ...` event. The GUI
shows a warning/error state and does not report the capture as successful; CLI
returns non-zero. A capture that receives the full post window closes with
`status="complete"`, `trigger.state="complete"` and CSV/meta counts as usual.

### Interfaces

- **Core/console:** `Interpreter` owns trigger config and commands
  (`trigger source analog <channel>` / `trigger source dio <bit>`,
  `trigger mask`, `trigger value`, `trigger edge`, `trigger level`,
  `trigger hysteresis`, `trigger pre`, `trigger post`, `trigger mode`,
  `trigger count`, `trigger holdoff`, `trigger timeout`, `trigger arm`,
  `trigger cancel`, `trigger status`). `trigger arm` auto-starts streaming if
  idle, matching `capture start`; `trigger cancel` stops capture setup without
  stopping the live stream. `status` includes trigger state when active.
- **CLI:** `daq capture` accepts trigger options for scripted capture (analog
  channel/edge/level/hysteresis or DIO bit/mask/value/edge, `--pre`, `--post`,
  `--trigger-mode`, `--trigger-count`, `--holdoff`, `--trigger-timeout`,
  `--channels`, existing `--out`/`--run-name`/metadata flags). In triggered
  mode the command blocks until the capture completes, is cancelled, or the
  optional trigger timeout expires; incomplete/failed captures return non-zero.
  Normal `daq capture --seconds` behavior is unchanged.
- **GUI:** a modeless Trigger dialog/dock exposes the same fields, Arm/Cancel
  and live state (`idle/arming/armed/triggered/saving/complete/incomplete`)
  using the shared interpreter/core validation. On save/error it notifies with
  the folder or reason; the active trend shows a vertical trigger marker while
  the triggered capture is displayed. Normal Record/Stop controls are unchanged.
- **Simulator:** deterministic hooks (analog pulse/threshold crossing and DIO
  bit/pattern change at known frames) let tests trigger through the real
  `DaqClient` receive path.

## Risks / Trade-offs

- Host trigger latency depends on block arrival/network jitter; pre-trigger
  history preserves the event, and the saved window is frame-accurate relative
  to received samples.
- A 5 s pre-trigger history keeps up to ~1,250 block references per board in
  memory; it is bounded by `pre_s` and the ring is only allocated while armed
  or capturing.
- Recorder queue pressure can drop blocks under slow disks; `lost` remains
  visible in counts/summary and the UI/CLI should warn.
- A trigger firing during an in-progress continuous recording is disallowed
  (normal Record and triggered capture are mutually exclusive) or clearly
  guarded to avoid two sessions writing at once; V1 chooses to refuse arming
  while a normal recording is active, with a clear error.
- Triggering from the host cannot replace a hardware comparator for deterministic
  analog-instant guarantees; V2 hardware trigger/multi-board alignment remains
  future work.
