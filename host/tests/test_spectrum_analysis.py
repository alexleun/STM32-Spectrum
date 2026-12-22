from __future__ import annotations

import socket
import struct
import threading
import time
from pathlib import Path

import pytest

from stm32spectrum import protocol as p
from stm32spectrum.spectrum_client import (
    SpectrumClient,
    SpectrumError,
    SpectrumFrame,
    SpectrumReassembler,
)
from stm32spectrum.spectrum_math import (
    code_to_db,
    db_to_code,
    decode_bins,
    peak_thd,
)

FIXTURES = Path(__file__).parent / "fixtures"


def spectrum_chunk(
    frame_seq: int = 3,
    bin_start: int = 0,
    fft_size: int = 4096,
    window: int = 0,
    avg: int = 4,
    rate: int = 100000,
    sequence: int = 10,
) -> bytes:
    total_bins = fft_size // 2 + 1
    count = min(p.SPECTRUM_CHUNK_BINS, total_bins - bin_start)
    ch0 = [((bin_start + i) * 3 + 1) & 0xFFFF for i in range(count)]
    ch1 = [((bin_start + i) * 5 + 2) & 0xFFFF for i in range(count)]
    return p.build_spectrum_packet(
        sequence=sequence,
        timestamp_ms=1234,
        sample_rate_hz=rate,
        frame_seq=frame_seq,
        bin_start=bin_start,
        total_bins=total_bins,
        fft_size=fft_size,
        window=window,
        avg=avg,
        mag_ch0=ch0,
        mag_ch1=ch1,
        sync_tick=9999,
    )


def phase_chunk(
    frame_seq: int = 5,
    bin_start: int = 0,
    fft_size: int = 4096,
    sequence: int = 30,
) -> bytes:
    total_bins = fft_size // 2 + 1
    count = min(p.SPECTRUM_PHASE_CHUNK_BINS, total_bins - bin_start)
    mags0 = [1000 + bin_start + i for i in range(count)]
    mags1 = [2000 + bin_start + i for i in range(count)]
    phase = [((bin_start + i) * 7) % 36001 - 18000 for i in range(count)]
    return p.build_spectrum_packet(
        sequence=sequence,
        timestamp_ms=5678,
        sample_rate_hz=100000,
        frame_seq=frame_seq,
        bin_start=bin_start,
        total_bins=total_bins,
        fft_size=fft_size,
        mag_ch0=mags0,
        mag_ch1=mags1,
        phase_centideg=phase,
        version=p.SPECTRUM_PHASE_VERSION,
        sync_tick=12345,
    )


def test_v8_chunk_round_trip() -> None:
    raw = spectrum_chunk()
    assert len(raw) == 32 + 16 + 4 * p.SPECTRUM_CHUNK_BINS == 1072

    chunk = p.decode_spectrum_packet(raw)
    assert chunk.packet_sequence == 10
    assert chunk.timestamp_ms == 1234
    assert chunk.sync_tick == 9999
    assert chunk.sample_rate_hz == 100000
    assert chunk.frame_seq == 3
    assert chunk.bin_start == 0
    assert chunk.bin_count == 256
    assert chunk.total_bins == 2049
    assert chunk.fft_size == 4096
    assert chunk.window == "hann"
    assert chunk.avg == 4
    assert chunk.mag_ch0 == tuple((i * 3 + 1) & 0xFFFF for i in range(256))
    assert chunk.mag_ch1 == tuple((i * 5 + 2) & 0xFFFF for i in range(256))

    header, _payload = p.decode_packet(raw)
    assert header.version == 8
    assert header.channels == 2
    assert header.frames == 2049
    assert header.payload_bytes == 1040


