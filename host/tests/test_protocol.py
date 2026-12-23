from __future__ import annotations

import struct
from pathlib import Path

import pytest

from stm32spectrum import protocol as p

FIXTURES = Path(__file__).parent / "fixtures"


def spectrum_values() -> tuple[tuple[int, ...], ...]:
    return tuple(
        tuple(((frame * 2 + ch) * 11 + 5) & 0x0FFF for ch in range(2))
        for frame in range(256)
    )


def test_crc_known_vector() -> None:
    assert p.crc16_ccitt(b"123456789") == 0x29B1


def test_v7_raw_round_trip_and_shape() -> None:
    values = spectrum_values()
    packet = p.build_packet(
        sequence=5,
        timestamp_ms=100,
        sample_rate_hz=100000,
        values=values,
    )
    header, payload = p.decode_packet(packet)
    assert header.magic == b"DAQ1"
    assert header.version == 7
    assert header.header_len == 32
    assert header.sequence == 5
    assert header.timestamp_ms == 100
    assert header.sample_rate_hz == 100000
    assert header.channels == 2
    assert header.frames == 256
    assert header.payload_bytes == 1024
    assert len(payload) == 1024
    assert len(packet) == 1056
    assert header.streaming is True
    assert header.tick_valid is True
    assert header.sync_tick == 5 * 256 + 255
    assert p.unpack_frames(payload, 2, 256) == values


def test_v7_golden_fixture_1056_bytes() -> None:
    raw = (FIXTURES / "v7_packet_1056.bin").read_bytes()
    assert len(raw) == 1056

    header, payload = p.decode_packet(raw)
    assert header.version == 7
    assert header.flags == p.FLAG_STREAMING | p.FLAG_TICK_VALID
    assert header.sequence == 0x10203040
    assert header.timestamp_ms == 0x01020304
    assert header.sample_rate_hz == 100000
    assert header.channels == 2
    assert header.frames == 256
    assert header.payload_bytes == 1024
    assert header.sync_tick == 0x11223344
    assert p.unpack_frames(payload, 2, 256) == spectrum_values()
    assert (
        p.build_packet(
            sequence=0x10203040,
            timestamp_ms=0x01020304,
            sample_rate_hz=100000,
            values=spectrum_values(),
            version=7,
            flags=p.FLAG_STREAMING | p.FLAG_TICK_VALID,
            sync_tick=0x11223344,
        )
        == raw
    )


def test_v7_rejections() -> None:
    values = spectrum_values()
    packet = p.build_packet(
        sequence=1, timestamp_ms=100, sample_rate_hz=100000, values=values
    )
    corrupt = bytearray(packet)
    corrupt[32 + 100] ^= 0x01
    with pytest.raises(p.ProtocolError, match="crc"):
        p.decode_packet(bytes(corrupt))
    with pytest.raises(p.ProtocolError, match="trailing bytes"):
        p.decode_packet(packet + b"\x00")
    with pytest.raises(p.ProtocolError, match="short payload"):
        p.decode_packet(packet[:-1])

    with pytest.raises(p.ProtocolError):
        p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            values=values[:100],
        )
    with pytest.raises(p.ProtocolError, match="version 8"):
        p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            values=values,
            version=8,
        )
    with pytest.raises(p.ProtocolError, match="unsupported"):
        p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=100000,
            values=values,
            version=6,
        )

    bad_rate = bytearray(packet)
    struct.pack_into("<I", bad_rate, 16, 10000)
    with pytest.raises(p.ProtocolError, match="v7 spectrum shape"):
        p.decode_packet(bytes(bad_rate))

    legacy = bytearray(packet)
    legacy[4] = 6
    with pytest.raises(p.ProtocolError, match="unknown version"):
        p.decode_packet(bytes(legacy))


def test_v7_supported_rates() -> None:
    values = spectrum_values()
    for rate in (200000, 500000, 1000000):
        packet = p.build_packet(
            sequence=1, timestamp_ms=100, sample_rate_hz=rate, values=values
        )
        header, payload = p.decode_packet(packet)
        assert header.sample_rate_hz == rate
        assert p.unpack_frames(payload, 2, 256) == values


def test_parse_hello_spectrum_fields() -> None:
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
    assert info.frames == 256
    assert info.rate_hz == 100000
    assert info.format == "spectrum"
    assert info.fft_size == 4096
    assert info.window == "hann"
    assert info.avg == 4
    assert info.fps == 15
    assert info.bins == 2049
    assert info.raw_supported is True
    assert info.spectrum_supported is True
    assert info.names == ("CH0", "CH1")


def test_v9_spectrum_accepts_trial_rate() -> None:
    raw = p.build_spectrum_packet(
        sequence=1,
        timestamp_ms=10,
        sample_rate_hz=3600000,
        frame_seq=1,
        bin_start=0,
        total_bins=2049,
        fft_size=4096,
        window=0,
        avg=1,
        mag_ch0=[100, 200],
        mag_ch1=[100, 200],
        phase_centideg=[0, 0],
        version=p.SPECTRUM_PHASE_VERSION,
    )
    chunk = p.decode_spectrum_packet(raw)
    assert chunk.sample_rate_hz == 3600000
    assert chunk.mag_ch0 == (100, 200)
    assert chunk.phase_centideg == (0, 0)


def test_parse_hello_rejects_other_text() -> None:
    with pytest.raises(p.ProtocolError):
        p.parse_hello("OK START 192.168.1.106:5001")
