"""Recorder: session files behind a sink interface.

The recorder runs on its own thread so neither the socket receive path nor the
UI wait on disk. Data is never dropped silently: a full queue is counted and
surfaced. The default sink writes full-rate CSV plus the ``meta.json`` that makes
the CSV interpretable; a binary sink can be added without touching callers.
"""
from __future__ import annotations

import csv
import json
import os
import queue
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Protocol

from . import __version__
from .client import SampleBlock
from .daqfile import DAQ_FILENAME, DAQ_VERSION, DaqFileWriter


class RecorderError(RuntimeError):
    """Raised when a session cannot be created or written."""


MIN_FREE_BYTES = 100 * 1024 * 1024
CAPTURE_FORMATS = ("csv", "daq")


def validate_capture_format(name: str) -> str:
    value = str(name).strip().lower()
    if value not in CAPTURE_FORMATS:
        available = ", ".join(CAPTURE_FORMATS)
        raise RecorderError(
            f"capture format {name!r} is not supported (available: {available})"
        )
    return value


class Sink(Protocol):
    folder: Path

    def open(self, meta: dict) -> None: ...
    def set_anchor(self, t0_board_ms: int, started_at: float) -> None: ...
    def write(self, time_s: float, block: SampleBlock) -> None: ...
    def write_range(
        self, time_s: float, block: SampleBlock, first_frame: int, frame_count: int
    ) -> None: ...
    def event(self, time_s: float, text: str) -> None: ...
    def close(self, final_meta: dict) -> None: ...


def _stamp(started_at: float) -> str:
    return datetime.fromtimestamp(started_at).strftime("%Y-%m-%d_%H%M%S")


def make_session_folder(root: Path, started_at: float, board: str) -> Path:
    base = f"{_stamp(started_at)}_{board}"
    candidate = root / base
    suffix = 2
    while candidate.exists():
        candidate = root / f"{base}_{suffix}"
        suffix += 1
    return candidate


def check_free_space(path: Path, minimum: int = MIN_FREE_BYTES) -> None:
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    if free < minimum:
        raise RecorderError(
            f"not enough free space at {path}: {free / 1024 / 1024:.0f} MB available, "
            f"{minimum / 1024 / 1024:.0f} MB required"
        )


class CsvSink:
    """Writes data.csv, meta.json and events.log for one session."""

    def __init__(self, root: Path, *, flush_interval: float = 1.0) -> None:
        self.root = Path(root)
        self.flush_interval = flush_interval
        self.folder: Path | None = None
        self.meta: dict = {}
        self._data = None
        self._events = None
        self._indices: list[int] = []
        self._has_tick = False
        self._has_dio = False
        self._last_flush = 0.0
        self._lock = threading.Lock()

    def open(self, meta: dict) -> None:
        check_free_space(self.root)
        self.meta = json.loads(json.dumps(meta))  # deep copy
        started_at = _parse_started(meta["started_at"])
        self.folder = make_session_folder(self.root, started_at, meta["board"]["address"])
        self.folder.mkdir(parents=True, exist_ok=False)

        self._data = open(self.folder / "data.csv", "w", encoding="utf-8", newline="")
        self._events = open(self.folder / "events.log", "w", encoding="utf-8", newline="")

        columns = meta.get("csv", {}).get("columns") or ["time_s", "sequence", "frame"]
        csv_meta = meta.get("csv", {})
        self._has_tick = "tick" in columns
        self._has_dio = "DIO" in columns
        indices = csv_meta.get("indices")
        if indices is None:
            fixed = (4 if self._has_tick else 3) + (1 if self._has_dio else 0)
            rows = len(csv_meta.get("columns", [])) - fixed
            if rows <= 0:
                rows = int(meta.get("board", {}).get("channels", 0))
            indices = range(max(0, rows))
        self._indices = [int(index) for index in indices]
        csv.writer(self._data).writerow(columns)
        self._data.flush()
        self._write_meta()

    def set_anchor(self, t0_board_ms: int, started_at: float) -> None:
        self.meta["t0_board_ms"] = int(t0_board_ms)
        self.meta["started_at"] = datetime.fromtimestamp(started_at).astimezone().isoformat(
            timespec="seconds"
        )
        self._write_meta()

    def write(self, time_s: float, block: SampleBlock) -> None:
        self.write_range(time_s, block, 0, len(block.values))

    def write_range(
        self, time_s: float, block: SampleBlock, first_frame: int, frame_count: int
    ) -> None:
        assert self._data is not None
        first_frame = int(first_frame)
        frame_count = int(frame_count)
        if (
            first_frame < 0
            or frame_count <= 0
            or first_frame + frame_count > len(block.values)
        ):
            raise ValueError("frame range outside block")
        step = 1.0 / block.sample_rate_hz
        first_tick = None
        if self._has_tick and block.sync_tick is not None:
            first_tick = block.sync_tick - block.frames + 1
        lines = []
        for index in range(first_frame, first_frame + frame_count):
            frame = block.values[index]
            values = ",".join(str(frame[channel]) for channel in self._indices)
            row = f"{time_s + (index - first_frame) * step:.4f},{block.sequence},{index}"
            if self._has_tick:
                tick = "" if first_tick is None else str((first_tick + index) & 0xFFFFFFFF)
                row += f",{tick}"
            row += f",{values}"
            if self._has_dio:
                if block.dio is not None and index < len(block.dio):
                    row += f",{block.dio[index]:04x}"
                else:
                    row += ","
            lines.append(row + "\n")
        self._data.write("".join(lines))

        now = time.monotonic()
        if now - self._last_flush >= self.flush_interval:
            self._data.flush()
            self._last_flush = now

    def event(self, time_s: float, text: str) -> None:
        assert self._events is not None
        self._events.write(f"{time_s:.4f} {text}\n")
        self._events.flush()

    def close(self, final_meta: dict) -> None:
        if self._data is not None:
            self._data.flush()
            self._data.close()
            self._data = None
        if self._events is not None:
            self._events.flush()
            self._events.close()
            self._events = None
        self.meta.update(final_meta)
        self._write_meta()

    def _write_meta(self) -> None:
        assert self.folder is not None
        with self._lock:
            self.meta["app"] = {"name": "stm32daq", "version": __version__}
            temporary = self.folder / "meta.json.tmp"
            temporary.write_text(json.dumps(self.meta, indent=2), encoding="utf-8")
            os.replace(temporary, self.folder / "meta.json")