def test_v8_partial_last_chunk_and_windows() -> None:
    for fft_size in (1024, 2048, 4096):
        total_bins = fft_size // 2 + 1
        last_start = ((total_bins - 1) // p.SPECTRUM_CHUNK_BINS) * p.SPECTRUM_CHUNK_BINS
        count = total_bins - last_start
        raw = p.build_spectrum_packet(
            sequence=1,
            timestamp_ms=5,
            sample_rate_hz=1000000,
            frame_seq=1,
            bin_start=last_start,
            total_bins=total_bins,
            fft_size=fft_size,
            window=2,
            avg=64,
            mag_ch0=[i for i in range(count)],
            mag_ch1=[count + i for i in range(count)],
        )
        chunk = p.decode_spectrum_packet(raw)
        assert chunk.window == "flattop"
        assert chunk.avg == 64
        assert chunk.bin_start == last_start
        assert chunk.bin_count == count
        assert len(raw) == 32 + 16 + 4 * count


def test_v8_golden_fixture_1072_bytes() -> None:
    path = FIXTURES / "v8_packet_1072.bin"
    raw = path.read_bytes()
    assert len(raw) == 1072
    chunk = p.decode_spectrum_packet(raw)
    assert chunk.packet_sequence == 0x10203040
    assert chunk.sample_rate_hz == 100000
    assert chunk.frame_seq == 0x01020304
    assert chunk.bin_start == 0
    assert chunk.bin_count == 256
    assert chunk.total_bins == 2049
    assert chunk.fft_size == 4096
    assert chunk.window == "hann"
    assert chunk.avg == 1
    assert chunk.mag_ch0[0] == 1
    assert chunk.mag_ch1[0] == 2
    assert spectrum_chunk(
        frame_seq=0x01020304,
        window=0,
        avg=1,
        rate=100000,
        sequence=0x10203040,
    ) == raw


def test_v8_rejections() -> None:
    raw = spectrum_chunk()
    corrupt = bytearray(raw)
    corrupt[32 + 20] ^= 0x01
    with pytest.raises(p.ProtocolError, match="crc"):
        p.decode_spectrum_packet(bytes(corrupt))
    with pytest.raises(p.ProtocolError, match="trailing"):
        p.decode_packet(raw + b"\x00")
    with pytest.raises(p.ProtocolError, match="short payload"):
        p.decode_packet(raw[:-1])

    header = p.parse_header(raw)
    assert header.version == 8
    with pytest.raises(p.ProtocolError):
        p.decode_packet(raw[:32] + raw[32:40])

    with pytest.raises(p.ProtocolError):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=0,
            total_bins=2049,
            fft_size=4096,
            mag_ch0=[0] * 10,
            mag_ch1=[0] * 11,
        )
    with pytest.raises(p.ProtocolError):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=2040,
            total_bins=2049,
            fft_size=4096,
            mag_ch0=[0] * 10,
            mag_ch1=[0] * 10,
        )
    with pytest.raises(p.ProtocolError):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=0,
            total_bins=2049,
            fft_size=4096,
            window=9,
            mag_ch0=[0] * 10,
            mag_ch1=[0] * 10,
        )
    with pytest.raises(p.ProtocolError):
        p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            values=((0, 0),),
            version=8,
        )


def test_parse_hello_v8_analysis_fields() -> None:
    text = (
        "HELLO stm32-spectrum fw=1.2.0 proto=8 ch=2 frames=256 rate=100000 "
        "dio=0 board=192.168.1.60 up=12s format=spectrum fft=4096 window=hann "
        "avg=4 fps=15 bins=2049 raw=1 spectrum=1\n"
        "CH 0 CH0 V 811\n"
        "CH 1 CH1 V 811\n"
        "CHEND"
    )
    info = p.parse_hello(text)
    assert info.proto == 8
    assert info.channels == 2
    assert info.format == "spectrum"
    assert info.fft_size == 4096
    assert info.window == "hann"
    assert info.avg == 4
    assert info.fps == 15
    assert info.bins == 2049
    assert info.raw_supported is True
    assert info.spectrum_supported is True


