#!/usr/bin/env python3
"""Receive and validate STM32-Spectrum raw protocol v7 UDP packets.

Usage:
  python tools/udp_receiver.py --seconds 10
  python tools/udp_receiver.py --seconds 10 --csv capture.csv
  python tools/udp_receiver.py --board 192.168.1.60 --data-port 5002

The tool binds the local data port, sends START on the board's control port
5000, validates 1056-byte raw v7 datagrams (2 channels, 256 frame-major
CH0/CH1 pairs, CRC-16/CCITT-FALSE), reports rate/loss, optionally writes CSV,
then sends STOP. If the board reports proto=8 (FORMAT SPECTRUM), the tool sends
STOP + FORMAT RAW and re-queries HELLO before capturing.
"""
from __future__ import annotations

import argparse
import csv
import socket
import struct
import sys
import time

MAGIC = b"DAQ1"
HEADER_FMT = "<4sBBHIIIHHHHI"
HEADER_LEN = 32
SPEC_VERSION = 7
SPEC_CHANNELS = 2
SPEC_FRAMES = 256
SPEC_RATES = (100000, 200000, 500000, 1000000)
SPEC_PAYLOAD = SPEC_FRAMES * SPEC_CHANNELS * 2
SPEC_DATAGRAM = HEADER_LEN + SPEC_PAYLOAD


def _build_crc_table() -> tuple[int, ...]:
    table = []
    for index in range(256):
        crc = index << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _build_crc_table()


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc = ((crc << 8) ^ _CRC_TABLE[((crc >> 8) ^ byte) & 0xFF]) & 0xFFFF
    return crc


