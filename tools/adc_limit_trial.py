#!/usr/bin/env python3
"""Bench capture/validation tool for the STM32-Spectrum ADC-limit trial.

Unlike tools/udp_receiver.py (fixed 2-channel/256-frame production raw v7),
this tool accepts the self-describing trial raw layout:
  channels=1 frames=512  dual/triple interleaved single channel (1024 B)
  channels=2 frames=256  dual simultaneous (1024 B)
  channels=3 frames=168  triple simultaneous (1008 B)

It can optionally set trial mode/clock/resolution/rate before capture.

Examples:
  python tools/adc_limit_trial.py --board 192.168.1.61 --rate 1800000 --seconds 10
  python tools/adc_limit_trial.py --board 192.168.1.61 --clock 144 --mode dual --rate 2400000 --seconds 10
  python tools/adc_limit_trial.py --board 192.168.1.61 --mode triple_interl --rate 5400000 --seconds 10
"""
from __future__ import annotations

import argparse
import math
import socket
import struct
import sys
import time

MAGIC = b"DAQ1"
HEADER_FMT = "<4sBBHIIIHHHHI"
HEADER_LEN = 32
RAW_VERSION = 7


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


def command(sock: socket.socket, board: tuple[str, int], text: str, timeout: float = 1.0) -> str:
    sock.sendto((text + "\n").encode("ascii"), board)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data, _addr = sock.recvfrom(4096)
        except socket.timeout:
            break
        if data.startswith(MAGIC):
            continue
        return data.decode("ascii", errors="replace").strip()
    return ""


def query_hello(sock: socket.socket, board: tuple[str, int]) -> str:
    sock.sendto(b"HELLO\n", board)
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        try:
            data, _addr = sock.recvfrom(4096)
        except socket.timeout:
            break
        if data.startswith(b"HELLO"):
            return data.decode("ascii", errors="replace").strip()
    return ""