def test_reassembler_collects_out_of_order_chunks() -> None:
    reassembler = SpectrumReassembler()
    packets = [
        p.decode_spectrum_packet(spectrum_chunk(frame_seq=7, bin_start=start, sequence=i))
        for i, start in enumerate(range(0, 2049, p.SPECTRUM_CHUNK_BINS))
    ]
    assert len(packets) == 9

    frame = None
    for packet in reversed(packets):
        frame = reassembler.push(packet)
    assert frame is not None
    assert frame.frame_seq == 7
    assert frame.bins == 2049
    assert frame.fft_size == 4096
    assert frame.window == "hann"
    assert frame.avg == 4
    assert frame.sample_rate_hz == 100000
    assert frame.sync_tick == 9999
    assert len(frame.mag_ch0) == 2049
    assert len(frame.mag_ch1) == 2049
    assert frame.mag_ch0[0] == 1
    assert frame.mag_ch0[2048] == ((2048 * 3 + 1) & 0xFFFF)
    assert frame.mag_ch1[2048] == ((2048 * 5 + 2) & 0xFFFF)
    assert reassembler.completed_frames == 1
    assert reassembler.dropped_frames == 0
    assert reassembler.pending_count == 0


def test_v9_golden_fixture_1200_bytes() -> None:
    raw = (FIXTURES / "v9_packet_1200.bin").read_bytes()
    assert len(raw) == 1200
    chunk = p.decode_spectrum_packet(raw)
    assert chunk.packet_sequence == 30
    assert chunk.timestamp_ms == 5678
    assert chunk.frame_seq == 5
    assert chunk.bin_start == 0
    assert chunk.bin_count == 192
    assert chunk.total_bins == 2049
    assert chunk.fft_size == 4096
    assert chunk.window == "hann"
    assert chunk.avg == 1
    assert chunk.mag_ch0[0] == 1000
    assert chunk.mag_ch1[0] == 2000
    assert chunk.phase_centideg is not None
    assert chunk.phase_centideg[0] == -18000
    assert chunk.phase_centideg[1] == -17993
    assert raw == phase_chunk()


def test_v9_chunk_round_trip_and_rejections() -> None:
    raw = phase_chunk()
    assert len(raw) == 32 + 16 + 6 * p.SPECTRUM_PHASE_CHUNK_BINS == 1200
    chunk = p.decode_spectrum_packet(raw)
    assert chunk.packet_sequence == 30
    assert chunk.frame_seq == 5
    assert chunk.bin_start == 0
    assert chunk.bin_count == 192
    assert chunk.total_bins == 2049
    assert chunk.fft_size == 4096
    assert chunk.phase_centideg is not None
    assert len(chunk.phase_centideg) == 192
    assert chunk.phase_centideg[0] == -18000
    assert chunk.phase_centideg[1] == -17993
    header, _ = p.decode_packet(raw)
    assert header.version == 9
    assert header.payload_bytes == 16 + 6 * 192

    with pytest.raises(p.ProtocolError, match="phase values require"):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=0,
            total_bins=2049,
            fft_size=4096,
            mag_ch0=[0] * 10,
            mag_ch1=[0] * 10,
            phase_centideg=[0] * 10,
        )
    with pytest.raises(p.ProtocolError, match="matching phase"):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=0,
            total_bins=2049,
            fft_size=4096,
            mag_ch0=[0] * 10,
            mag_ch1=[0] * 10,
            version=9,
        )
    with pytest.raises(p.ProtocolError, match="bin counts mismatch"):
        p.build_spectrum_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            frame_seq=0,
            bin_start=0,
            total_bins=2049,
            fft_size=4096,
            mag_ch0=[0] * 193,
            mag_ch1=[0] * 193,
            phase_centideg=[0] * 193,
            version=9,
        )
    corrupt = bytearray(raw)
    corrupt[-1] ^= 0x01
    with pytest.raises(p.ProtocolError, match="crc"):
        p.decode_spectrum_packet(bytes(corrupt))


