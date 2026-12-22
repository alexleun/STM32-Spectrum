"""Wire format for the STM32-Spectrum UDP protocol.

All data packets use a 32-byte little-endian header:

- protocol v7 (raw, boot default): 256 frames of interleaved CH0/CH1 uint16
  samples (1024-byte payload, 1056-byte datagram).
- protocol v8 (legacy magnitude-only, accepted by the host) and protocol v9
  (current, magnitude + CH1-CH0 phase): chunked spectrum frames with a 16-byte
  metadata header plus planar CH0/CH1 uint16 dBFS magnitudes (≤1072 B v8) and
  optional planar int16 phase in 0.01° (≤1200 B v9).

Control replies (``HELLO``) are line-oriented ASCII.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

MAGIC = b"DAQ1"
HEADER_FMT = "<4sBBHIIIHHHHI"
HEADER_LEN = struct.calcsize(HEADER_FMT)
assert HEADER_LEN == 32

SPECTRUM_PROTOCOL_VERSION = 7
SPECTRUM_ANALYSIS_VERSION = 8
SPECTRUM_PHASE_VERSION = 9
SPECTRUM_CHANNELS = 2
SPECTRUM_FRAMES = 256
SPECTRUM_RATES = (100000, 200000, 500000, 1000000)
SPECTRUM_RATE_HZ = SPECTRUM_RATES[0]
SPECTRUM_FFT_SIZES = (1024, 2048, 4096)
SPECTRUM_WINDOW_CODES = {0: "hann", 1: "blackmanharris", 2: "flattop"}
SPECTRUM_WINDOW_NAMES = {name: code for code, name in SPECTRUM_WINDOW_CODES.items()}
SPECTRUM_CHUNK_BINS = 256
SPECTRUM_PHASE_CHUNK_BINS = 192
SPECTRUM_PAYLOAD_HDR_FMT = "<HHHHHHI"
SPECTRUM_PAYLOAD_HDR_LEN = struct.calcsize(SPECTRUM_PAYLOAD_HDR_FMT)
CONTROL_PORT = 5000
DATA_PORT = 5001

# flags: bit 0 streaming, bit 1 sync_tick valid.
FLAG_STREAMING = 0x0001
FLAG_TICK_VALID = 0x0002


class ProtocolError(ValueError):
    """Raised when a packet or control reply does not match the protocol."""


def _build_crc_table() -> tuple[int, ...]:
    table = []
    for index in range(256):
        crc = index << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _build_crc_table()


def crc16_ccitt(data: bytes | bytearray | memoryview) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xorout."""
    crc = 0xFFFF
    for byte in data:
        crc = ((crc << 8) ^ _CRC_TABLE[((crc >> 8) ^ byte) & 0xFF]) & 0xFFFF
    return crc


@dataclass(frozen=True)
class PacketHeader:
    magic: bytes
    version: int
    header_len: int
    flags: int
    sequence: int
    timestamp_ms: int
    sample_rate_hz: int
    channels: int
    frames: int
    payload_bytes: int
    crc16: int
    sync_tick: int = 0

    @property
    def streaming(self) -> bool:
        return bool(self.flags & FLAG_STREAMING)

    @property
    def tick_valid(self) -> bool:
        return bool(self.flags & FLAG_TICK_VALID)


def parse_header(data: bytes, offset: int = 0) -> PacketHeader:
    if len(data) - offset < HEADER_LEN:
        raise ProtocolError("short header")
    return PacketHeader(*struct.unpack_from(HEADER_FMT, data, offset))


def build_header(
    *,
    version: int,
    sequence: int,
    timestamp_ms: int,
    sample_rate_hz: int,
    channels: int,
    frames: int,
    payload_bytes: int,
    crc16: int,
    flags: int | None = None,
    sync_tick: int = 0,
) -> bytes:
    if flags is None:
        flags = FLAG_STREAMING | FLAG_TICK_VALID
    return struct.pack(
        HEADER_FMT,
        MAGIC,
        version,
        HEADER_LEN,
        flags,
        sequence,
        timestamp_ms,
        sample_rate_hz,
        channels,
        frames,
        payload_bytes,
        crc16,
        sync_tick,
    )


