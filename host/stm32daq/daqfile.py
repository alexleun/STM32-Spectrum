"""Compact .daq binary capture format.

A session directory keeps the same ``meta.json`` and ``events.log`` as CSV
captures and stores samples in ``data.daq``. The format is a little-endian
record stream:

* file header: magic ``STMDAQF1``, version, header length, flags.
* record header: one type byte and a uint32 payload length.
* type 1 (block): fixed 36-byte block descriptor followed by frame-major
  uint16 payload: selected analog channels followed by one DIO word when
  present. Full blocks and trigger pre/post slices share this record.
* type 2 (event): float64 time_s followed by UTF-8 event text.
* type 3 (anchor): uint64 t0_board_ms followed by float64 started_at.

Every record is length-prefixed, so a crash can leave at most one truncated
tail record; readers stop at that point and keep the complete records before
it. The module is standard-library only; the GUI viewer converts payloads to
numpy arrays when loading a time window.
"""
from __future__ import annotations

import os
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

DAQ_MAGIC = b"STMDAQF1"
DAQ_VERSION = 1
DAQ_FILENAME = "data.daq"

FILE_HEADER_STRUCT = struct.Struct("<8sHHI")
RECORD_HEADER_STRUCT = struct.Struct("<BI")
BLOCK_HEADER_STRUCT = struct.Struct("<dIIIIHHHHHH")
ANCHOR_PAYLOAD_STRUCT = struct.Struct("<Qd")
EVENT_TIME_STRUCT = struct.Struct("<d")

REC_BLOCK = 1
REC_EVENT = 2
REC_ANCHOR = 3

BLOCK_FLAG_TICK_VALID = 0x0001
BLOCK_FLAG_DIO_VALID = 0x0002


class DaqFileError(RuntimeError):
    """Raised when a .daq file is not valid or a record is corrupt."""


@dataclass(frozen=True)
class BlockRef:
    offset: int
    payload_len: int
    time_s: float
    sequence: int
    timestamp_ms: int
    sample_rate_hz: int
    sync_tick: int
    first_frame: int
    frame_count: int
    block_frames: int
    source_channels: int
    logged_channels: int
    flags: int

    @property
    def has_tick(self) -> bool:
        return bool(self.flags & BLOCK_FLAG_TICK_VALID)

    @property
    def has_dio(self) -> bool:
        return bool(self.flags & BLOCK_FLAG_DIO_VALID)

    @property
    def frame_bytes(self) -> int:
        words = self.logged_channels + (1 if self.has_dio else 0)
        return words * 2

    @property
    def end_time_s(self) -> float:
        if self.frame_count <= 0 or self.sample_rate_hz <= 0:
            return self.time_s
        return self.time_s + (self.frame_count - 1) / float(self.sample_rate_hz)


@dataclass(frozen=True)
class DaqIndex:
    path: Path
    file_size: int
    blocks: tuple[BlockRef, ...]
    events: tuple[tuple[float, str], ...]
    anchor: tuple[int, float] | None

    @property
    def duration_s(self) -> float:
        if not self.blocks:
            return 0.0
        return max(ref.end_time_s for ref in self.blocks)


@dataclass(frozen=True)
class DaqBlock:
    ref: BlockRef
    values: tuple[tuple[int, ...], ...]
    dio: tuple[int, ...] | None