def test_reassembler_v9_collects_phase_chunks() -> None:
    reassembler = SpectrumReassembler()
    starts = list(range(0, 2049, p.SPECTRUM_PHASE_CHUNK_BINS))
    assert len(starts) == 11
    packets = [
        p.decode_spectrum_packet(phase_chunk(frame_seq=5, bin_start=start, sequence=i))
        for i, start in enumerate(starts)
    ]
    frame = None
    for packet in packets:
        frame = reassembler.push(packet)
    assert frame is not None
    assert frame.frame_seq == 5
    assert frame.bins == 2049
    assert frame.phase_centideg is not None
    assert len(frame.phase_centideg) == 2049
    assert frame.phase_centideg[0] == -18000
    assert frame.phase_centideg[1] == -17993
    assert frame.mag_ch0[0] == 1000
    assert frame.mag_ch0[2048] == 1000 + 2048
    assert frame.phase_centideg[2048] == ((2048 * 7) % 36001) - 18000


def test_reassembler_discards_incomplete_frame() -> None:
    reassembler = SpectrumReassembler()
    packets = [
        p.decode_spectrum_packet(spectrum_chunk(frame_seq=1, bin_start=start, sequence=i))
        for i, start in enumerate(range(0, 2049, p.SPECTRUM_CHUNK_BINS))
    ]
    assert reassembler.push(packets[0]) is None
    assert reassembler.push(packets[0]) is None  # duplicate ignored
    assert reassembler.push(packets[2]) is None
    # Next frame starts before chunk 1 arrives: incomplete frame 1 is lost.
    next_chunk = p.decode_spectrum_packet(
        spectrum_chunk(frame_seq=2, bin_start=0, sequence=20)
    )
    assert reassembler.push(next_chunk) is None
    assert reassembler.dropped_frames == 1
    complete = None
    for i, start in enumerate(range(256, 2049, p.SPECTRUM_CHUNK_BINS), start=21):
        complete = reassembler.push(
            p.decode_spectrum_packet(
                spectrum_chunk(frame_seq=2, bin_start=start, sequence=i)
            )
        )
    assert complete is not None
    assert complete.frame_seq == 2


def test_spectrum_math_decode_and_peak_thd() -> None:
    assert code_to_db(0) == -120.0
    assert abs(code_to_db(db_to_code(-6.0)) - (-6.0)) < 0.01
    assert db_to_code(-200.0) == 0
    assert db_to_code(200.0) == 65535
    assert decode_bins([0, 30720]) == [-120.0, 0.0]

    bins = [0] * 2049
    # Fundamental at bin 200, 2nd harmonic 30 dB down, 3rd 40 dB down.
    bins[0] = db_to_code(-1.0)  # DC is not the peak
    bins[200] = db_to_code(-6.0)
    bins[400] = db_to_code(-36.0)
    bins[600] = db_to_code(-46.0)
    result = peak_thd(bins, sample_rate_hz=100000, fft_size=4096)
    assert result.peak_bin == 200
    assert abs(result.freq_hz - 200 * 100000 / 4096) < 1e-6
    assert abs(result.dbfs - (-6.0)) < 0.01
    expected_thd = 100.0 * ((10 ** (-30 / 20)) ** 2 + (10 ** (-40 / 20)) ** 2) ** 0.5
    assert abs(result.thd_percent - expected_thd) < 0.05

    bins = [0] * 513
    bins[1] = db_to_code(0.0)
    flat = peak_thd(bins, 100000, 1024)
    assert flat.dbfs == 0.0
    assert flat.thd_percent < 0.01


