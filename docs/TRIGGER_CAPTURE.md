# Triggered Capture (Host Scope Mode)

Triggered capture records a short, frame-accurate window around an event while
the board keeps streaming normally. V1 is **host-side and single-board**: the
host evaluates analog or DIO conditions on the received v6 frames, keeps a
bounded pre-trigger history from the active board, and saves the pre/post
window through the normal session recorder. No firmware or Protocol v6 change is
required.

## Quick start

From the window (Office-style Capture ribbon):

1. Connect the board and click **Trigger Setup** in the Capture ribbon (or
   **Tools -> Trigger capture setup...**) once to configure source `analog` or
   `dio`, edge (`rising`, `falling`, `either`), threshold/hysteresis or DIO
   mask/value, pre/post durations and mode. The settings persist across
   restarts.
2. Click **Arm Trigger** directly in the ribbon. No dialog opens; the status
   bar shows `trig=arming` until the pre-trigger history is filled, then
   `trig=armed`, and the button becomes **Cancel Trigger**.
3. Produce the event. The status goes `trig=triggered` -> `trig=saving` ->
   `trig=complete` (or `trig=incomplete` on failure), the trend shows a
   vertical trigger marker, and the console prints the saved session folder.
   The button returns to **Arm Trigger** for the next run.

The Capture ribbon Output group shows the current capture folder; use **Save
Folder** to pick a different output folder (default is
`Documents\STM32-DAQ\captures`). The Format selector offers `CSV (beta)` or
`.daq (binary)`; triggered captures work with either format and can be opened
offline in the capture viewer (`daq view` or File -> Open capture in viewer...).

From the console:

```text
trigger source analog A0
trigger edge rising
trigger level 2048
trigger hysteresis 16
trigger pre 0.5
trigger post 0.1
trigger timeout 10
trigger arm
trigger status
trigger cancel
```

From the CLI:

```bat
daq capture --board 192.168.1.50 --out D:\runs ^
  --trigger-source analog --trigger-channel A0 --trigger-edge rising ^
  --trigger-level 2048 --trigger-hysteresis 16 --pre 0.5 --post 0.1 ^
  --trigger-timeout 10
```

DIO mask/value are 16-bit hex values compared as `(DIO & mask) == value`:

```text
trigger source dio 3
trigger edge rising
trigger mask 0008
trigger value 0008
trigger arm
```

or with the CLI shortcut `--trigger-source dio --trigger-bit 3 --trigger-edge
rising`. For the console, `trigger source dio <bit>` sets `mask=value=1<<bit`
and keeps the current edge; `rising` means the masked condition becomes true
(bit high), `falling` means it becomes false (bit high -> low), and `either`
triggers on either transition.

## Check it works

**Easy GUI check in Demo mode**

1. Click **Demo**, then open **Trigger Setup** in the Capture ribbon (or
   **Tools -> Trigger capture setup...**).
2. Select `analog`, channel `A0`, edge `rising`, level `3000`, hysteresis
   `50`, pre `0.5`, post `0.1`, timeout `10`.
3. Click **Arm Trigger** in the Capture ribbon (or **Arm** in the setup
   dialog). The status goes `state=arming` -> `state=armed`; the simulated A0
   triangle eventually crosses 3000 and the dialog/status bar ends at
   `state=complete` with a folder path, and a yellow vertical marker appears on
   the trend.
4. Open the folder (`meta.json` has `"status": "complete"` and a `trigger`
   object; `events.log` has `trigger ...` and `trigger capture complete`).

**DIO check on the bench (DAQ-01 PE0 -> PE8 loopback)**

1. Open **Trigger Setup** (or the ribbon dialog): source `dio`, edge `rising`,
   mask `0100`, value `0100`, pre `0.01`, post `0.01`, timeout `10`; click
   **Arm Trigger** in the ribbon.
2. In **Tools -> Digital I/O** set PE0 (DIO0) to output/high, or run:
   ```bat
   daq dio --board 192.168.1.50 dir 0001
   daq dio --board 192.168.1.50 out 0001
   ```
3. The trigger fires, saves 200 frames, and the row after `trigger.time_s`
   contains `DIO` `0101` (or `0100` depending on the exact bit alignment).
   Reset afterward:
   ```bat
   daq dio --board 192.168.1.50 reset
   ```

**CLI check (scripted or bench)**

```bat
daq capture --board 192.168.1.50 --out D:\runs ^
  --trigger-source analog --trigger-channel A1 --trigger-edge rising ^
  --trigger-level 1000 --trigger-hysteresis 20 --pre 0.01 --post 0.01 ^
  --trigger-timeout 5
```

