"""Capture session: state, wall-clock anchor and markers.

The session owns the recording lifecycle and the mapping from the board's uptime
clock to capture-relative seconds. File output is delegated to a recorder, so a
session can also be driven by a test or a replay without touching the network.
"""
from __future__ import annotations

import socket
import threading
import time
from datetime import datetime
from pathlib import Path

from . import units
from .client import DaqClient, SampleBlock
from .paths import resolve_capture_root
from .recorder import (
    Recorder,
    RecorderError,
    make_sink,
    validate_capture_format,
)
from .timeline import TimelineTracker, describe_event


class SessionError(RuntimeError):
    """Raised on an invalid session state transition."""


def local_address_for(board: str, port: int = 5000) -> str:
    """Best-effort local IPv4 address used to reach the board."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((board, port))
        return str(sock.getsockname()[0])
    except OSError:
        return ""
    finally:
        sock.close()


class Session:
    def __init__(
        self,
        client: DaqClient,
        *,
        capture_root: str | Path | None = None,
        flush_interval: float = 1.0,
        capture_format: str = "csv",
    ) -> None:
        self.client = client
        self.capture_root = resolve_capture_root(str(capture_root) if capture_root else None)
        self.flush_interval = flush_interval
        try:
            self.capture_format = validate_capture_format(capture_format)
        except RecorderError as exc:
            raise SessionError(str(exc)) from exc

        self._lock = threading.Lock()
        self._recorder: Recorder | None = None
        self._recording = False
        self._started_at = 0.0
        self._t0_board: int | None = None
        self._last_time_s = 0.0
        self._expected_seq: int | None = None
        self._blocks = 0
        self._frames = 0
        self._timeline = TimelineTracker()
        self._trigger_mode = False
        self._trigger_meta: dict = {}
        self._trigger_last_sequence: int | None = None
        self._channel_names: dict[str, str] = {}
        self._channel_formats: dict[str, dict] = {}

    # -- state -------------------------------------------------------------

    @property
    def recording(self) -> bool:
        return self._recording

    @property
    def folder(self) -> Path | None:
        return self._recorder.folder if self._recorder is not None else None

    @property
    def started_at(self) -> float:
        return self._started_at

    def set_channel_display(
        self,
        channel_names: dict[str, str] | None = None,
        channel_formats: dict[str, dict] | None = None,
    ) -> None:
        """Set per-canonical-channel display names and calculation overrides.

        Captures keep raw counts and canonical CSV column names; the effective
        display name and linear format are written additively into meta.json so
        offline viewers and analysis tools can reproduce what the operator saw.
        """
        self._channel_names = {
            str(key): str(value).strip()
            for key, value in (channel_names or {}).items()
            if str(value).strip()
        }
        self._channel_formats = {
            str(key): dict(value)
            for key, value in (channel_formats or {}).items()
            if isinstance(value, dict)
        }

    def set_capture_format(self, name: str) -> str:
        try:
            validated = validate_capture_format(name)
        except RecorderError as exc:
            raise SessionError(str(exc)) from exc
        self.capture_format = validated
        return validated

    @property
    def elapsed_s(self) -> float:
        return self._last_time_s

    def time_s(self, board_ms: int) -> float:
        if self._t0_board is None:
            return 0.0
        return (board_ms - self._t0_board) / 1000.0

    # -- lifecycle ---------------------------------------------------------

    def start(
        self,
        *,
        run_name: str = "",
        operator: str = "",
        note: str = "",
        channels: list[str] | None = None,
        clock: dict | None = None,
    ) -> Path:
        with self._lock:
            if self._recording:
                raise SessionError("already recording")
            device = self.client.device
            if device is None:
                raise SessionError("connect to a board before recording")
            selected, indices = self._select_channels(device, channels)

            self._started_at = time.time()
            self._t0_board = None
            self._last_time_s = 0.0
            self._expected_seq = None
            self._blocks = 0
            self._frames = 0
            self._timeline = TimelineTracker()
            self._trigger_mode = False
            self._trigger_meta = {}

            recorder = Recorder(
                make_sink(
                    self.capture_format,
                    self.capture_root,
                    flush_interval=self.flush_interval,
                )
            )
            recorder.open(
                self._build_meta(device, run_name, operator, note, selected, indices, clock)
            )
            self._recorder = recorder
            self._recording = True

        self.client.subscribe(self.ingest)
        return recorder.folder

    def _select_channels(
        self, device, channels: list[str] | None
    ) -> tuple[list[str], list[int]]:
        names = list(device.names)
        if channels is None:
            selected = names
        else:
            wanted = {str(name) for name in channels}
            unknown = wanted - set(names)
            if unknown:
                raise SessionError(
                    "unknown channel(s): " + ", ".join(sorted(unknown))
                )
            selected = [name for name in names if name in wanted]
            if not selected:
                raise SessionError("select at least one channel to log")
        indices = [names.index(name) for name in selected]
        return selected, indices

    def _final_counts(self, stats) -> dict:
        return {
            "blocks": self._blocks,
            "frames": self._frames,
            "invalid_packets": stats.invalid,
            "lost_packets": stats.lost,
            "sync_gaps": self._timeline.gap_events,
            "missing_frames": self._timeline.missing_frames,
            "timeline_unknown": self._timeline.unknown_events,
            "timeline_restarts": self._timeline.restart_events,
        }

    def stop(self) -> dict:
        with self._lock:
            if not self._recording:
                raise SessionError("not recording")
            if self._trigger_mode:
                return self._finish_triggered_locked(
                    complete=False, reason="capture stopped"
                )
            self._recording = False
        self.client.unsubscribe(self.ingest)

        stats = self.client.snapshot()
        final = {
            "status": "complete",
            "t0_board_ms": self._t0_board,
            "duration_s": round(self._last_time_s, 4),
            "counts": self._final_counts(stats),
        }
        assert self._recorder is not None
        summary = self._recorder.close(final)
        self._recorder = None
        return summary

    # -- triggered capture -------------------------------------------------

    def start_triggered(
        self,
        *,
        capture_t0_ms: int,
        started_at: float,
        trigger: dict,
        run_name: str = "",
        operator: str = "",
        note: str = "",
        channels: list[str] | None = None,
        clock: dict | None = None,
    ) -> Path:
        """Open a triggered capture session without subscribing to live blocks.

        The trigger engine owns client subscription and calls
        write_trigger_slice() for the frame-accurate pre/post window.
        """
        with self._lock:
            if self._recording:
                raise SessionError("already recording")
            device = self.client.device
            if device is None:
                raise SessionError("connect to a board before recording")
            selected, indices = self._select_channels(device, channels)

            self._started_at = float(started_at)
            self._t0_board = int(round(capture_t0_ms))
            self._last_time_s = 0.0
            self._expected_seq = None
            self._blocks = 0
            self._frames = 0
            self._timeline = TimelineTracker()
            self._trigger_mode = True
            self._trigger_meta = dict(trigger)
            self._trigger_last_sequence = None

            meta = self._build_meta(device, run_name, operator, note, selected, indices, clock)
            meta["t0_board_ms"] = int(round(capture_t0_ms))
            meta["trigger"] = dict(self._trigger_meta)
            recorder = Recorder(
                make_sink(
                    self.capture_format,
                    self.capture_root,
                    flush_interval=self.flush_interval,
                ),
                queue_size=16384,
            )
            recorder.open(meta)
            self._recorder = recorder
            self._recording = True
            return recorder.folder

    def write_trigger_slice(
        self,
        time_s: float,
        block: SampleBlock,
        first_frame: int,
        frame_count: int,
    ) -> None:
        with self._lock:
            if not self._recording or not self._trigger_mode or self._recorder is None:
                return
            if (
                first_frame < 0
                or frame_count <= 0
                or first_frame + frame_count > len(block.values)
            ):
                raise ValueError("frame range outside block")
            same_block = self._trigger_last_sequence == block.sequence
            if not same_block:
                if self._expected_seq is None:
                    self._expected_seq = (block.sequence + 1) & 0xFFFFFFFF
                else:
                    if block.sequence != self._expected_seq:
                        gap = (block.sequence - self._expected_seq) & 0xFFFFFFFF
                        self._recorder.event(time_s, f"sequence gap {gap} packets")
                    self._expected_seq = (block.sequence + 1) & 0xFFFFFFFF

                timeline_event = self._timeline.update(
                    sync_tick=block.sync_tick,
                    tick_valid=block.sync_tick is not None,
                    frames=block.frames,
                    timestamp_ms=block.timestamp_ms,
                    sequence=block.sequence,
                    sample_rate_hz=block.sample_rate_hz,
                    role=block.role,
                )
                if timeline_event is not None:
                    self._recorder.event(time_s, describe_event(timeline_event))
                self._blocks += 1
                self._trigger_last_sequence = block.sequence

            self._last_time_s = max(
                self._last_time_s,
                float(time_s) + max(0, frame_count - 1) / block.sample_rate_hz,
            )
            self._frames += frame_count
            self._recorder.submit_range(time_s, block, first_frame, frame_count)

    def record_trigger_event(self, time_s: float, text: str) -> None:
        with self._lock:
            if self._recording and self._trigger_mode and self._recorder is not None:
                self._recorder.event(time_s, text)

    def finish_triggered(
        self,
        *,
        complete: bool,
        reason: str = "",
        trigger_meta: dict | None = None,
    ) -> dict:
        with self._lock:
            if not self._recording or not self._trigger_mode:
                raise SessionError("triggered capture is not running")
            return self._finish_triggered_locked(
                complete=complete, reason=reason, trigger_meta=trigger_meta
            )

    def _finish_triggered_locked(
        self,
        *,
        complete: bool,
        reason: str = "",
        trigger_meta: dict | None = None,
    ) -> dict:
        self._recording = False
        self._trigger_mode = False
        stats = self.client.snapshot()
        trigger = dict(self._trigger_meta)
        if trigger_meta:
            trigger.update(trigger_meta)
        trigger["state"] = "complete" if complete else "failed"
        if complete:
            trigger.pop("error", None)
        else:
            trigger["error"] = reason or "triggered capture incomplete"
        final = {
            "status": "complete" if complete else "incomplete",
            "trigger": trigger,
            "t0_board_ms": self._t0_board,
            "duration_s": round(self._last_time_s, 4),
            "counts": self._final_counts(stats),
        }
        assert self._recorder is not None
        summary = self._recorder.close(final)
        self._recorder = None
        return summary

    def mark(self, text: str) -> float:
        with self._lock:
            if not self._recording or self._recorder is None:
                raise SessionError("not recording")
            when = self._last_time_s
            self._recorder.event(when, f"mark {text}")
        return when

    # -- data path ---------------------------------------------------------

    def ingest(self, block: SampleBlock) -> None:
        with self._lock:
            if not self._recording or self._recorder is None:
                return
            if self._t0_board is None:
                self._t0_board = block.timestamp_ms
                self._recorder.set_anchor(self._t0_board, self._started_at)
                self._expected_seq = (block.sequence + 1) & 0xFFFFFFFF
            else:
                assert self._expected_seq is not None
                if block.sequence != self._expected_seq:
                    gap = (block.sequence - self._expected_seq) & 0xFFFFFFFF
                    self._recorder.event(self._last_time_s, f"sequence gap {gap} packets")
                self._expected_seq = (block.sequence + 1) & 0xFFFFFFFF

            timeline_event = self._timeline.update(
                sync_tick=block.sync_tick,
                tick_valid=block.sync_tick is not None,
                frames=block.frames,
                timestamp_ms=block.timestamp_ms,
                sequence=block.sequence,
                sample_rate_hz=block.sample_rate_hz,
                role=block.role,
            )
            if timeline_event is not None:
                self._recorder.event(self._last_time_s, describe_event(timeline_event))

            when = (block.timestamp_ms - self._t0_board) / 1000.0
            self._last_time_s = when
            self._blocks += 1
            self._frames += block.frames
            self._recorder.submit(when, block)

    # -- metadata ----------------------------------------------------------

    def _build_meta(
        self,
        device,
        run_name: str,
        operator: str,
        note: str,
        selected: list[str],
        indices: list[int],
        clock: dict | None = None,
    ) -> dict:
        shared_clock = {
            "role": getattr(device, "clock_role", "standalone"),
            "master": None,
            "armed": False,
            "latched_tick": None,
            "offset_ticks": None,
        }
        if clock:
            shared_clock.update(clock)

        columns = ["time_s", "sequence", "frame"]
        if getattr(device, "proto", 0) >= 5:
            columns.append("tick")
        columns.extend(selected)
        has_dio = getattr(device, "proto", 0) >= 6
        if has_dio:
            columns.append("DIO")

        channel_entries = []
        for desc in device.descriptors:
            override = None
            if desc.name in self._channel_formats:
                override = units.format_from_dict(self._channel_formats[desc.name])
            fmt = override if override is not None else units.default_format(
                desc.scale_uv, desc.unit
            )
            display_name = self._channel_names.get(desc.name) or desc.name
            channel_entries.append(
                {
                    "index": desc.index,
                    "name": desc.name,
                    "display_name": display_name,
                    "unit": desc.unit,
                    "scale_uv": desc.scale_uv,
                    "format": units.format_to_dict(fmt),
                    "format_source": "override" if override is not None else "default",
                    "logged": desc.index in indices,
                }
            )
        meta = {
            "board": {
                "address": self.client.board,
                "identity": device.identity,
                "firmware": device.firmware,
                "proto": device.proto,
                "channels": device.channels,
                "frames": device.frames,
                "rate_hz": device.rate_hz,
            },
            "channels": channel_entries,
            "host": {"address": local_address_for(self.client.board, self.client.control_port)},
            "run": {"name": run_name, "operator": operator, "note": note},
            "started_at": datetime.fromtimestamp(self._started_at)
            .astimezone()
            .isoformat(timespec="seconds"),
            "t0_board_ms": None,
            "status": "recording",
            "clock": shared_clock,
            "csv": {
                "columns": columns,
                "indices": indices,
            },
            "counts": {},
        }
        if has_dio:
            meta["dio"] = {
                "bits": 16,
                "pins": "PE0-PE15",
                "column": "DIO",
                "encoding": "hex4",
            }
        return meta