class DaqSink:
    """Writes data.daq, meta.json and events.log for one session."""

    def __init__(self, root: Path, *, flush_interval: float = 1.0) -> None:
        self.root = Path(root)
        self.flush_interval = flush_interval
        self.folder: Path | None = None
        self.meta: dict = {}
        self._events = None
        self._writer: DaqFileWriter | None = None
        self._indices: list[int] = []
        self._lock = threading.Lock()

    def open(self, meta: dict) -> None:
        check_free_space(self.root)
        self.meta = json.loads(json.dumps(meta))  # deep copy
        started_at = _parse_started(meta["started_at"])
        self.folder = make_session_folder(self.root, started_at, meta["board"]["address"])
        self.folder.mkdir(parents=True, exist_ok=False)
        self._events = open(self.folder / "events.log", "w", encoding="utf-8", newline="")

        csv_meta = meta.get("csv", {})
        indices = csv_meta.get("indices")
        if indices is None:
            columns = csv_meta.get("columns") or []
            fixed = 3 + (1 if "tick" in columns else 0) + (1 if "DIO" in columns else 0)
            rows = max(0, len(columns) - fixed)
            if rows <= 0:
                rows = int(meta.get("board", {}).get("channels", 0))
            indices = range(rows)
        self._indices = [int(index) for index in indices]
        channels_meta = meta.get("channels", [])
        logged_names = [
            str(channel.get("name", ""))
            for channel in channels_meta
            if channel.get("logged", True)
        ]
        if len(logged_names) != len(self._indices):
            if all(0 <= index < len(channels_meta) for index in self._indices):
                logged_names = [
                    str(channels_meta[index].get("name", f"CH{index}"))
                    for index in self._indices
                ]
            else:
                logged_names = [f"CH{index}" for index in self._indices]
        self.meta["format"] = "daq"
        self.meta["daq"] = {
            "file": DAQ_FILENAME,
            "version": DAQ_VERSION,
            "channels": logged_names,
            "indices": self._indices,
            "encoding": "u16-le",
            "layout": "frame-major analog then optional DIO u16",
        }
        self._writer = DaqFileWriter(
            self.folder / DAQ_FILENAME, flush_interval=self.flush_interval
        )
        self._writer.open()
        self._write_meta()

    def set_anchor(self, t0_board_ms: int, started_at: float) -> None:
        if self._writer is not None:
            self._writer.write_anchor(t0_board_ms, started_at)
        self.meta["t0_board_ms"] = int(t0_board_ms)
        self.meta["started_at"] = datetime.fromtimestamp(started_at).astimezone().isoformat(
            timespec="seconds"
        )
        self._write_meta()

    def write(self, time_s: float, block: SampleBlock) -> None:
        self.write_range(time_s, block, 0, len(block.values))

    def write_range(
        self, time_s: float, block: SampleBlock, first_frame: int, frame_count: int
    ) -> None:
        if self._writer is None:
            raise RecorderError("capture sink is closed")
        self._writer.write_block(
            time_s,
            block,
            self._indices,
            first_frame=int(first_frame),
            frame_count=int(frame_count),
        )

    def event(self, time_s: float, text: str) -> None:
        assert self._events is not None
        if self._writer is not None:
            self._writer.write_event(time_s, text)
        self._events.write(f"{time_s:.4f} {text}\n")
        self._events.flush()

    def close(self, final_meta: dict) -> None:
        if self._writer is not None:
            self._writer.close()
            self._writer = None
        if self._events is not None:
            self._events.flush()
            self._events.close()
            self._events = None
        self.meta.update(final_meta)
        self._write_meta()

    def _write_meta(self) -> None:
        assert self.folder is not None
        with self._lock:
            self.meta["app"] = {"name": "stm32daq", "version": __version__}
            temporary = self.folder / "meta.json.tmp"
            temporary.write_text(json.dumps(self.meta, indent=2), encoding="utf-8")
            os.replace(temporary, self.folder / "meta.json")