def setup_trial(args: argparse.Namespace, sock: socket.socket, board: tuple[str, int]) -> bool:
    commands: list[str] = []
    if args.mode:
        commands.append(f"ADCMODE {args.mode}")
    if args.clock:
        commands.append(f"CLOCK {int(args.clock)}")
    if args.res:
        commands.append(f"RES {int(args.res)}")
    if args.rate:
        commands.append(f"RATE {int(args.rate)}")
    commands.append("FORMAT RAW")
    for text in commands:
        reply = command(sock, board, text)
        print(f"> {text} -> {reply}")
        if not reply.startswith("OK"):
            print(f"FAIL: command rejected: {text} -> {reply}", file=sys.stderr)
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", default="192.168.1.61", help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5002, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=10.0, help="capture duration")
    parser.add_argument("--timeout", type=float, default=3.0, help="no-data timeout")
    parser.add_argument("--mode", choices=("dual", "dual_interl", "triple_interl", "triple_simul"))
    parser.add_argument("--clock", type=int, choices=(144, 216))
    parser.add_argument("--res", type=int, choices=(12, 10, 8))
    parser.add_argument("--rate", type=int)
    parser.add_argument("--no-setup", action="store_true", help="do not change trial settings")
    parser.add_argument("--csv", help="optional sample CSV (small captures only)")
    parser.add_argument("--max-samples", type=int, default=0, help="stop after N captured blocks (0=duration)")
    args = parser.parse_args()

    board = (args.board, args.port)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    except OSError:
        pass
    sock.bind(("", args.data_port))
    sock.settimeout(0.5)

    try:
        hello = query_hello(sock, board)
        if hello:
            print(f"HELLO: {hello}")
        if not args.no_setup and not setup_trial(args, sock, board):
            return 1
        reset_reply = command(sock, board, "RESET")
        if reset_reply:
            print(f"> RESET -> {reset_reply}")

        start_cmd = "START" if args.data_port == 5001 else f"START {args.data_port}"
        sock.sendto((start_cmd + "\n").encode("ascii"), board)
        ack = ""
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            try:
                data, _addr = sock.recvfrom(4096)
            except socket.timeout:
                break
            if data.startswith(MAGIC):
                continue
            ack = data.decode("ascii", errors="replace").strip()
            break
        print(f"> {start_cmd} -> {ack}")
        if not ack.startswith("OK START"):
            return 1
        print(f"STATUS before: {command(sock, board, 'STATUS')}")

        packets = 0
        invalid = 0
        lost = 0
        frames = 0
        channels_seen: int | None = None
        frames_seen: int | None = None
        rate_seen: int | None = None
        first_seq: int | None = None
        expected_seq: int | None = None
        first_ts: int | None = None
        last_ts: int | None = None
        prev_ts: int | None = None
        max_gap_ms = 0
        stats: list[list[float]] = []
        csv_file = None
        if args.csv:
            csv_file = open(args.csv, "w", encoding="utf-8", newline="")
            csv_file.write("timestamp_ms,sequence,sample_index,channel,value\n")

        start = time.monotonic()
        last_data = start
        try:
            while time.monotonic() - start < args.seconds:
                try:
                    data, _addr = sock.recvfrom(4096)
                except socket.timeout:
                    if time.monotonic() - last_data >= args.timeout:
                        print("error: no data from board", file=sys.stderr)
                        break
                    continue
                if len(data) < HEADER_LEN or not data.startswith(MAGIC):
                    continue
                (
                    _magic,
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
                    version != RAW_VERSION
                    or header_len != HEADER_LEN
                    or channels not in (1, 2, 3)
                    or nframes == 0
                    or payload_bytes != nframes * channels * 2
                    or len(data) != HEADER_LEN + payload_bytes
                ):
                    invalid += 1
                    continue
                payload = data[HEADER_LEN:]
                if crc16_ccitt(payload) != crc:
                    invalid += 1
                    continue

                if channels_seen is None:
                    channels_seen = channels
                    frames_seen = nframes
                    rate_seen = rate
                    stats = [[float("inf"), float("-inf"), 0.0, 0.0, 0] for _ in range(channels)]
                elif channels != channels_seen or nframes != frames_seen:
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
                last_data = time.monotonic()
                if prev_ts is not None:
                    max_gap_ms = max(max_gap_ms, (ts - prev_ts) & 0xFFFFFFFF)
                prev_ts = ts

                values = struct.unpack(f"<{nframes * channels}H", payload)
                if channels == 1:
                    # Single-channel interleaved stream: chronological samples.
                    per_ch = [values]
                else:
                    per_ch = [values[c::channels] for c in range(channels)]
                for ci, arr in enumerate(per_ch):
                    st = stats[ci]
                    lo = min(arr)
                    hi = max(arr)
                    total = sum(arr)
                    total_sq = sum(v * v for v in arr)
                    if lo < st[0]:
                        st[0] = float(lo)
                    if hi > st[1]:
                        st[1] = float(hi)
                    st[2] += total
                    st[3] += total_sq
                    st[4] += len(arr)
                    if csv_file is not None and packets < 64:
                        for si, value in enumerate(arr):
                            csv_file.write(f"{ts},{seq},{si},{ci},{value}\n")

                packets += 1
                frames += nframes
                if args.max_samples and packets >= args.max_samples:
                    break
        finally:
            try:
                command(sock, board, "STOP")
            except OSError:
                pass
            status_after = command(sock, board, "STATUS")
            if csv_file is not None:
                csv_file.close()

        if packets == 0 or channels_seen is None or frames_seen is None:
            print("FAIL: no valid trial raw packets received", file=sys.stderr)
            return 1
        elapsed = max(time.monotonic() - start, 1e-6)
        data_span = (last_ts - first_ts) / 1000.0 if (first_ts is not None and last_ts is not None) else elapsed
        if data_span <= 0:
            data_span = elapsed
        pps = packets / data_span
        frames_per_s = frames / data_span
        per_ch_rate = frames_per_s
        total_sps = frames_per_s * channels
        print()
        print(f"layout       : channels={channels_seen} frames={frames_seen} payload={frames_seen * channels_seen * 2} B")
        print(f"header rate  : {rate_seen} Hz")
        print(f"packets      : {packets}  invalid={invalid}  lost={lost}")
        print(f"packet rate  : {pps:.1f} pps  max ts gap={max_gap_ms} ms")
        print(f"measured rate: {per_ch_rate:.1f} SPS/ch  total={total_sps:.1f} samples/s")
        for ci, st in enumerate(stats):
            n = max(st[4], 1)
            mean = st[2] / n
            rms = math.sqrt(max(st[3] / n, 0.0))
            print(f"  CH{ci}: min={int(st[0])} max={int(st[1])} mean={mean:.2f} rms={rms:.2f}")
        print(f"STATUS after : {status_after}")
        if status_after.startswith("STATUS"):
            fields = hello_fields(status_after)
            print(
                "board counters: "
                f"acq_drop={fields.get('acq_drop', '?')} "
                f"acq_err={fields.get('acq_err', '?')} "
                f"tx={fields.get('tx', '?')} "
                f"skip={fields.get('skip', '?')} "
                f"pbuf_alloc_fail={fields.get('pbuf_alloc_fail', '?')} "
                f"udp_send_fail={fields.get('udp_send_fail', '?')}"
            )
        return 0 if invalid == 0 and lost == 0 else 2
    finally:
        sock.close()


if __name__ == "__main__":
    raise SystemExit(main())