def decode_packet(data: bytes, *, validate_crc: bool = True) -> tuple[PacketHeader, bytes]:
    """Validate and split one v7 raw or v8 spectrum datagram."""
    header = parse_header(data)
    if header.magic != MAGIC:
        raise ProtocolError("bad magic")
    if header.version not in (
        SPECTRUM_PROTOCOL_VERSION,
        SPECTRUM_ANALYSIS_VERSION,
        SPECTRUM_PHASE_VERSION,
    ):
        raise ProtocolError("unknown version")
    if header.header_len != HEADER_LEN:
        raise ProtocolError("bad header length")
    if header.frames == 0 or header.channels == 0:
        raise ProtocolError("empty packet")

    if header.version in (SPECTRUM_ANALYSIS_VERSION, SPECTRUM_PHASE_VERSION):
        if header.channels != SPECTRUM_CHANNELS or header.sample_rate_hz not in SPECTRUM_RATES:
            raise ProtocolError("bad v8 spectrum rate/channels")
        if header.payload_bytes < SPECTRUM_PAYLOAD_HDR_LEN:
            raise ProtocolError("short v8 payload")
        end = header.header_len + header.payload_bytes
        if len(data) < end:
            raise ProtocolError("short payload")
        if len(data) > end:
            raise ProtocolError("trailing bytes")
        payload = bytes(data[header.header_len:end])
        if validate_crc and crc16_ccitt(payload) != header.crc16:
            raise ProtocolError("crc mismatch")
        (bin_start, bin_count, total_bins, fft_size, window, avg,
         _frame_seq) = struct.unpack_from(SPECTRUM_PAYLOAD_HDR_FMT, payload, 0)
        phase = header.version == SPECTRUM_PHASE_VERSION
        max_bins = SPECTRUM_PHASE_CHUNK_BINS if phase else SPECTRUM_CHUNK_BINS
        bytes_per_bin = 6 if phase else 4
        if (fft_size not in SPECTRUM_FFT_SIZES
                or total_bins != fft_size // 2 + 1
                or window not in SPECTRUM_WINDOW_CODES
                or not (1 <= avg <= 64)
                or bin_count == 0 or bin_count > max_bins
                or bin_start + bin_count > total_bins
                or header.frames != total_bins
                or header.payload_bytes != SPECTRUM_PAYLOAD_HDR_LEN + bytes_per_bin * bin_count):
            raise ProtocolError("bad v9 phase shape" if phase else "bad v8 spectrum shape")
        return header, payload

    if (header.channels != SPECTRUM_CHANNELS
            or header.frames != SPECTRUM_FRAMES
            or header.sample_rate_hz not in SPECTRUM_RATES
            or header.payload_bytes != SPECTRUM_FRAMES * SPECTRUM_CHANNELS * 2):
        raise ProtocolError("bad v7 spectrum shape")
    end = header.header_len + header.payload_bytes
    if len(data) < end:
        raise ProtocolError("short payload")
    if len(data) > end:
        raise ProtocolError("trailing bytes")
    payload = bytes(data[header.header_len:end])
    if validate_crc and crc16_ccitt(payload) != header.crc16:
        raise ProtocolError("crc mismatch")
    return header, payload


def unpack_frames(payload: bytes, channels: int, frames: int) -> tuple[tuple[int, ...], ...]:
    frame_struct = struct.Struct(f"<{channels}H")
    return tuple(
        frame_struct.unpack_from(payload, index * frame_struct.size) for index in range(frames)
    )


def build_packet(
    *,
    sequence: int,
    timestamp_ms: int,
    sample_rate_hz: int,
    values: tuple[tuple[int, ...], ...] | list[tuple[int, ...]],
    version: int = SPECTRUM_PROTOCOL_VERSION,
    flags: int | None = None,
    sync_tick: int | None = None,
) -> bytes:
    """Build one protocol v7 raw packet from per-frame (CH0, CH1) tuples."""
    if version == SPECTRUM_ANALYSIS_VERSION:
        raise ProtocolError("use build_spectrum_packet for version 8")
    if version != SPECTRUM_PROTOCOL_VERSION:
        raise ProtocolError("unsupported protocol version")
    if not values:
        raise ProtocolError("at least one frame required")
    channels = len(values[0])
    frames = len(values)
    if channels != SPECTRUM_CHANNELS or frames != SPECTRUM_FRAMES:
        raise ProtocolError("v7 packets require 2 channels and 256 frames")
    if sample_rate_hz not in SPECTRUM_RATES:
        raise ProtocolError("v7 unsupported sample rate")
    payload = b"".join(struct.pack(f"<{channels}H", *frame) for frame in values)
    if sync_tick is None:
        sync_tick = sequence * frames + frames - 1
    header = build_header(
        version=version,
        flags=flags,
        sequence=sequence,
        timestamp_ms=timestamp_ms,
        sample_rate_hz=sample_rate_hz,
        channels=channels,
        frames=frames,
        payload_bytes=len(payload),
        crc16=crc16_ccitt(payload),
        sync_tick=sync_tick,
    )
    return header + payload