class FakeSpectrumBoard:
    """Loopback UDP board implementing the v8/v9 control plane and stream."""

    def __init__(self, data_port: int, *, send_phase: bool = False) -> None:
        self.data_port = data_port
        self.send_phase = send_phase
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.1)
        self.control_port = self.sock.getsockname()[1]
        self.streaming = False
        self.rate = 100000
        self.fft_size = 4096
        self.window = "hann"
        self.avg = 4
        self.fps = 15
        self.commands: list[str] = []
        self.dest: tuple[str, int] | None = None
        self._closing = threading.Event()
        self._send_thread: threading.Thread | None = None
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _hello(self) -> str:
        proto = 9 if self.send_phase else 8
        return (
            f"HELLO stm32-spectrum fw=1.3.0 proto={proto} ch=2 frames=256 rate={self.rate} "
            "dio=0 board=127.0.0.1 up=5s format=spectrum "
            f"fft={self.fft_size} window={self.window} avg={self.avg} fps={self.fps} "
            f"bins={self.fft_size // 2 + 1} raw=1 spectrum=1\n"
            "CH 0 CH0 V 811\n"
            "CH 1 CH1 V 811\n"
            "CHEND"
        )

    def _handle(self, command: str) -> str:
        parts = command.split()
        if not parts:
            return "ERR EMPTY"
        op = parts[0].upper()
        arg = parts[1].upper() if len(parts) > 1 else ""
        if op == "HELLO":
            return self._hello()
        if op == "STOP":
            self.streaming = False
            return "OK STOP"
        if op == "START":
            self.streaming = True
            self.dest = (self.addr[0], int(arg))
            return f"OK START {self.addr[0]}:{arg}"
        if op == "RATE":
            if self.streaming:
                return "ERR RATE BUSY"
            self.rate = int(arg)
            return f"OK RATE {self.rate}"
        if op == "FORMAT":
            if arg != "SPECTRUM":
                return "ERR FORMAT (raw|spectrum)"
            return "OK FORMAT spectrum"
        if op == "FFT":
            if self.streaming:
                return "ERR FFT BUSY"
            self.fft_size = int(arg)
            return f"OK FFT {self.fft_size}"
        if op == "WINDOW":
            if self.streaming:
                return "ERR WINDOW BUSY"
            self.window = arg.lower()
            return f"OK WINDOW {self.window}"
        if op == "AVG":
            if self.streaming:
                return "ERR AVG BUSY"
            self.avg = int(arg)
            return f"OK AVG {self.avg}"
        if op == "FPS":
            if self.streaming:
                return "ERR FPS BUSY"
            self.fps = int(arg)
            return f"OK FPS {self.fps}"
        return f"ERR unknown {command}"

    def _loop(self) -> None:
        while not self._closing.is_set():
            try:
                data, addr = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            self.addr = addr
            command = data.decode("ascii", errors="replace").strip()
            self.commands.append(command)
            reply = self._handle(command)
            try:
                self.sock.sendto(reply.encode("ascii"), addr)
            except OSError:
                break

    def _send_loop(self) -> None:
        sequence = 0
        frame_seq = 0
        while not self._closing.is_set() and self.streaming:
            window_code = {"hann": 0, "blackmanharris": 1, "flattop": 2}[self.window]
            total_bins = self.fft_size // 2 + 1
            chunk_bins = (
                p.SPECTRUM_PHASE_CHUNK_BINS if self.send_phase else p.SPECTRUM_CHUNK_BINS
            )
            for start in range(0, total_bins, chunk_bins):
                count = min(chunk_bins, total_bins - start)
                ch0 = [0] * count
                ch1 = [0] * count
                phase = [0] * count
                for i in range(count):
                    abs_bin = start + i
                    if abs_bin == 200:
                        ch0[i] = db_to_code(-6.0)
                        ch1[i] = db_to_code(-12.0)
                        phase[i] = 9000
                packet = p.build_spectrum_packet(
                    sequence=sequence,
                    timestamp_ms=int(time.monotonic() * 1000) & 0xFFFFFFFF,
                    sample_rate_hz=self.rate,
                    frame_seq=frame_seq,
                    bin_start=start,
                    total_bins=total_bins,
                    fft_size=self.fft_size,
                    window=window_code,
                    avg=self.avg,
                    mag_ch0=ch0,
                    mag_ch1=ch1,
                    phase_centideg=phase if self.send_phase else None,
                    version=p.SPECTRUM_PHASE_VERSION if self.send_phase else p.SPECTRUM_ANALYSIS_VERSION,
                )
                if self.dest is not None:
                    self.sock.sendto(packet, self.dest)
                sequence += 1
            frame_seq += 1
            time.sleep(max(0.02, 1.0 / max(self.fps, 1)))

    def stop(self) -> None:
        self._closing.set()
        self.streaming = False
        self._thread.join(timeout=1.0)
        if self._send_thread is not None:
            self._send_thread.join(timeout=1.0)
        self.sock.close()


