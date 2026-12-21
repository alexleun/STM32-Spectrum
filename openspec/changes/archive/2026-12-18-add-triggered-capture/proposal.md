# Proposal

## Why

The host currently records continuous streams, so capturing a short transient or
a single event means recording a long file and cutting it afterwards. The
existing v6 stream already carries every analog frame and DIO word at 10 kHz,
and the host already has a full-rate display ring, timeline tracking and a
threaded CSV recorder. Adding host-side triggered capture turns the DAQ into an
event-driven measurement instrument without changing Protocol v6 or firmware.

## What Changes

- Add a pure host trigger engine with frame-level evaluation of:
  - analog threshold edges (rising/falling/either) with hysteresis on any board
    channel;
  - DIO masked-pattern edges (rising/falling/either) from the v6 DIO trailer.
- Support single-shot and repeat captures with holdoff;
  - configurable pre-trigger duration (0 to 5 s) and post-trigger duration;
  - arm state machine (`idle -> arming -> armed -> triggered -> saving` plus
    `complete` / `incomplete` outcomes);
  - trigger position at the exact frame inside a block, not just at packet
    boundaries.
- Save triggered captures as normal session folders (`data.csv`, `meta.json`,
  `events.log`) with frame-accurate pre/post windows, unchanged CSV columns and
  additive `trigger` metadata/events. If the stream stops or stalls before the
  post-trigger window is complete, keep the partial capture but mark it
  incomplete/failed (`meta.json.status="incomplete"`,
  `trigger.state="failed"` with reason), emit an incomplete event, show a GUI
  warning and return a non-zero CLI status.
- Expose the feature through:
  - a GUI Trigger dialog with source/edge/threshold/hysteresis or DIO
    mask/value, pre/post, mode/holdoff/count, Arm/Cancel and live status, plus a
    trigger marker on the active trend;
  - matching `trigger ...` console commands through the shared interpreter;
  - `daq capture` CLI trigger options for scripted captures.
- Add deterministic simulator hooks and regression tests for analog/DIO
  triggers, pre/post windowing, trigger-inside-block placement, metadata/events,
  incomplete captures, GUI/console/CLI parity and legacy capture behavior.
- Add user documentation and a bench verification pass on the active board.

V1 scope is **host-only, single active board, analog + DIO triggers, GUI +
CLI/console**. Out of scope: firmware/hardware trigger input or comparator
gating, simultaneous multi-board triggered captures, Protocol v6 changes,
acquisition-core changes, trigger persistence, and FFT/math channels. The
existing V6-01 conditional alignment limitation remains documented unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: host-side trigger configuration/evaluation, arm/capture state
  machine, GUI/console/CLI trigger control, trigger status/marker and simulator
  test hooks.
- `daq-capture-session`: frame-accurate triggered capture window, additive
  trigger metadata/events, and explicit failed/incomplete capture lifecycle.

## Impact

- New host core: `host/stm32daq/trigger.py` (config, frame-level evaluator,
  bounded pre-trigger block history and capture state).
- Extended host core: `session.py` and `recorder.py` for triggered/range frame
  writing and additive trigger metadata/events; `interp.py` and `cli.py` for
  console/CLI commands.
- GUI: Trigger dialog/status/marker wiring in `host/stm32daq/gui/`.
- Simulator/tests: deterministic analog/DIO trigger hooks in `sim.py` plus new
  trigger, session/recorder, interpreter, CLI and GUI tests.
- Docs: `docs/HOST_APP.md`, a trigger capture guide, README/docs index.
- No firmware, Protocol v6, CSV column schema, `meta.json` existing-field
  format, timeline tracking, or normal continuous-recording behavior changes.
