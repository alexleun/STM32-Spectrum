"""Standard-library UDP client for on-board protocol v8/v9 spectrum frames."""
from __future__ import annotations

import socket
import threading
import time
from array import array
from collections import deque
from dataclasses import dataclass
from typing import Callable

from . import protocol as p


class SpectrumError(RuntimeError):
    """Raised when the board cannot be reached, rejects a command or stream setup fails."""


@dataclass(frozen=True)
class SpectrumFrame:
    frame_seq: int
    timestamp_ms: int
    sample_rate_hz: int
    fft_size: int
    bins: int
    window: str
    avg: int
    sync_tick: int
    mag_ch0: tuple[int, ...]
    mag_ch1: tuple[int, ...]
    phase_centideg: tuple[int, ...] | None = None
    received_at: float = 0.0


@dataclass(frozen=True)
class SpectrumClientStats:
    packets: int
    frames: int
    invalid: int
    lost: int
    dropped_frames: int
    pps: float
    fps: float
    sample_rate_hz: int
    fft_size: int
    bins: int
    window: str
    avg: int
    silent_s: float
    connected: bool


class SpectrumReassembler:
    """Reassemble chunked protocol v8 packets into complete spectrum frames."""

    def __init__(self) -> None:
        self._pending: dict[int, dict] = {}
        self.dropped_frames = 0
        self.completed_frames = 0

    def reset(self) -> None:
        self._pending.clear()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def push(self, chunk: p.SpectrumChunk) -> SpectrumFrame | None:
        # A newer frame means any older incomplete frame lost a chunk.
        for seq in [s for s in self._pending if s != chunk.frame_seq]:
            if seq < chunk.frame_seq:
                self.dropped_frames += 1
                del self._pending[seq]

        entry = self._pending.get(chunk.frame_seq)
        if entry is None:
            has_phase = chunk.phase_centideg is not None
            entry = {
                "total_bins": chunk.total_bins,
                "fft_size": chunk.fft_size,
                "window": chunk.window,
                "avg": chunk.avg,
                "rate": chunk.sample_rate_hz,
                "timestamp_ms": chunk.timestamp_ms,
                "sync_tick": chunk.sync_tick,
                "ch0": array("H", [0]) * chunk.total_bins,
                "ch1": array("H", [0]) * chunk.total_bins,
                "phase": (array("h", [0]) * chunk.total_bins) if has_phase else None,
                "chunk_bins": (
                    p.SPECTRUM_PHASE_CHUNK_BINS
                    if has_phase
                    else p.SPECTRUM_CHUNK_BINS
                ),
                "seen": set(),
                "fill": 0,
            }
            self._pending[chunk.frame_seq] = entry
        elif (entry["total_bins"] != chunk.total_bins
              or entry["fft_size"] != chunk.fft_size
              or (entry["phase"] is not None) != (chunk.phase_centideg is not None)):
            return None

        if chunk.bin_start in entry["seen"]:
            return None
        entry["seen"].add(chunk.bin_start)
        start = chunk.bin_start
        count = chunk.bin_count
        entry["ch0"][start:start + count] = array("H", chunk.mag_ch0)
        entry["ch1"][start:start + count] = array("H", chunk.mag_ch1)
        if entry["phase"] is not None:
            assert chunk.phase_centideg is not None
            entry["phase"][start:start + count] = array("h", chunk.phase_centideg)
        entry["fill"] += count

        if entry["fill"] < entry["total_bins"] or len(entry["seen"]) < (
            (entry["total_bins"] + entry["chunk_bins"] - 1) // entry["chunk_bins"]
        ):
            return None

        del self._pending[chunk.frame_seq]
        self.completed_frames += 1
        phase = tuple(entry["phase"]) if entry["phase"] is not None else None
        return SpectrumFrame(
            frame_seq=chunk.frame_seq,
            timestamp_ms=entry["timestamp_ms"],
            sample_rate_hz=entry["rate"],
            fft_size=entry["fft_size"],
            bins=entry["total_bins"],
            window=entry["window"],
            avg=entry["avg"],
            sync_tick=entry["sync_tick"],
            mag_ch0=tuple(entry["ch0"]),
            mag_ch1=tuple(entry["ch1"]),
            phase_centideg=phase,
            received_at=time.time(),
        )


