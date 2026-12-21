# Tasks

## 1. Core trigger engine

- [x] 1.1 Create `host/stm32daq/trigger.py` with validated `TriggerConfig`/`TriggerError` dataclasses and a frame-level evaluator for analog threshold edges (`rising|falling|either` with hysteresis) and DIO masked-pattern edges (`(word & mask) == value`, `rising|falling|either`), including raw-count validation, channel existence checks and rejection of DIO triggers on legacy streams without DIO data; add pure unit tests for edge modes, hysteresis, masked patterns, trigger frame placement and invalid configs

  Done: added `host/stm32daq/trigger.py` with `TriggerConfig.validate()`, `TriggerEvaluator` (analog thresholds/hysteresis and DIO masked patterns), raw-count/mask/value/range checks, channel validation and legacy-DIO refusal; `host/tests/test_trigger.py` covers valid/invalid configs, rising/falling/either edges, hysteresis, masked patterns, missing DIO trailer and frame-level trigger indices.

- [x] 1.2 Implement `TriggerEngine` with a bounded pre-trigger `SampleBlock` history ring, `idle/arming/armed/triggered/saving/complete/incomplete` state machine, active-board binding, single/repeat modes with count and holdoff, stream-stall timeout and cancel/disconnect cleanup; verify pre-trigger history fills before `armed`, no folder is created before trigger, and switching/disconnecting the active board cancels safely

  Done: `TriggerEngine` subscribes on arm, retains a bounded block-reference history ring, waits for pre-trigger history before `armed`, tracks `triggered/saving/complete/incomplete`, supports repeat/count/holdoff, arm timeout, 1 s post-trigger stall timeout, cancel/abort/unsubscribe cleanup and stored per-capture summaries/folders. Tests cover arming, cancel-before-trigger (no folder), arm timeout, abort/stall incomplete captures, repeat holdoff/count, and GUI active-board switch/disconnect cancellation; receiver path submits work to the recorder thread rather than writing disk inline.

- [x] 1.3 Add recorder/session range-write support for frame-accurate windows (partial first/last blocks) preserving original `sequence`, original `frame` index, per-frame `tick`/DIO and capture-relative `time_s`; ensure full-block continuous writes are unchanged and add unit tests for frame slicing at block boundaries and inside blocks

  Done: added `CsvSink.write_range()`/`Recorder.submit_range()` with original `frame` indices, per-frame `tick`/DIO and explicit capture-relative time; existing `write()` delegates to full-range range write so continuous output is byte-for-byte compatible. Unit tests cover an inside-block slice (`test_csv_sink_write_range_preserves_frame_indices_and_times`) and engine windows spanning multiple blocks; existing recorder/session tests remain green.

- [x] 1.4 Implement triggered session creation in `Session`/`Recorder` (or a coordinated `TriggeredSession`) so trigger firing opens a normal session folder with pre/post rows, selected logged channels, clock metadata and counts; stop/timeout before post completion keeps partial rows but closes with `status="incomplete"`, `trigger.state="failed"` and reason, and writes a `trigger incomplete ...` event; complete captures close with `status="complete"`, `trigger.state="complete"`, additive `meta.json.trigger` config/time/frame/sequence fields and trigger events

  Done: added `Session.start_triggered()`, `write_trigger_slice()`, `record_trigger_event()`, `finish_triggered()` plus triggered metadata/handling; complete captures close `status="complete"` / `trigger.state="complete"` with config, pre/post frames, `time_s`, original `frame_index`, `sequence` and `board_time_ms`; incomplete captures close `status="incomplete"` / `trigger.state="failed"` with error and `trigger incomplete ...` event; normal `Session.start()/stop()` path unchanged.

- [x] 1.5 Add deterministic simulator test hooks for analog threshold crossings and DIO pattern changes and integration tests through the real `DaqClient` receive path; verify complete single capture, repeat/N-shot with holdoff, frame-accurate pre/post windows, selected-channel subset, v4/v5 analog-only behavior, incomplete capture after stream stop/stall, and legacy normal `Session` recording unchanged

  Done: added `Simulator.inject_analog_pulse()` and `inject_dio_step()` and integrated tests through real `Simulator` + `DaqClient` for analog and DIO complete captures; unit/integration tests cover repeat/N-shot with holdoff, exact pre/post rows and trigger-inside-block placement, selected-channel subset, v5 DIO refusal with analog allowed, abort/stall incomplete captures and unchanged legacy `Session` tests (all host tests green).

## 2. Console and CLI interfaces

- [x] 2.1 Extend `Interpreter` (`interp.py`) with shared `trigger` configuration/status/arm/cancel/timeout commands using the same validation and state machine; reject arming while a normal recording is active, auto-start streaming on `trigger arm` like `capture start`, include trigger state in `status`, update `help`, and add interpreter tests for valid/invalid commands and unchanged capture behavior

  Done: added `Interpreter` trigger config/arm/cancel/status/abort methods and `trigger ...` console commands (`status`, `source`, `edge`, `level`, `hysteresis`, `mask`, `value`, `pre`, `post`, `mode`, `count`, `holdoff`, `timeout`, `arm`, `cancel`), auto-stream on arm, status `trigger=` field and help text, normal/trigger conflict guards, and `test_trigger_interp.py` coverage for configuration, invalid input invariance, v4/v6 DIO behavior, recording conflicts and unchanged capture behavior.