def hello_fields(identity: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for token in identity.split()[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value
    return fields


def send_command(sock, board, text: str, timeout: float = 1.0) -> str:
    """Send one control command and return its reply (skipping data packets)."""
    try:
        sock.sendto((text + "\n").encode("ascii"), board)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, _ = sock.recvfrom(2048)
            except socket.timeout:
                return ""
            if not data.startswith(MAGIC):
                return data.decode("ascii", errors="replace").strip()
    except OSError:
        return ""
    return ""


def query_hello(sock, board, timeout: float = 1.0):
    """Ask the board for its HELLO reply; return (identity, channel_names) or None."""
    try:
        sock.sendto(b"HELLO\n", board)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, _ = sock.recvfrom(2048)
            except socket.timeout:
                return None
            if not data.startswith(b"HELLO"):
                continue
            lines = data.decode(errors="replace").splitlines()
            names = []
            for line in lines:
                parts = line.split()
                if len(parts) >= 3 and parts[0] == "CH" and parts[1].isdigit():
                    names.append(parts[2])
            return lines[0], (names or None)
    except OSError:
        return None
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Receive and validate STM32-Spectrum raw v7 UDP samples"
    )
    parser.add_argument("--board", default="192.168.1.60", help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=5.0, help="capture duration")
    parser.add_argument("--csv", help="write frames to this CSV file")
    parser.add_argument("--timeout", type=float, default=3.0, help="no-data timeout")
    parser.add_argument(
        "--no-hello", action="store_true", help="skip HELLO and assume raw v7"
    )
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", args.data_port))
    sock.settimeout(1.0)

    board = (args.board, args.port)
    print(f"control -> {board[0]}:{board[1]}  data <- local :{args.data_port}")

    hello = None if args.no_hello else query_hello(sock, board)
    hello_rate = None
    if hello and not args.no_hello:
        identity, names = hello
        print(f"device: {identity}")
        fields = hello_fields(identity)
        if fields.get("proto") in ("8", "9"):
            print("format: board is in spectrum (v8) mode; switching to raw (v7)")
            print(f"board: {send_command(sock, board, 'STOP')}")
            print(f"board: {send_command(sock, board, 'FORMAT RAW')}")
            hello = query_hello(sock, board)
            if hello is None:
                print("FAIL: no HELLO reply after FORMAT RAW", file=sys.stderr)
                sock.close()
                return 1
            identity, names = hello
            print(f"device: {identity}")
            fields = hello_fields(identity)
        if fields.get("proto") != str(SPEC_VERSION):
            print(
                f"FAIL: board is not reporting protocol v7 (proto={fields.get('proto')})",
                file=sys.stderr,
            )
            sock.close()
            return 1
        hello_rate = int(fields.get("rate", "0") or 0)
        if (
            fields.get("ch") != str(SPEC_CHANNELS)
            or fields.get("frames") != str(SPEC_FRAMES)
            or hello_rate not in SPEC_RATES
        ):
            print(f"FAIL: unexpected raw spectrum HELLO fields: {identity}", file=sys.stderr)
            sock.close()
            return 1
        if not names or len(names) != 2:
            names = ["CH0", "CH1"]
    else:
        print("device: no HELLO reply, assuming raw v7 (CH0/CH1)")
        names = ["CH0", "CH1"]

    sock.sendto(
        b"START\n"
        if args.data_port == 5001
        else f"START {args.data_port}\n".encode("ascii"),
        board,
    )

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            data, _addr = sock.recvfrom(2048)
        except socket.timeout:
            break
        if data.startswith(MAGIC):
            print("warning: data arrived before control acknowledgement")
            break
        print(f"board: {data.decode(errors='replace').strip()}")
        if data.startswith(b"ERR"):
            sock.close()
            return 1
        break

    packets = 0
    invalid = 0
    lost = 0
    frames = 0
    first_seq = None
    expected_seq = None
    first_ts = None
    last_ts = None
    prev_ts = None
    last_tick = None
    max_gap_ms = 0
    stats = [[0xFFFF, 0, 0] for _ in range(SPEC_CHANNELS)]
    version_seen = 0
    start = time.monotonic()
    last_data = start
    csv_file = None
    writer = None

    if args.csv:
        csv_file = open(args.csv, "w", newline="", encoding="utf-8")
        writer = csv.writer(csv_file)
        writer.writerow(["timestamp_ms", "sequence", "frame", *names])

    try:
        while time.monotonic() - start < args.seconds:
            try:
                data, _addr = sock.recvfrom(2048)
            except socket.timeout:
                if time.monotonic() - last_data >= args.timeout:
                    print("error: no data from board", file=sys.stderr)
                    break
                continue

            if len(data) != SPEC_DATAGRAM:
                if len(data) >= 8 and data.startswith(MAGIC):
                    invalid += 1
                continue
            (
                magic,
                version,
                header_len,
                _flags,
                seq,
                ts,
                rate,
                channels,
                nframes,
                payload_bytes,
                crc,
                sync_tick,
            ) = struct.unpack(HEADER_FMT, data[:HEADER_LEN])
            if (
                magic != MAGIC
                or version != SPEC_VERSION
                or header_len != HEADER_LEN
                or channels != SPEC_CHANNELS
                or nframes != SPEC_FRAMES
                or payload_bytes != SPEC_PAYLOAD
                or rate not in SPEC_RATES
                or (hello_rate is not None and rate != hello_rate)
            ):
                invalid += 1
                continue
            payload = data[HEADER_LEN:HEADER_LEN + payload_bytes]
            if crc16_ccitt(payload) != crc:
                invalid += 1
                continue

            if first_seq is None:
                first_seq = seq
                expected_seq = (seq + 1) & 0xFFFFFFFF
                first_ts = ts
            else:
                gap = (seq - expected_seq) & 0xFFFFFFFF
                if gap:
                    lost += gap
                expected_seq = (seq + 1) & 0xFFFFFFFF
            last_ts = ts
            last_tick = sync_tick
            last_data = time.monotonic()
            if prev_ts is not None:
                gap_ms = (ts - prev_ts) & 0xFFFFFFFF
                max_gap_ms = max(max_gap_ms, gap_ms)
            prev_ts = ts
            version_seen = version
            packets += 1
            frames += nframes

            values = struct.unpack(f"<{nframes * channels}H", payload)
            c0 = values[0::2]
            c1 = values[1::2]
            for idx, arr in enumerate((c0, c1)):
                st = stats[idx]
                lo = min(arr)
                hi = max(arr)
                if lo < st[0]:
                    st[0] = lo
                if hi > st[1]:
                    st[1] = hi
                st[2] += sum(arr)
            if writer:
                for idx in range(nframes):
                    writer.writerow([ts, seq, idx, c0[idx], c1[idx]])
    finally:
        try:
            sock.sendto(b"STOP\n", board)
            sock.settimeout(0.5)
            sock.recvfrom(1024)
        except OSError:
            pass
        if csv_file:
            csv_file.close()
        sock.close()

    elapsed = max(time.monotonic() - start, 0.001)
    if packets == 0:
        print("FAIL: no valid raw v7 spectrum packets received", file=sys.stderr)
        return 1

    data_span = (last_ts - first_ts) / 1000.0 if (first_ts is not None and last_ts is not None) else elapsed
    if data_span <= 0:
        data_span = elapsed
    pps = packets / data_span
    kframes = frames / data_span / 1000.0
    ksps_per_ch = frames / data_span / 1000.0

    print()
    print(f"protocol     : v{version_seen}, 2 channels ({names[0]}, {names[1]})")
    print(f"metadata     : {'HELLO descriptors' if hello else 'assumed raw v7'}")
    print(f"packets      : {packets}")
    print(f"frames       : {frames}")
    print(f"invalid      : {invalid}")
    print(f"lost (seq)   : {lost}")
    print(f"max ts gap   : {max_gap_ms} ms")
    if last_tick is not None:
        print(f"last tick    : {last_tick}")
    print(f"packet rate  : {pps:.1f} pps")
    print(f"frame rate   : {kframes:.2f} kFrames/s")
    print(f"sample rate  : {ksps_per_ch:.2f} kSPS/ch")
    for name, st in zip(names, stats):
        avg = st[2] / max(frames, 1)
        print(f"{name} raw       : min {st[0]}  avg {avg:.1f}  max {st[1]}")
    if args.csv:
        print(f"CSV          : {args.csv}")

    if invalid:
        print(f"FAIL: {invalid} invalid packets", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