@dataclass(frozen=True)
class SpectrumChunk:
    """One protocol v8 spectrum chunk (up to 256 bins per channel)."""

    packet_sequence: int
    timestamp_ms: int
    sample_rate_hz: int
    sync_tick: int
    frame_seq: int
    bin_start: int
    bin_count: int
    total_bins: int
    fft_size: int
    window: str
    avg: int
    mag_ch0: tuple[int, ...]
    mag_ch1: tuple[int, ...]
    phase_centideg: tuple[int, ...] | None = None
    payload: bytes = b""


def decode_spectrum_packet(data: bytes) -> SpectrumChunk:
    """Decode and validate one protocol v8 magnitude or v9 phase chunk."""
    header, payload = decode_packet(data)
    if header.version not in (SPECTRUM_ANALYSIS_VERSION, SPECTRUM_PHASE_VERSION):
        raise ProtocolError("not a v8/v9 spectrum packet")
    (bin_start, bin_count, total_bins, fft_size, window, avg,
     frame_seq) = struct.unpack_from(SPECTRUM_PAYLOAD_HDR_FMT, payload, 0)
    off = SPECTRUM_PAYLOAD_HDR_LEN
    ch0 = struct.unpack_from(f"<{bin_count}H", payload, off)
    ch1 = struct.unpack_from(f"<{bin_count}H", payload, off + 2 * bin_count)
    phase: tuple[int, ...] | None = None
    if header.version == SPECTRUM_PHASE_VERSION:
        phase = struct.unpack_from(f"<{bin_count}h", payload, off + 4 * bin_count)
    return SpectrumChunk(
        packet_sequence=header.sequence,
        timestamp_ms=header.timestamp_ms,
        sample_rate_hz=header.sample_rate_hz,
        sync_tick=header.sync_tick,
        frame_seq=frame_seq,
        bin_start=bin_start,
        bin_count=bin_count,
        total_bins=total_bins,
        fft_size=fft_size,
        window=SPECTRUM_WINDOW_CODES[window],
        avg=avg,
        mag_ch0=tuple(ch0),
        mag_ch1=tuple(ch1),
        phase_centideg=phase,
        payload=payload,
    )