class DaqFileWriter:
    """Write a .daq record stream; callers own session metadata/events files."""

    def __init__(self, path: str | Path, *, flush_interval: float = 1.0) -> None:
        self.path = Path(path)
        self.flush_interval = float(flush_interval)
        self._file = None
        self._last_flush = 0.0

    def open(self) -> None:
        if self._file is not None:
            raise DaqFileError("writer already open")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.path, "wb")
        self._file.write(
            FILE_HEADER_STRUCT.pack(
                DAQ_MAGIC, DAQ_VERSION, FILE_HEADER_STRUCT.size, 0
            )
        )
        self._file.flush()
        self._last_flush = time.monotonic()

    def _write_record(self, kind: int, payload: bytes | bytearray) -> None:
        if self._file is None:
            raise DaqFileError("writer is not open")
        self._file.write(RECORD_HEADER_STRUCT.pack(kind, len(payload)))
        self._file.write(payload)

    def _maybe_flush(self, force: bool = False) -> None:
        if self._file is None:
            return
        now = time.monotonic()
        if force or now - self._last_flush >= self.flush_interval:
            self._file.flush()
            self._last_flush = now

    def write_block(
        self,
        time_s: float,
        block,
        indices: list[int] | tuple[int, ...],
        *,
        first_frame: int = 0,
        frame_count: int | None = None,
    ) -> None:
        if self._file is None:
            raise DaqFileError("writer is not open")
        total = len(block.values)
        first = int(first_frame)
        count = total - first if frame_count is None else int(frame_count)
        if first < 0 or count <= 0 or first + count > total:
            raise ValueError("frame range outside block")
        columns = tuple(int(index) for index in indices)
        if not columns:
            raise ValueError("at least one channel is required for a .daq block")
        max_column = len(block.values[0])
        if any(index < 0 or index >= max_column for index in columns):
            raise ValueError("logged channel index outside block")
        has_dio = block.dio is not None and len(block.dio) >= first + count
        flags = 0
        if block.sync_tick is not None:
            flags |= BLOCK_FLAG_TICK_VALID
        if has_dio:
            flags |= BLOCK_FLAG_DIO_VALID
        payload = bytearray(
            BLOCK_HEADER_STRUCT.pack(
                float(time_s),
                int(block.sequence) & 0xFFFFFFFF,
                int(block.timestamp_ms) & 0xFFFFFFFF,
                int(block.sample_rate_hz) & 0xFFFFFFFF,
                0 if block.sync_tick is None else int(block.sync_tick) & 0xFFFFFFFF,
                first,
                count,
                total,
                int(block.channels),
                len(columns),
                flags,
            )
        )
        words = len(columns) + (1 if has_dio else 0)
        pack_frame = struct.Struct("<" + "H" * words).pack
        for index in range(first, first + count):
            frame = block.values[index]
            row = [int(frame[column]) & 0xFFFF for column in columns]
            if has_dio:
                row.append(int(block.dio[index]) & 0xFFFF)
            payload.extend(pack_frame(*row))
        self._write_record(REC_BLOCK, payload)
        self._maybe_flush()

    def write_event(self, time_s: float, text: str) -> None:
        payload = EVENT_TIME_STRUCT.pack(float(time_s)) + str(text).encode("utf-8")
        self._write_record(REC_EVENT, payload)
        self._maybe_flush(force=True)

    def write_anchor(self, t0_board_ms: int, started_at: float) -> None:
        payload = ANCHOR_PAYLOAD_STRUCT.pack(int(t0_board_ms) & 0xFFFFFFFFFFFFFFFF, float(started_at))
        self._write_record(REC_ANCHOR, payload)
        self._maybe_flush(force=True)

    def flush(self) -> None:
        if self._file is not None:
            self._file.flush()
            self._last_flush = time.monotonic()

    def close(self) -> None:
        if self._file is not None:
            self._file.flush()
            self._file.close()
            self._file = None


def _read_file_header(handle) -> tuple[int, int]:
    raw = handle.read(FILE_HEADER_STRUCT.size)
    if len(raw) < FILE_HEADER_STRUCT.size:
        raise DaqFileError("not a .daq file: file is too short")
    magic, version, header_len, flags = FILE_HEADER_STRUCT.unpack(raw)
    if magic != DAQ_MAGIC:
        raise DaqFileError("not a .daq file (bad magic)")
    if version != DAQ_VERSION:
        raise DaqFileError(f"unsupported .daq version {version}")
    if header_len < FILE_HEADER_STRUCT.size:
        raise DaqFileError("invalid .daq header length")
    if header_len > FILE_HEADER_STRUCT.size:
        handle.seek(header_len - FILE_HEADER_STRUCT.size, os.SEEK_CUR)
    return version, flags