- [x] 2.2 Extend `daq capture` CLI options for triggered capture (analog channel/edge/level/hysteresis or DIO bit/mask/value/edge, pre/post, mode/count/holdoff/timeout, existing channels/out/run metadata flags); block until complete/cancel/timeout, print folder/counts/trigger state, return non-zero for failed/incomplete/invalid captures, and add CLI tests against the simulator for complete and incomplete trigger runs plus unchanged continuous capture tests

  Done: added `--trigger-source`, `--trigger-channel`, `--trigger-edge`, `--trigger-level`, `--trigger-hysteresis`, `--trigger-bit`, `--trigger-mask`, `--trigger-value`, `--pre`, `--post`, `--trigger-mode`, `--trigger-count`, `--holdoff`, `--trigger-timeout` to `daq capture`, with blocking completion/cancel/timeout loop, summary output and non-zero exit for incomplete/invalid/conflicting options; `test_trigger_cli.py` covers analog complete, DIO bit complete, stalled incomplete and invalid/conflicting options; existing continuous CLI tests pass.

## 3. GUI trigger control and status

- [x] 3.1 Add a modeless Trigger dialog/dock in the PySide6 window with fields for analog/DIO source selection, edge, threshold/hysteresis or mask/value, pre/post, mode/count/holdoff/timeout, Arm/Cancel buttons and live state/status/error display using the shared core/interpreter validation; disable or refuse conflicting normal recording and show the saved folder or incomplete warning on completion

  Done: added `host/stm32daq/gui/trigger.py` modeless `TriggerDialog` wired through MainWindow callbacks to shared `Interpreter.set_trigger_config()`/`trigger_arm()`/`trigger_cancel()`, with source-dependent fields, Arm/Cancel/Close, status/error display and field locks while busy; normal recording is refused while a trigger is active (and arming refused while recording); `test_gui_trigger.py` covers fields/source switching, invalid mask, arm/cancel, recording conflict and completion/error status.

- [x] 3.2 Show trigger state in the main window/status (including `arming/armed/triggered/saving/complete/incomplete`) and a vertical trigger marker on the active trend for the triggered capture; refresh the marker/status when switching boards or cancelling and keep normal demo/normal capture workflows unchanged; add offscreen GUI tests for dialog fields/validation, arm/cancel, simulator-triggered complete save, incomplete warning and marker/status behavior

  Done: added Tools → Trigger capture action, `trig=` status-bar label/tooltip with red error styling, 200 ms polling/timeout handling, per-capture console notifications, active-trend `TrendWidget.set_trigger_marker()` vertical marker, board-switch/disconnect abort and marker cleanup; `test_gui_trigger.py` verifies complete simulator capture metadata+marker+status, incomplete stream-stop warning/failed metadata, and switching/disconnecting active board cancellation. Existing GUI suites remain green.

## 4. Documentation and verification

- [x] 4.1 Document triggered capture behavior, trigger semantics/hysteresis, pre/post timing, metadata/events fields, incomplete status, GUI/console/CLI usage and V1 limitations in `docs/HOST_APP.md` and a dedicated trigger capture guide; link from README docs index and update AGENTS/OpenSpec references if needed

  Done: added `docs/TRIGGER_CAPTURE.md` (quick starts, semantics, metadata example, incomplete handling, V1 limitations), updated `docs/HOST_APP.md` (CLI table/examples, Tools row, triggered-capture section, `trig` status row), README doc index, AGENTS docs layout + trigger implementation rules, and packaged-host docs list (`host/packaging/build.py`).

- [x] 4.2 Run full host pytest suite and OpenSpec strict validation; on hardware verify analog-threshold and DIO-triggered captures on the active board (using bench signal/DIO loopback), check frame-accurate pre/post rows and trigger marker/time, verify an interrupted stream marks the capture incomplete/failed, and record bench results in the task notes

  Done: `python -m pytest host\tests` **203 passed**; `openspec validate add-triggered-capture --strict` and `--specs --strict` (8 specs) passed. Hardware bench on DAQ-01 `192.168.1.50`: (1) DIO PE0→PE8 loopback trigger complete, 200 frames, trigger row at 0.0100 s with DIO `0101`; (2) analog A1 rising threshold 1000/hysteresis 20 complete, 200 frames, trigger sequence 429 frame 32 value 1065 at 0.0100 s; (3) DIO-triggered capture stopped before 0.5 s post window with stream STOP finalized by stall timeout as 91 partial frames, `meta.status="incomplete"`, `trigger.state="failed"`, `events.log` `trigger incomplete stream stalled before post-trigger window completed`. DIO reset and streams stopped after bench; marker/metadata verified in real hardware folders under temp `trigger-hw-*`.

## 5. Release hygiene

- [x] 5.1 Once implementation and verification pass, archive the `add-triggered-capture` change and sync the updated `daq-host-app` and `daq-capture-session` specs; keep Protocol v6, firmware, CSV columns and timeline behavior unchanged and report remaining limitations (host trigger latency, V1 single-board scope, V6-01 risk)

  Done: archived `add-triggered-capture` to `openspec/changes/archive/2026-12-18-add-triggered-capture` and synced both modified capability specs; Protocol v6, firmware, CSV columns, existing `meta.json` fields and timeline logic unchanged. Remaining limitations documented: host trigger latency (pre-trigger history preserves event), V1 single-active-board scope, raw-count thresholds/no persistence, and V6-01 conditional ADC/DIO alignment risk.