def free_udp_port() -> int:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def test_spectrum_client_live_loopback() -> None:
    data_port = free_udp_port()
    board = FakeSpectrumBoard(data_port)
    client = SpectrumClient(
        "127.0.0.1", control_port=board.control_port, data_port=data_port, timeout=1.0
    )
    frames: list[SpectrumFrame] = []
    try:
        info = client.connect()
        assert info.proto == 8
        assert info.window == "hann"
        replies = client.configure(
            rate=200000, fft_size=1024, window="flattop", avg=8, fps=20
        )
        assert replies[0] == "OK FORMAT spectrum"
        assert "OK RATE 200000" in replies
        assert "OK FFT 1024" in replies
        assert "OK WINDOW flattop" in replies
        assert "OK AVG 8" in replies
        assert "OK FPS 20" in replies
        assert board.commands[:7] == [
            "HELLO",
            "FORMAT SPECTRUM",
            "RATE 200000",
            "FFT 1024",
            "WINDOW flattop",
            "AVG 8",
            "FPS 20",
        ]

        client.subscribe(frames.append)
        assert client.start().startswith("OK START")
        board._send_thread = threading.Thread(target=board._send_loop, daemon=True)
        board._send_thread.start()
        deadline = time.monotonic() + 3.0
        while len(frames) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        client.unsubscribe(frames.append)
        assert len(frames) >= 2
        frame = frames[-1]
        assert frame.bins == 513
        assert frame.fft_size == 1024
        assert frame.window == "flattop"
        assert frame.avg == 8
        assert frame.sample_rate_hz == 200000
        assert len(frame.mag_ch0) == 513
        assert frame.mag_ch0[200] == db_to_code(-6.0)
        assert frame.mag_ch1[200] == db_to_code(-12.0)

        stats = client.snapshot()
        assert stats.packets > 0
        assert stats.frames >= 2
        assert stats.invalid == 0
        assert stats.lost == 0
        assert stats.dropped_frames == 0
        assert stats.fft_size == 1024
        assert stats.window == "flattop"
        assert stats.avg == 8
        assert stats.connected

        with pytest.raises(SpectrumError, match="BUSY"):
            client.set_fft(2048)
        assert client.stop() == "OK STOP"
    finally:
        client.close()
        board.stop()


def test_spectrum_client_v9_loopback_phase() -> None:
    data_port = free_udp_port()
    board = FakeSpectrumBoard(data_port, send_phase=True)
    client = SpectrumClient(
        "127.0.0.1", control_port=board.control_port, data_port=data_port, timeout=1.0
    )
    frames: list[SpectrumFrame] = []
    try:
        info = client.connect()
        assert info.proto == 9
        client.configure(rate=100000, fft_size=4096, window="hann", avg=1, fps=20)
        client.subscribe(frames.append)
        assert client.start().startswith("OK START")
        board._send_thread = threading.Thread(target=board._send_loop, daemon=True)
        board._send_thread.start()
        deadline = time.monotonic() + 3.0
        while len(frames) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        client.unsubscribe(frames.append)
        assert len(frames) >= 2
        frame = frames[-1]
        assert frame.bins == 2049
        assert frame.phase_centideg is not None
        assert len(frame.phase_centideg) == 2049
        assert frame.phase_centideg[200] == 9000
        assert frame.mag_ch0[200] == db_to_code(-6.0)
        assert frame.mag_ch1[200] == db_to_code(-12.0)
        stats = client.snapshot()
        assert stats.packets >= 22
        assert stats.invalid == 0
        assert stats.lost == 0
        assert stats.dropped_frames == 0
    finally:
        client.close()
        board.stop()
