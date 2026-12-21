from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from support import make_block

from stm32daq.daqfile import (
    DAQ_FILENAME,
    DAQ_MAGIC,
    DaqFileError,
    DaqFileWriter,
    decode_block_frames,
    iter_block_payloads,
    iter_blocks,
    scan_daq,
)
from stm32daq.recorder import DaqSink


def test_daq_writer_reader_round_trip_with_slices_dio_events_anchor(
    tmp_path: Path,
) -> None:
    path = tmp_path / "data.daq"
    writer = DaqFileWriter(path, flush_interval=0.0)
    writer.open()
    block = replace(
        make_block(sequence=7, timestamp_ms=1000, frames=4, channels=3),
        dio=(0x10, 0x11, 0x12, 0x13),
        sync_tick=280,
    )
    writer.write_block(0.0, block, [0, 2])
    writer.write_block(0.25, block, [0, 2], first_frame=1, frame_count=2)
    writer.write_anchor(1000, 1766299200.0)
    writer.write_event(0.1, "mark hello")
    writer.close()

    index = scan_daq(path)
    assert len(index.blocks) == 2
    assert index.anchor == (1000, 1766299200.0)
    assert index.events == ((0.1, "mark hello"),)
    first, second = index.blocks
    assert first.sequence == 7 and first.sequence == second.sequence
    assert first.time_s == 0.0 and second.time_s == 0.25
    assert first.logged_channels == 2 and first.has_tick and first.has_dio
    assert first.block_frames == 4 and first.frame_count == 4
    assert second.first_frame == 1 and second.frame_count == 2
    assert second.frame_bytes == 6
    assert index.duration_s == pytest.approx(0.25 + 1 / 10000)

    decoded = list(iter_blocks(path))
    assert len(decoded) == 2
    expected_first = tuple((row[0], row[2]) for row in block.values)
    assert decoded[0].values == expected_first
    assert decoded[0].dio == (0x10, 0x11, 0x12, 0x13)
    assert decoded[1].values == expected_first[1:3]
    assert decoded[1].dio == (0x11, 0x12)

    refs = index.blocks
    payloads = list(iter_block_payloads(path, (refs[1],)))
    assert len(payloads) == 1 and payloads[0][0] == refs[1]
    assert decode_block_frames(refs[1], payloads[0][1]).values == decoded[1].values


def test_daq_reader_ignores_truncated_tail_and_rejects_bad_magic(
    tmp_path: Path,
) -> None:
    path = tmp_path / "data.daq"
    writer = DaqFileWriter(path, flush_interval=0.0)
    writer.open()
    block = make_block(sequence=1, timestamp_ms=1000, frames=4, channels=2)
    writer.write_block(0.0, block, [0, 1])
    writer.write_event(0.05, "complete")
    writer.close()
    original = path.read_bytes()

    path.write_bytes(original + b"\x01\x40\x00\x00\x00" + b"\x00" * 10)
    index = scan_daq(path)
    assert len(index.blocks) == 1
    assert len(list(iter_blocks(path))) == 1
    assert index.events[0][1] == "complete"

    bad = tmp_path / "bad.daq"
    bad.write_bytes(b"NOTMAGIC" + b"\x00" * 32)
    with pytest.raises(DaqFileError, match="bad magic"):
        scan_daq(bad)


def _daq_meta() -> dict:
    return {
        "board": {"address": "127.0.0.1", "channels": 3, "rate_hz": 10000, "frames": 40},
        "channels": [
            {"index": 0, "name": "A0", "unit": "V", "scale_uv": 811, "logged": True},
            {"index": 1, "name": "A1", "unit": "V", "scale_uv": 811, "logged": False},
            {"index": 2, "name": "A2", "unit": "V", "scale_uv": 811, "logged": True},
        ],
        "run": {"name": "daq-run", "operator": "bench", "note": "binary"},
        "started_at": "2026-12-21T12:00:00+08:00",
        "status": "recording",
        "csv": {
            "columns": ["time_s", "sequence", "frame", "tick", "A0", "A2", "DIO"],
            "indices": [0, 2],
        },
        "counts": {},
    }


def test_daq_sink_session_layout_metadata_and_crash_tolerance(tmp_path: Path) -> None:
    sink = DaqSink(tmp_path, flush_interval=0.0)
    sink.open(_daq_meta())
    block = replace(
        make_block(sequence=0, timestamp_ms=1000, frames=4, channels=3),
        dio=(1, 2, 3, 4),
        sync_tick=120,
    )
    sink.set_anchor(1000, 1766299200.0)
    sink.write(0.0, block)
    sink.write_range(0.1, block, 1, 2)
    sink.event(0.05, "mark start")
    folder = sink.folder
    assert folder is not None
    sink.close({"status": "complete", "counts": {"frames": 6}})

    assert (folder / DAQ_FILENAME).exists()
    assert (folder / "meta.json").exists()
    assert (folder / "events.log").exists()
    assert not (folder / "data.csv").exists()
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["format"] == "daq"
    assert meta["daq"]["version"] == 1
    assert meta["daq"]["channels"] == ["A0", "A2"]
    assert meta["daq"]["indices"] == [0, 2]
    assert meta["status"] == "complete"
    assert meta["app"]["name"] == "stm32daq"

    index = scan_daq(folder / DAQ_FILENAME)
    assert sum(ref.frame_count for ref in index.blocks) == 6
    decoded = list(iter_blocks(folder / DAQ_FILENAME))
    assert decoded[0].values[0] == (block.values[0][0], block.values[0][2])
    assert decoded[0].dio == (1, 2, 3, 4)
    assert decoded[1].values == (
        (block.values[1][0], block.values[1][2]),
        (block.values[2][0], block.values[2][2]),
    )
    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "mark start" in events


def test_daq_sink_crash_leaves_readable_records(tmp_path: Path) -> None:
    tests_dir = Path(__file__).resolve().parent
    host_dir = tests_dir.parent
    script = f"""
import os, sys
from dataclasses import replace
sys.path.insert(0, {str(tests_dir)!r})
sys.path.insert(0, {str(host_dir)!r})
from pathlib import Path
from support import make_block
from stm32daq.recorder import DaqSink

meta = {_daq_meta()!r}
sink = DaqSink(Path({str(tmp_path)!r}), flush_interval=0.0)
sink.open(meta)
for index in range(2):
    block = replace(make_block(sequence=index, timestamp_ms=1000 + index * 4, frames=4, channels=3), dio=(1, 2, 3, 4), sync_tick=100 + index)
    sink.write(index * 0.0004, block)
os._exit(1)
"""
    script_path = tmp_path / "crash_daq_writer.py"
    script_path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script_path)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 1, result.stderr
    folders = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(folders) == 1
    folder = folders[0]
    assert not (folder / "data.csv").exists()
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "recording"
    blocks = list(iter_blocks(folder / DAQ_FILENAME))
    assert len(blocks) == 2