def scan_daq(path: str | Path) -> DaqIndex:
    """Index record offsets, events and anchor without loading frame payloads."""
    source = Path(path)
    file_size = source.stat().st_size
    blocks: list[BlockRef] = []
    events: list[tuple[float, str]] = []
    anchor: tuple[int, float] | None = None
    with open(source, "rb") as handle:
        _read_file_header(handle)
        while True:
            position = handle.tell()
            record = handle.read(RECORD_HEADER_STRUCT.size)
            if len(record) < RECORD_HEADER_STRUCT.size:
                break
            kind, length = RECORD_HEADER_STRUCT.unpack(record)
            payload_start = handle.tell()
            payload_end = payload_start + length
            if payload_end > file_size:
                break  # crash/truncated final record: keep complete records
            if kind == REC_BLOCK:
                if length < BLOCK_HEADER_STRUCT.size:
                    raise DaqFileError("corrupt .daq block record")
                raw = handle.read(BLOCK_HEADER_STRUCT.size)
                (
                    time_s,
                    sequence,
                    timestamp_ms,
                    rate_hz,
                    sync_tick,
                    first_frame,
                    frame_count,
                    block_frames,
                    source_channels,
                    logged_channels,
                    flags,
                ) = BLOCK_HEADER_STRUCT.unpack(raw)
                if logged_channels <= 0 or frame_count <= 0:
                    raise DaqFileError("corrupt .daq block dimensions")
                ref = BlockRef(
                    offset=position,
                    payload_len=length,
                    time_s=time_s,
                    sequence=sequence,
                    timestamp_ms=timestamp_ms,
                    sample_rate_hz=rate_hz,
                    sync_tick=sync_tick,
                    first_frame=first_frame,
                    frame_count=frame_count,
                    block_frames=block_frames,
                    source_channels=source_channels,
                    logged_channels=logged_channels,
                    flags=flags,
                )
                expected = BLOCK_HEADER_STRUCT.size + frame_count * ref.frame_bytes
                if length < expected:
                    raise DaqFileError("corrupt .daq block payload length")
                blocks.append(ref)
                handle.seek(payload_end)
            elif kind == REC_EVENT:
                raw = handle.read(length)
                if len(raw) >= EVENT_TIME_STRUCT.size:
                    (time_s,) = EVENT_TIME_STRUCT.unpack_from(raw, 0)
                    text = raw[EVENT_TIME_STRUCT.size :].decode("utf-8", errors="replace")
                    events.append((time_s, text))
                handle.seek(payload_end)
            elif kind == REC_ANCHOR:
                raw = handle.read(length)
                if len(raw) >= ANCHOR_PAYLOAD_STRUCT.size:
                    anchor = ANCHOR_PAYLOAD_STRUCT.unpack_from(raw, 0)
                handle.seek(payload_end)
            else:
                handle.seek(payload_end)
    return DaqIndex(
        path=source,
        file_size=file_size,
        blocks=tuple(blocks),
        events=tuple(events),
        anchor=anchor,
    )


def iter_block_payloads(path: str | Path, refs: list[BlockRef] | tuple[BlockRef, ...]) -> Iterator[tuple[BlockRef, bytes]]:
    """Yield ``(ref, frame_bytes)`` for block refs, opening the file once."""
    with open(path, "rb") as handle:
        for ref in refs:
            handle.seek(ref.offset)
            record = handle.read(RECORD_HEADER_STRUCT.size)
            if len(record) < RECORD_HEADER_STRUCT.size:
                break
            kind, length = RECORD_HEADER_STRUCT.unpack(record)
            if kind != REC_BLOCK:
                continue
            payload = handle.read(length)
            if len(payload) < length:
                break
            yield ref, payload[BLOCK_HEADER_STRUCT.size :]


def decode_block_frames(ref: BlockRef, frame_bytes: bytes) -> DaqBlock:
    stride = ref.frame_bytes
    if stride <= 0 or len(frame_bytes) < ref.frame_count * stride:
        raise DaqFileError("short .daq frame payload")
    words = ref.logged_channels + (1 if ref.has_dio else 0)
    unpack = struct.Struct("<" + "H" * words).unpack_from
    values: list[tuple[int, ...]] = []
    dio: list[int] = []
    for index in range(ref.frame_count):
        row = unpack(frame_bytes, index * stride)
        values.append(tuple(row[: ref.logged_channels]))
        if ref.has_dio:
            dio.append(row[ref.logged_channels])
    return DaqBlock(ref=ref, values=tuple(values), dio=tuple(dio) if ref.has_dio else None)


def iter_blocks(path: str | Path) -> Iterator[DaqBlock]:
    """Yield fully decoded blocks (useful for tests and export tools)."""
    index = scan_daq(path)
    for ref, payload in iter_block_payloads(path, index.blocks):
        yield decode_block_frames(ref, payload)