def build_spectrum_packet(
    *,
    sequence: int,
    timestamp_ms: int,
    sample_rate_hz: int,
    frame_seq: int,
    bin_start: int,
    total_bins: int,
    fft_size: int,
    window: int = 0,
    avg: int = 1,
    mag_ch0: tuple[int, ...] | list[int],
    mag_ch1: tuple[int, ...] | list[int],
    phase_centideg: tuple[int, ...] | list[int] | None = None,
    version: int = SPECTRUM_ANALYSIS_VERSION,
    sync_tick: int | None = None,
    flags: int | None = None,
) -> bytes:
    """Build one protocol v8 magnitude or v9 magnitude+phase chunk."""
    if version not in (SPECTRUM_ANALYSIS_VERSION, SPECTRUM_PHASE_VERSION):
        raise ProtocolError("unsupported spectrum protocol version")
    count = len(mag_ch0)
    if len(mag_ch1) != count or count == 0:
        raise ProtocolError("v8 chunk bin counts mismatch")
    is_phase = version == SPECTRUM_PHASE_VERSION
    max_bins = SPECTRUM_PHASE_CHUNK_BINS if is_phase else SPECTRUM_CHUNK_BINS
    if count > max_bins:
        raise ProtocolError("v8 chunk bin counts mismatch")
    if is_phase:
        if phase_centideg is None or len(phase_centideg) != count:
            raise ProtocolError("v9 chunk requires matching phase values")
    elif phase_centideg is not None:
        raise ProtocolError("phase values require protocol v9")
    if fft_size not in SPECTRUM_FFT_SIZES or total_bins != fft_size // 2 + 1:
        raise ProtocolError("bad v8 FFT shape")
    if window not in SPECTRUM_WINDOW_CODES or not (1 <= avg <= 64):
        raise ProtocolError("bad v8 window/avg")
    if bin_start < 0 or bin_start + count > total_bins:
        raise ProtocolError("bad v8 bin range")
    if sample_rate_hz not in SPECTRUM_RATES:
        raise ProtocolError("bad v8 sample rate")
    payload = struct.pack(
        SPECTRUM_PAYLOAD_HDR_FMT,
        bin_start,
        count,
        total_bins,
        fft_size,
        window,
        avg,
        frame_seq,
    )
    payload += struct.pack(f"<{count}H", *(int(v) & 0xFFFF for v in mag_ch0))
    payload += struct.pack(f"<{count}H", *(int(v) & 0xFFFF for v in mag_ch1))
    if is_phase:
        assert phase_centideg is not None
        clamped = [max(-18000, min(18000, int(v))) for v in phase_centideg]
        payload += struct.pack(f"<{count}h", *clamped)
    if sync_tick is None:
        sync_tick = timestamp_ms
    header = build_header(
        version=version,
        flags=flags,
        sequence=sequence,
        timestamp_ms=timestamp_ms,
        sample_rate_hz=sample_rate_hz,
        channels=SPECTRUM_CHANNELS,
        frames=total_bins,
        payload_bytes=len(payload),
        crc16=crc16_ccitt(payload),
        sync_tick=sync_tick,
    )
    return header + payload


@dataclass(frozen=True)
class ChannelDesc:
    index: int
    name: str
    unit: str
    scale_uv: int


@dataclass(frozen=True)
class DeviceInfo:
    identity: str
    name: str
    firmware: str
    proto: int
    channels: int
    frames: int
    rate_hz: int
    board: str
    uptime_s: int
    descriptors: tuple[ChannelDesc, ...]
    format: str = ""
    fft_size: int = 0
    window: str = ""
    avg: int = 0
    fps: int = 0
    bins: int = 0
    raw_supported: bool = False
    spectrum_supported: bool = False

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(desc.name for desc in self.descriptors)

    @property
    def units(self) -> tuple[str, ...]:
        return tuple(desc.unit for desc in self.descriptors)


def parse_hello(text: str) -> DeviceInfo:
    """Parse a HELLO datagram (identity line, CH lines, CHEND)."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    if not lines or not lines[0].startswith("HELLO "):
        raise ProtocolError("not a HELLO reply")

    tokens = lines[0].split()
    fields: dict[str, str] = {}
    for token in tokens[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value

    descriptors: list[ChannelDesc] = []
    for line in lines[1:]:
        parts = line.split()
        if parts and parts[0] == "CHEND":
            break
        if len(parts) < 4 or parts[0] != "CH" or not parts[1].isdigit():
            continue
        scale = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        descriptors.append(ChannelDesc(int(parts[1]), parts[2], parts[3], scale))

    try:
        return DeviceInfo(
            identity=lines[0],
            name=tokens[1] if len(tokens) > 1 else "",
            firmware=fields.get("fw", ""),
            proto=int(fields.get("proto", "0")),
            channels=int(fields.get("ch", str(len(descriptors)))),
            frames=int(fields.get("frames", "0")),
            rate_hz=int(fields.get("rate", "0")),
            board=fields.get("board", ""),
            uptime_s=int(fields.get("up", "0").rstrip("s") or 0),
            descriptors=tuple(descriptors),
            format=fields.get("format", ""),
            fft_size=int(fields.get("fft", "0") or 0),
            window=fields.get("window", ""),
            avg=int(fields.get("avg", "0") or 0),
            fps=int(fields.get("fps", "0") or 0),
            bins=int(fields.get("bins", "0") or 0),
            raw_supported=fields.get("raw", "0") == "1",
            spectrum_supported=fields.get("spectrum", "0") == "1",
        )
    except ValueError as exc:
        raise ProtocolError(f"malformed HELLO field: {exc}") from exc


def encode_command(text: str) -> bytes:
    return (text.strip() + "\n").encode("ascii")


SPECTRUM_RATE_PRESETS = SPECTRUM_RATES