A complete capture prints `status : complete` and `trigger : state=complete`
and exits 0. If the stream stops before the post window completes, it prints
`status : incomplete`, the folder's `meta.json`/`events.log` records the
failure reason, and the CLI exits non-zero. An unable-to-arm/invalid config
error remains in the dialog (and is echoed to the console) rather than
disappearing on the next status refresh.

## Trigger semantics

- **Analog edges** use raw ADC counts (0-4095). For a rising edge with level `T`
  and hysteresis `H`, a sample at or below `T-H` arms the direction and the
  first sample at or above `T` triggers; falling mirrors this. `either` triggers
  on the first qualifying transition in either direction. The default
  hysteresis is 16 counts.
- **DIO edges** compare every frame's 16-bit DIO word with
  `(word & mask) == value`. `rising` triggers when the condition changes from
  false to true, `falling` from true to false, and `either` on any change. DIO
  triggers require a v6 stream with DIO data; legacy v4/v5 streams reject them
  while analog triggers remain available.
- **Trigger frame:** the first frame satisfying the condition, located inside
  the 40-frame block. The capture window contains
  `round(pre_s * rate_hz)` frames before the trigger frame and
  `max(1, round(post_s * rate_hz))` frames starting at the trigger frame.
- **Pre/post limits:** pre-trigger 0-5 s, post-trigger >0-60 s. Trigger settings
  are validated before arming; invalid input leaves the current configuration
  unchanged.
- **Arming:** with a non-zero pre-trigger the state is `arming` until at least
  `pre_s` of history is available before the evaluation block, then `armed`.
  Early events before history is filled cannot produce a capture missing its
  pre-trigger window.
- **Modes:** `single` does one capture; `repeat` with `count` re-arms after each
  capture once `holdoff` seconds have elapsed and stops after `count` captures.
  Each capture gets its own session folder.
- **Timeout:** `trigger timeout` (CLI `--trigger-timeout`) is the maximum wait
  for a trigger after arming; `0` waits until cancel. It is separate from the
  post-trigger stream-stall timeout (about 1 s without blocks).
- **Conflicts:** arming is refused while a normal recording is active; normal
  recording/capture is refused while a trigger capture is active. Switching or
  disconnecting the active board cancels the armed trigger safely.

## Session output and metadata

Triggered captures use the normal folder and CSV schema:
`data.csv`, `meta.json`, `events.log`. The CSV starts at `time_s=0.0000` for
the first saved frame and slices the pre/post window inside blocks without
changing the columns. Original block `sequence`, original `frame` index within
the block, `tick` and syndrome v6 `DIO` values are preserved. The trigger frame
appears at its capture-relative pre-trigger time.

`meta.json` adds a `trigger` object, for example:

```json
"trigger": {
  "source": "analog",
  "channel": "A0",
  "edge": "rising",
  "threshold": 2048,
  "hysteresis": 16,
  "pre_s": 0.5,
  "post_s": 0.1,
  "mode": "single",
  "count": 1,
  "holdoff_s": 0.0,
  "timeout_s": 10.0,
  "pre_frames": 5000,
  "post_frames": 1000,
  "time_s": 0.5,
  "frame_index": 17,
  "sequence": 1234,
  "board_time_ms": 1234567,
  "state": "complete"
}
```

`events.log` records a `trigger ...` event at the trigger frame and a
`trigger capture complete` event at close. Normal continuous captures have no
required trigger fields and keep their previous behavior.

## Incomplete/failed captures

If the active stream stops, disconnects or stalls (no valid blocks for about
1 s) before the post-trigger window is complete, the partial rows already
received remain readable but the session is marked failed:

```json
"status": "incomplete",
"trigger": {
  "state": "failed",
  "error": "stream stopped before post-trigger window completed"
}
```

`events.log` records `trigger incomplete ...` with the reason. The GUI shows a
red `trig=incomplete` warning, refuses to report success, and the triggered CLI
returns a non-zero exit status. Cancel before any trigger fires creates no
folder.

## V1 limitations

- Host-side triggering has network/block-arrival latency; the saved window is
  frame-accurate relative to received samples. It is not an analog comparator or
  hardware trigger gate.
- Only the single active board is supported; synchronized multi-board triggered
  captures are future work using shared-clock offsets.
- Thresholds are raw ADC counts; engineering-unit thresholds and trigger
  persistence across restarts are out of scope.
- Firmware and Protocol v6 are unchanged; the V6-01 conditional ADC/DIO
  alignment limitation continues to apply.