def make_sink(format_name: str, root: Path, *, flush_interval: float = 1.0) -> Sink:
    """Create the configured capture sink."""
    fmt = validate_capture_format(format_name)
    if fmt == "csv":
        return CsvSink(root, flush_interval=flush_interval)
    if fmt == "daq":
        return DaqSink(root, flush_interval=flush_interval)
    raise RecorderError(f"capture format {format_name!r} is not implemented")


def _parse_started(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


class Recorder:
    """Owns a sink and a writer thread."""

    def __init__(self, sink: Sink, *, queue_size: int = 8192) -> None:
        self.sink = sink
        self.queue: queue.Queue = queue.Queue(maxsize=queue_size)
        self.lost = 0
        self.blocks = 0
        self.frames = 0
        self._thread: threading.Thread | None = None
        self._closed = False

    @property
    def folder(self) -> Path:
        return self.sink.folder

    def open(self, meta: dict) -> None:
        self.sink.open(meta)
        self._thread = threading.Thread(target=self._run, name="daq-recorder", daemon=True)
        self._thread.start()

    def set_anchor(self, t0_board_ms: int, started_at: float) -> None:
        self._put(("anchor", t0_board_ms, started_at))

    def submit(self, time_s: float, block: SampleBlock) -> None:
        self._put(("block", time_s, block))

    def submit_range(
        self,
        time_s: float,
        block: SampleBlock,
        first_frame: int,
        frame_count: int,
    ) -> None:
        self._put(("range", time_s, block, int(first_frame), int(frame_count)))

    def event(self, time_s: float, text: str) -> None:
        self._put(("event", time_s, text))

    def _put(self, item: tuple) -> None:
        if self._closed:
            return
        try:
            self.queue.put_nowait(item)
        except queue.Full:
            self.lost += 1

    def _run(self) -> None:
        while True:
            item = self.queue.get()
            try:
                if item is None:
                    break
                kind = item[0]
                if kind == "block":
                    self.sink.write(item[1], item[2])
                    self.blocks += 1
                    self.frames += len(item[2].values)
                elif kind == "range":
                    self.sink.write_range(item[1], item[2], item[3], item[4])
                    self.blocks += 1
                    self.frames += item[4]
                elif kind == "event":
                    self.sink.event(item[1], item[2])
                elif kind == "anchor":
                    self.sink.set_anchor(item[1], item[2])
            finally:
                self.queue.task_done()

    def close(self, final_meta: dict) -> dict:
        if self._closed:
            return final_meta
        self._closed = True
        if self._thread is not None:
            self.queue.put(None)
            self._thread.join(timeout=10.0)
            self._thread = None
        final = dict(final_meta)
        final["recorder"] = {"blocks": self.blocks, "frames": self.frames, "lost": self.lost}
        self.sink.close(final)
        return final
