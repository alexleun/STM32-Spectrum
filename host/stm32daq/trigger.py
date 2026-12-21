"""Host-side triggered capture (scope mode).

The trigger is evaluated on received v6 ``SampleBlock`` frames in the host. A
bounded history ring supplies frame-accurate pre-trigger data; the triggered
window is written through the normal session recorder while every sample in the
display buffer and on the wire remains unchanged.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Callable, Sequence

from .client import SampleBlock
from .session import Session, SessionError

EDGES = ("rising", "falling", "either")
MODES = ("single", "repeat")
STATES = ("idle", "arming", "armed", "triggered", "saving", "complete", "incomplete")
BUSY_STATES = ("arming", "armed", "triggered", "saving")
TERMINAL_STATES = ("complete", "incomplete")
MAX_PRE_S = 5.0
MAX_POST_S = 60.0
DEFAULT_STALL_TIMEOUT_S = 1.0


class TriggerError(RuntimeError):
    """Raised for invalid trigger configuration or state transitions."""


def _int_field(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TriggerError(f"trigger {name} must be an integer")
    return int(value)


def _float_field(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TriggerError(f"trigger {name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise TriggerError(f"trigger {name} must be finite")
    return number


@dataclass(frozen=True)
class TriggerConfig:
    source: str = "analog"
    channel: str = "A0"
    edge: str = "rising"
    threshold: int = 2048
    hysteresis: int = 16
    mask: int = 0x0001
    value: int = 0x0001
    pre_s: float = 0.5
    post_s: float = 0.1
    mode: str = "single"
    count: int = 1
    holdoff_s: float = 0.0
    timeout_s: float = 0.0

    def validate(
        self,
        channels: Sequence[str] | None = None,
        *,
        has_dio: bool = True,
    ) -> "TriggerConfig":
        source = str(self.source).lower()
        if source not in ("analog", "dio"):
            raise TriggerError("trigger source must be analog or dio")
        edge = str(self.edge).lower()
        if edge not in EDGES:
            raise TriggerError("trigger edge must be rising, falling or either")
        mode = str(self.mode).lower()
        if mode not in MODES:
            raise TriggerError("trigger mode must be single or repeat")

        threshold = _int_field(self.threshold, "level")
        hysteresis = _int_field(self.hysteresis, "hysteresis")
        mask = _int_field(self.mask, "mask")
        value = _int_field(self.value, "value")
        if not 1 <= mask <= 0xFFFF:
            raise TriggerError("trigger mask must be 0001-ffff")
        if not 0 <= value <= 0xFFFF:
            raise TriggerError("trigger value must be 0000-ffff")
        if not 0 <= threshold <= 4095:
            raise TriggerError("trigger level must be 0-4095 counts")
        if not 0 <= hysteresis <= 4095:
            raise TriggerError("trigger hysteresis must be 0-4095 counts")
        if source == "analog":
            if channels is not None and self.channel not in list(channels):
                raise TriggerError(f"unknown trigger channel {self.channel!r}")
        else:
            if not has_dio:
                raise TriggerError("DIO trigger requires protocol v6 DIO data")
            value &= mask

        pre_s = _float_field(self.pre_s, "pre")
        post_s = _float_field(self.post_s, "post")
        holdoff_s = _float_field(self.holdoff_s, "holdoff")
        timeout_s = _float_field(self.timeout_s, "timeout")
        if not 0.0 <= pre_s <= MAX_PRE_S:
            raise TriggerError(f"trigger pre must be 0-{MAX_PRE_S:g} s")
        if not 0.0 < post_s <= MAX_POST_S:
            raise TriggerError(f"trigger post must be >0 and <= {MAX_POST_S:g} s")
        if holdoff_s < 0.0:
            raise TriggerError("trigger holdoff must be non-negative")
        if timeout_s < 0.0:
            raise TriggerError("trigger timeout must be non-negative")
        count = _int_field(self.count, "count")
        if count < 1:
            raise TriggerError("trigger count must be >= 1")
        if mode == "single":
            count = 1
        return replace(
            self,
            source=source,
            channel=str(self.channel),
            edge=edge,
            threshold=threshold,
            hysteresis=hysteresis,
            mask=mask,
            value=value,
            pre_s=pre_s,
            post_s=post_s,
            mode=mode,
            count=count,
            holdoff_s=holdoff_s,
            timeout_s=timeout_s,
        )

    def as_dict(self) -> dict:
        data = {
            "source": self.source,
            "edge": self.edge,
            "pre_s": self.pre_s,
            "post_s": self.post_s,
            "mode": self.mode,
            "count": self.count,
            "holdoff_s": self.holdoff_s,
            "timeout_s": self.timeout_s,
        }
        if self.source == "analog":
            data.update(
                channel=self.channel,
                threshold=self.threshold,
                hysteresis=self.hysteresis,
            )
        else:
            data.update(mask=self.mask, value=self.value)
        return data

    @classmethod
    def from_dict(cls, data: object) -> "TriggerConfig":
        if not isinstance(data, dict):
            raise TriggerError("trigger config must be an object")
        allowed = {item.name for item in fields(cls)}
        values = {key: value for key, value in data.items() if key in allowed}
        try:
            config = cls(**values)
        except TypeError as exc:
            raise TriggerError(f"invalid trigger config: {exc}") from exc
        return config.validate()


class TriggerEvaluator:
    """Frame-level analog/DIO edge detector with reset per armed capture."""

    def __init__(self, config: TriggerConfig, *, channel_index: int = 0) -> None:
        self.config = config
        self.channel_index = int(channel_index)
        self.reset()

    def reset(self) -> None:
        self._rising_ready = False
        self._falling_ready = False
        self._dio_prev: bool | None = None

    def scan(self, block: SampleBlock) -> int | None:
        if self.config.source == "analog":
            return self._scan_analog(block)
        return self._scan_dio(block)

    def _scan_analog(self, block: SampleBlock) -> int | None:
        threshold = self.config.threshold
        low_arm = threshold - self.config.hysteresis
        high_arm = threshold + self.config.hysteresis
        edge = self.config.edge
        index = self.channel_index
        for frame_index, frame in enumerate(block.values):
            sample = int(frame[index])
            if edge in ("rising", "either") and self._rising_ready and sample >= threshold:
                return frame_index
            if edge in ("falling", "either") and self._falling_ready and sample <= threshold:
                return frame_index
            if sample <= low_arm:
                self._rising_ready = True
            if sample >= high_arm:
                self._falling_ready = True
        return None

    def _scan_dio(self, block: SampleBlock) -> int | None:
        if block.dio is None or len(block.dio) < len(block.values):
            raise TriggerError("DIO trigger requires protocol v6 DIO data")
        mask = self.config.mask
        value = self.config.value
        edge = self.config.edge
        for frame_index, word in enumerate(block.dio[: len(block.values)]):
            truth = (int(word) & mask) == value
            if self._dio_prev is not None:
                if edge == "rising" and not self._dio_prev and truth:
                    return frame_index
                if edge == "falling" and self._dio_prev and not truth:
                    return frame_index
                if edge == "either" and self._dio_prev != truth:
                    return frame_index
            self._dio_prev = truth
        return None


def _frame_time_s(block: SampleBlock, frame_index: int) -> float:
    return block.timestamp_ms / 1000.0 + frame_index / block.sample_rate_hz


@dataclass(frozen=True)
class TriggerStatus:
    state: str = "idle"
    message: str = ""
    error: str = ""
    folder: Path | None = None
    captures: int = 0
    config: dict = field(default_factory=dict)
    trigger_time_s: float | None = None
    trigger_sequence: int | None = None
    trigger_frame_index: int | None = None
    trigger_board_time_ms: int | None = None
    folders: tuple[Path, ...] = ()

    def snapshot(self) -> dict:
        return {
            "state": self.state,
            "message": self.message,
            "error": self.error,
            "folder": str(self.folder) if self.folder is not None else None,
            "captures": self.captures,
            "config": dict(self.config),
            "trigger_time_s": self.trigger_time_s,
            "trigger_sequence": self.trigger_sequence,
            "trigger_frame_index": self.trigger_frame_index,
            "trigger_board_time_ms": self.trigger_board_time_ms,
            "folders": [str(path) for path in self.folders],
        }


@dataclass
class _ActiveCapture:
    origin_time_s: float
    trigger_time_s: float
    post_remaining: int
    trigger_meta: dict
    folder: Path
    started_at: float


class TriggerEngine:
    """Host-side trigger evaluator, history ring and capture coordinator."""

    def __init__(
        self,
        client,
        session: Session,
        *,
        on_status: Callable[[TriggerStatus], None] | None = None,
        on_capture: Callable[[dict], None] | None = None,
        stall_timeout_s: float = DEFAULT_STALL_TIMEOUT_S,
    ) -> None:
        self.client = client
        self.session = session
        self.on_status = on_status
        self.on_capture = on_capture
        self.stall_timeout_s = max(0.05, float(stall_timeout_s))
        self._lock = threading.RLock()
        self._state = "idle"
        self._message = ""
        self._error = ""
        self._config: TriggerConfig | None = None
        self._config_dict: dict = {}
        self._evaluator: TriggerEvaluator | None = None
        self._channel_index = 0
        self._history: deque[SampleBlock] = deque()
        self._history_frames = 0
        self._subscribed = False
        self._arm_started = 0.0
        self._last_block_at = 0.0
        self._rearm_after: float | None = None
        self._captures = 0
        self._folders: list[Path] = []
        self._summaries: list[dict] = []
        self._last_summary: dict | None = None
        self._current: _ActiveCapture | None = None
        self._arm_channels: list[str] | None = None
        self._arm_clock: dict | None = None
        self._run_name = ""
        self._operator = ""
        self._note = ""

    # -- public state ------------------------------------------------------

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._state in BUSY_STATES

    @property
    def config(self) -> TriggerConfig | None:
        with self._lock:
            return self._config

    @property
    def folders(self) -> tuple[Path, ...]:
        with self._lock:
            return tuple(self._folders)

    @property
    def summaries(self) -> tuple[dict, ...]:
        with self._lock:
            return tuple(self._summaries)

    @property
    def last_summary(self) -> dict | None:
        with self._lock:
            return self._last_summary

    def status(self) -> TriggerStatus:
        with self._lock:
            return self._status_locked()

    def snapshot(self) -> dict:
        return self.status().snapshot()

    # -- lifecycle ---------------------------------------------------------

    def arm(
        self,
        config: TriggerConfig,
        *,
        channels: list[str] | None = None,
        clock: dict | None = None,
        run_name: str = "",
        operator: str = "",
        note: str = "",
    ) -> TriggerStatus:
        emit: TriggerStatus | None = None
        with self._lock:
            if self._state in BUSY_STATES:
                raise TriggerError("trigger capture is already active")
            if self.session.recording:
                raise TriggerError("stop the active recording before arming a trigger")
            device = getattr(self.client, "device", None)
            if device is None:
                raise TriggerError("connect to a board before arming a trigger")
            has_dio = getattr(device, "proto", 0) >= 6
            validated = config.validate(device.names, has_dio=has_dio)
            self._config = validated
            self._config_dict = validated.as_dict()
            self._channel_index = (
                list(device.names).index(validated.channel)
                if validated.source == "analog"
                else 0
            )
            self._evaluator = TriggerEvaluator(validated, channel_index=self._channel_index)
            self._history.clear()
            self._history_frames = 0
            self._captures = 0
            self._folders = []
            self._summaries = []
            self._last_summary = None
            self._current = None
            self._error = ""
            self._rearm_after = None
            self._arm_channels = list(channels) if channels is not None else None
            self._arm_clock = dict(clock) if clock else None
            self._run_name = run_name
            self._operator = operator
            self._note = note
            now = time.monotonic()
            self._arm_started = now
            self._last_block_at = now
            if validated.pre_s <= 0.0:
                self._state = "armed"
                self._message = "armed"
            else:
                self._state = "arming"
                self._message = "filling pre-trigger history"
            if not self._subscribed:
                self.client.subscribe(self._on_block)
                self._subscribed = True
            emit = self._status_locked()
        self._emit(emit)
        return emit

    def cancel(self) -> TriggerStatus:
        emit: TriggerStatus | None = None
        with self._lock:
            if self._state in ("triggered", "saving") and self._current is not None:
                emit = self._finish_capture_locked(
                    complete=False,
                    reason="capture cancelled before post-trigger window completed",
                )
            elif self._state in BUSY_STATES:
                self._unsubscribe_locked()
                self._current = None
                self._rearm_after = None
                self._state = "idle"
                self._message = "cancelled"
                self._error = ""
                emit = self._status_locked()
            else:
                emit = self._status_locked()
        if emit is not None:
            self._emit(emit)
        return emit if emit is not None else self.status()

    def abort(self, reason: str = "stream stopped") -> TriggerStatus:
        """Abort active capture setup, marking a partial save incomplete."""
        emit: TriggerStatus | None = None
        with self._lock:
            if self._state in ("triggered", "saving") and self._current is not None:
                emit = self._finish_capture_locked(complete=False, reason=reason)
            elif self._state in BUSY_STATES:
                self._unsubscribe_locked()
                self._current = None
                self._rearm_after = None
                self._state = "idle"
                self._message = reason
                self._error = ""
                emit = self._status_locked()
            else:
                emit = self._status_locked()
        if emit is not None:
            self._emit(emit)
        return emit if emit is not None else self.status()

    def poll(self, now: float | None = None) -> TriggerStatus:
        """Check arm timeout and post-trigger stall timeout without a block."""
        emit: TriggerStatus | None = None
        with self._lock:
            stamp = time.monotonic() if now is None else float(now)
            config = self._config
            if config is None:
                return self._status_locked()
            if self._state in ("arming", "armed"):
                if config.timeout_s > 0.0 and stamp - self._arm_started >= config.timeout_s:
                    self._unsubscribe_locked()
                    self._state = "idle"
                    self._message = "trigger timed out"
                    self._error = "trigger timeout"
                    emit = self._status_locked()
            elif self._state in ("triggered", "saving") and self._current is not None:
                if (
                    self._current.post_remaining > 0
                    and stamp - self._last_block_at >= self.stall_timeout_s
                ):
                    emit = self._finish_capture_locked(
                        complete=False,
                        reason="stream stalled before post-trigger window completed",
                    )
            if emit is None:
                emit = self._status_locked()
        self._emit(emit)
        return emit

    # -- block path --------------------------------------------------------

    def _on_block(self, block: SampleBlock) -> None:
        try:
            self.handle_block(block)
        except Exception as exc:  # keep the receive thread's other subscribers alive
            with self._lock:
                if self._state in ("triggered", "saving") and self._current is not None:
                    emit = self._finish_capture_locked(
                        complete=False, reason=f"trigger evaluation failed: {exc}"
                    )
                else:
                    self._unsubscribe_locked()
                    self._state = "idle"
                    self._message = "trigger stopped"
                    self._error = f"trigger evaluation failed: {exc}"
                    emit = self._status_locked()
            self._emit(emit)

    def handle_block(self, block: SampleBlock) -> None:
        with self._lock:
            if self._state not in BUSY_STATES or not self._subscribed:
                return
            config = self._config
            assert config is not None
            now = time.monotonic()
            self._last_block_at = now
            pre_frames = int(round(config.pre_s * block.sample_rate_hz))

            if self._state == "arming":
                if self._rearm_after is not None and now < self._rearm_after:
                    self._append_history_locked(block, pre_frames)
                    return
                self._rearm_after = None
                if self._history_frames >= pre_frames:
                    self._state = "armed"
                    self._message = "armed"
                    self._emit(self._status_locked())

            if self._state == "arming":
                self._append_history_locked(block, pre_frames)
                return

            if self._state == "armed":
                self._append_history_locked(block, pre_frames)
                assert self._evaluator is not None
                hit = self._evaluator.scan(block)
                if hit is not None:
                    self._start_capture_locked(block, hit)
                return

            if self._state in ("triggered", "saving") and self._current is not None:
                self._append_history_locked(block, pre_frames)
                current = self._current
                take = min(current.post_remaining, block.frames)
                if take > 0:
                    time_s = _frame_time_s(block, 0) - current.origin_time_s
                    self.session.write_trigger_slice(time_s, block, 0, take)
                    current.post_remaining -= take
                if current.post_remaining <= 0:
                    self._finish_capture_locked(complete=True)
                return

    # -- internals ---------------------------------------------------------

    def _append_history_locked(self, block: SampleBlock, pre_frames: int) -> None:
        self._history.append(block)
        self._history_frames += block.frames
        while len(self._history) > 1:
            prior_frames = self._history_frames - block.frames
            oldest = self._history[0]
            if prior_frames - oldest.frames >= pre_frames:
                self._history.popleft()
                self._history_frames -= oldest.frames
            else:
                break

    def _pre_slices(
        self, current: SampleBlock, trigger_index: int, pre_frames: int
    ) -> list[tuple[SampleBlock, int, int]]:
        if pre_frames <= 0:
            return []
        if pre_frames <= trigger_index:
            return [(current, trigger_index - pre_frames, pre_frames)]
        need = pre_frames - trigger_index
        back: list[tuple[SampleBlock, int, int]] = []
        if trigger_index > 0:
            back.append((current, 0, trigger_index))
        blocks = list(self._history)
        if blocks and blocks[-1] is current:
            previous = reversed(blocks[:-1])
        else:
            previous = reversed(blocks)
        for prev in previous:
            if need <= 0:
                break
            take = min(need, prev.frames)
            back.append((prev, prev.frames - take, take))
            need -= take
        if need > 0:
            raise TriggerError("insufficient pre-trigger history")
        back.reverse()
        return back

    def _start_capture_locked(self, block: SampleBlock, trigger_index: int) -> TriggerStatus | None:
        config = self._config
        assert config is not None
        rate = float(block.sample_rate_hz)
        pre_frames = int(round(config.pre_s * rate))
        post_frames = max(1, int(round(config.post_s * rate)))
        parts = self._pre_slices(block, trigger_index, pre_frames)
        if parts:
            first_block, first_index, _count = parts[0]
            origin_time_s = _frame_time_s(first_block, first_index)
        else:
            origin_time_s = _frame_time_s(block, trigger_index)
        trigger_abs = _frame_time_s(block, trigger_index)
        trigger_time_s = max(0.0, trigger_abs - origin_time_s)
        started_at = time.time()
        capture_t0_ms = int(round(origin_time_s * 1000.0))

        trigger_meta = config.as_dict()
        trigger_meta.update(
            pre_frames=pre_frames,
            post_frames=post_frames,
            time_s=round(trigger_time_s, 6),
            frame_index=int(trigger_index),
            sequence=int(block.sequence),
            board_time_ms=int(round(trigger_abs * 1000.0)),
            state="saving",
        )
        try:
            folder = self.session.start_triggered(
                capture_t0_ms=capture_t0_ms,
                started_at=started_at,
                trigger=trigger_meta,
                run_name=self._run_name,
                operator=self._operator,
                note=self._note,
                channels=self._arm_channels,
                clock=self._arm_clock,
            )
        except SessionError as exc:
            self._unsubscribe_locked()
            self._state = "idle"
            self._message = "trigger capture start failed"
            self._error = str(exc)
            status = self._status_locked()
            self._emit(status)
            return status

        self.session.record_trigger_event(
            round(trigger_time_s, 6),
            f"trigger {self._describe_trigger(config)} "
            f"sequence={block.sequence} frame={trigger_index}",
        )
        for part_block, part_start, part_count in parts:
            time_s = _frame_time_s(part_block, part_start) - origin_time_s
            self.session.write_trigger_slice(time_s, part_block, part_start, part_count)

        # The trigger frame starts the post-trigger window.
        remaining = post_frames
        take = min(remaining, block.frames - trigger_index)
        self.session.write_trigger_slice(
            trigger_abs - origin_time_s, block, trigger_index, take
        )
        remaining -= take

        current = _ActiveCapture(
            origin_time_s=origin_time_s,
            trigger_time_s=trigger_time_s,
            post_remaining=remaining,
            trigger_meta=trigger_meta,
            folder=folder,
            started_at=started_at,
        )
        self._current = current
        self._state = "triggered"
        self._message = f"triggered at sequence {block.sequence} frame {trigger_index}"
        self._emit(self._status_locked())
        self._state = "saving"
        self._message = (
            "saving trigger capture"
            if remaining <= 0
            else f"saving trigger capture ({remaining} frames remaining)"
        )
        self._emit(self._status_locked())
        if remaining <= 0:
            return self._finish_capture_locked(complete=True)
        return self._status_locked()

    def _finish_capture_locked(self, *, complete: bool, reason: str = "") -> TriggerStatus:
        current = self._current
        if current is None:
            return self._status_locked()
        self._current = None
        if self._evaluator is not None:
            self._evaluator.reset()
        try:
            if complete:
                self.session.record_trigger_event(
                    round(self.session.elapsed_s, 6), "trigger capture complete"
                )
                summary = self.session.finish_triggered(
                    complete=True,
                    trigger_meta={"state": "complete"},
                )
                self._captures += 1
                self._folders.append(current.folder)
                self._summaries.append(summary)
                self._last_summary = summary
                if self._config is not None and self._config.mode == "repeat":
                    if self._captures < self._config.count:
                        if self._evaluator is not None:
                            self._evaluator.reset()
                        self._state = "arming"
                        self._message = "waiting for holdoff"
                        self._error = ""
                        self._rearm_after = time.monotonic() + self._config.holdoff_s
                        self._arm_started = time.monotonic()
                        emit = self._status_locked()
                        self._emit(emit)
                        self._notify_capture(summary)
                        return emit
                self._unsubscribe_locked()
                self._state = "complete"
                self._message = f"capture complete: {current.folder}"
                self._error = ""
                self._rearm_after = None
                emit = self._status_locked()
                self._emit(emit)
                self._notify_capture(summary)
                return emit
            self.session.record_trigger_event(
                round(self.session.elapsed_s, 6), f"trigger incomplete {reason}"
            )
            summary = self.session.finish_triggered(
                complete=False,
                reason=reason,
                trigger_meta={"state": "failed", "error": reason},
            )
            self._folders.append(current.folder)
            self._summaries.append(summary)
            self._last_summary = summary
            self._unsubscribe_locked()
            self._state = "incomplete"
            self._message = reason
            self._error = reason
            self._rearm_after = None
            emit = self._status_locked()
            self._emit(emit)
            self._notify_capture(summary)
            return emit
        except (SessionError, OSError) as exc:
            self._unsubscribe_locked()
            self._state = "incomplete"
            self._message = "trigger capture finish failed"
            self._error = str(exc)
            emit = self._status_locked()
            self._emit(emit)
            return emit

    def _unsubscribe_locked(self) -> None:
        if self._subscribed:
            try:
                self.client.unsubscribe(self._on_block)
            except (ValueError, AttributeError):
                pass
            self._subscribed = False

    def _status_locked(self) -> TriggerStatus:
        folder = (
            self._current.folder
            if self._current is not None
            else (self._folders[-1] if self._folders else None)
        )
        trigger_time = None
        trigger_sequence = None
        trigger_frame = None
        trigger_board_time = None
        if self._current is not None:
            trigger_time = round(self._current.trigger_time_s, 6)
            trigger_sequence = self._current.trigger_meta.get("sequence")
            trigger_frame = self._current.trigger_meta.get("frame_index")
            trigger_board_time = self._current.trigger_meta.get("board_time_ms")
        elif self._last_summary is not None:
            trig = self._last_summary.get("trigger", {})
            trigger_time = trig.get("time_s")
            trigger_sequence = trig.get("sequence")
            trigger_frame = trig.get("frame_index")
            trigger_board_time = trig.get("board_time_ms")
        return TriggerStatus(
            state=self._state,
            message=self._message,
            error=self._error,
            folder=folder,
            captures=self._captures,
            config=dict(self._config_dict),
            trigger_time_s=trigger_time,
            trigger_sequence=trigger_sequence,
            trigger_frame_index=trigger_frame,
            trigger_board_time_ms=trigger_board_time,
            folders=tuple(self._folders),
        )

    @staticmethod
    def _describe_trigger(config: TriggerConfig) -> str:
        if config.source == "analog":
            return (
                f"analog {config.channel} {config.edge} "
                f"level={config.threshold} hysteresis={config.hysteresis}"
            )
        return (
            f"dio {config.edge} mask={config.mask:04x} value={config.value:04x}"
        )

    def _emit(self, status: TriggerStatus) -> None:
        callback = self.on_status
        if callback is not None:
            try:
                callback(status)
            except Exception:
                pass

    def _notify_capture(self, summary: dict) -> None:
        callback = self.on_capture
        if callback is not None:
            try:
                callback(summary)
            except Exception:
                pass