class SpectrumClient:
    """UDP control + v8/v9 spectrum receive client (stdlib only)."""

    def __init__(
        self,
        board: str = "192.168.1.60",
        *,
        control_port: int = p.CONTROL_PORT,
        data_port: int = p.DATA_PORT,
        timeout: float = 1.0,
        silent_timeout: float = 2.0,
    ) -> None:
        self.board = board
        self.control_port = control_port
        self.data_port = data_port
        self.timeout = timeout
        self.silent_timeout = silent_timeout
        self.device: p.DeviceInfo | None = None
        self._control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._control.bind(("", 0))
        self._control.settimeout(timeout)
        self._data: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._closing = threading.Event()
        self._lock = threading.Lock()
        self._subscribers: list[Callable[[SpectrumFrame], None]] = []
        self._reassembler = SpectrumReassembler()
        self._packets = 0
        self._frames = 0
        self._invalid = 0
        self._lost = 0
        self._expected_seq: int | None = None
        self._last_packet_at: float | None = None
        self._recent_packets: deque[float] = deque(maxlen=2048)
        self._recent_frames: deque[float] = deque(maxlen=256)
        self._last_rate = p.SPECTRUM_RATE_HZ
        self._last_fft = 4096
        self._last_bins = 2049
        self._last_window = "hann"
        self._last_avg = 1

    # -- control -----------------------------------------------------------

    def _request(self, command: str) -> str:
        try:
            self._control.sendto(p.encode_command(command), (self.board, self.control_port))
            data, _ = self._control.recvfrom(4096)
        except socket.timeout as exc:
            raise SpectrumError(f"no reply from {self.board}:{self.control_port}") from exc
        except OSError as exc:
            raise SpectrumError(f"no reply from {self.board}:{self.control_port} ({exc})") from exc
        return data.decode("ascii", errors="replace").strip()

    def hello(self) -> p.DeviceInfo:
        info = p.parse_hello(self._request("HELLO"))
        self.device = info
        return info

    def command(self, command: str) -> str:
        reply = self._request(command)
        if reply.startswith("ERR"):
            raise SpectrumError(reply)
        return reply

    def set_format(self, fmt: str) -> str:
        return self.command(f"FORMAT {fmt}")

    def set_fft(self, size: int) -> str:
        return self.command(f"FFT {int(size)}")

    def set_window(self, window: str) -> str:
        return self.command(f"WINDOW {window}")

    def set_avg(self, avg: int) -> str:
        return self.command(f"AVG {int(avg)}")

    def set_fps(self, fps: int) -> str:
        return self.command(f"FPS {int(fps)}")

    def set_rate(self, hz: int) -> str:
        return self.command(f"RATE {int(hz)}")

    def stop(self) -> str:
        reply = self._request("STOP")
        if reply.startswith("ERR"):
            raise SpectrumError(reply)
        return reply

    def configure(
        self,
        *,
        rate: int | None = None,
        fft_size: int | None = None,
        window: str | None = None,
        avg: int | None = None,
        fps: int | None = None,
    ) -> list[str]:
        """Configure spectrum analysis while idle; refuses to run while streaming."""
        replies: list[str] = []
        replies.append(self.command("FORMAT SPECTRUM"))
        if rate is not None:
            replies.append(self.set_rate(int(rate)))
        if fft_size is not None:
            replies.append(self.set_fft(int(fft_size)))
        if window is not None:
            replies.append(self.set_window(window))
        if avg is not None:
            replies.append(self.set_avg(int(avg)))
        if fps is not None:
            replies.append(self.set_fps(int(fps)))
        try:
            self.hello()
        except SpectrumError:
            pass
        return replies

    def connect(self) -> p.DeviceInfo:
        info = self.hello()
        if self._thread is not None:
            return self.device or info
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2 * 1024 * 1024)
        try:
            sock.bind(("", self.data_port))
        except OSError as exc:
            sock.close()
            raise SpectrumError(
                f"cannot bind UDP {self.data_port}: another capture may be running ({exc})"
            ) from exc
        sock.settimeout(0.5)
        self._data = sock
        self._closing.clear()
        self._thread = threading.Thread(target=self._rx_loop, name="spectrum-rx", daemon=True)
        self._thread.start()
        return info

    def start(self) -> str:
        reply = self._request(f"START {self.data_port}")
        if not reply.startswith("OK START"):
            raise SpectrumError(reply)
        with self._lock:
            self._expected_seq = None
            self._reassembler.reset()
        return reply

    def subscribe(self, callback: Callable[[SpectrumFrame], None]) -> None:
        with self._lock:
            if callback not in self._subscribers:
                self._subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[SpectrumFrame], None]) -> None:
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    # -- receive -----------------------------------------------------------

    def _rx_loop(self) -> None:
        assert self._data is not None
        while not self._closing.is_set():
            try:
                data, _ = self._data.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            now = time.monotonic()
            try:
                chunk = p.decode_spectrum_packet(data)
            except p.ProtocolError:
                with self._lock:
                    self._invalid += 1
                continue

            with self._lock:
                if self._expected_seq is not None:
                    gap = (chunk.packet_sequence - self._expected_seq) & 0xFFFFFFFF
                    if gap:
                        self._lost += gap
                self._expected_seq = (chunk.packet_sequence + 1) & 0xFFFFFFFF
                self._packets += 1
                self._last_packet_at = now
                self._recent_packets.append(now)
                self._last_rate = chunk.sample_rate_hz
                self._last_fft = chunk.fft_size
                self._last_bins = chunk.total_bins
                self._last_window = chunk.window
                self._last_avg = chunk.avg
                frame = self._reassembler.push(chunk)
                if frame is not None:
                    self._frames += 1
                    self._recent_frames.append(now)
                    subscribers = tuple(self._subscribers)
                else:
                    subscribers = ()

            if frame is not None:
                for callback in subscribers:
                    try:
                        callback(frame)
                    except Exception:
                        continue

    def snapshot(self) -> SpectrumClientStats:
        with self._lock:
            now = time.monotonic()
            silent = float("inf") if self._last_packet_at is None else now - self._last_packet_at
            pps = 0.0
            if len(self._recent_packets) >= 2:
                span = self._recent_packets[-1] - self._recent_packets[0]
                if span > 0:
                    pps = (len(self._recent_packets) - 1) / span
            fps = 0.0
            if len(self._recent_frames) >= 2:
                span = self._recent_frames[-1] - self._recent_frames[0]
                if span > 0:
                    fps = (len(self._recent_frames) - 1) / span
            return SpectrumClientStats(
                packets=self._packets,
                frames=self._frames,
                invalid=self._invalid,
                lost=self._lost,
                dropped_frames=self._reassembler.dropped_frames,
                pps=pps,
                fps=fps,
                sample_rate_hz=self._last_rate,
                fft_size=self._last_fft,
                bins=self._last_bins,
                window=self._last_window,
                avg=self._last_avg,
                silent_s=silent,
                connected=bool(
                    self._last_packet_at is not None and silent < self.silent_timeout
                ),
            )

    def close(self) -> None:
        self._closing.set()
        if self._data is not None:
            try:
                self.stop()
            except SpectrumError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._data is not None:
            self._data.close()
            self._data = None
        self._control.close()
