#!/usr/bin/env python3
"""Capture and validate a protocol v7 raw dual-channel spectrum stream.

The board boots into raw v7 mode (UDP port 5000) with a common test tone wired
from PA4 (DAC1_OUT1) to both A0 (PA3 / CH0) and A1 (PC0 / CH1). By default the
tool enables a 5 kHz sine on PA4 (up to 31.25 kHz), switches a proto=8 board
back to FORMAT RAW, captures the v7 stream, validates header/CRC/sequence/length,
reports rates and per-channel statistics, and estimates the CH0/CH1 fractional
sample lag by normalized cross-correlation. Exit code 0 requires no invalid
packets, no sequence gaps, a detectable common signal, and |skew| within
--limit-us.

Usage:
  python tools/spectrum_check.py --board 192.168.1.60 --data-port 5002 --seconds 5
  python tools/spectrum_check.py --board 192.168.1.60 --data-port 5002 --no-setup
"""
from __future__ import annotations

import argparse
import math
import socket
import struct
import sys
import time
from array import array

MAGIC = b"DAQ1"
HEADER_FMT = "<4sBBHIIIHHHHI"
HEADER_LEN = 32
SPEC_VERSION = 7
SPEC_CHANNELS = 2
SPEC_FRAMES = 256
SPEC_RATES = (100000, 200000, 500000, 1000000)
SPEC_RATE = SPEC_RATES[0]
SPEC_PAYLOAD = 1024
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


def command(control: socket.socket, board: tuple[str, int], text: str,
            timeout: float = 1.5) -> str:
    control.settimeout(timeout)
    control.sendto((text + "\n").encode("ascii"), board)
    data, _ = control.recvfrom(4096)
    return data.decode("ascii", errors="replace").strip()


def query_hello(control: socket.socket, board: tuple[str, int]):
    try:
        reply = command(control, board, "HELLO")
    except (socket.timeout, OSError):
        return None
    lines = reply.splitlines()
    if not lines or not lines[0].startswith("HELLO "):
        return None
    fields: dict[str, str] = {}
    for token in lines[0].split()[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value
    names: list[str] = []
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "CH" and parts[1].isdigit():
            names.append(parts[2])
    return lines[0], fields, names


def configure_tone(control: socket.socket, board: tuple[str, int],
                   tone_hz: float) -> bool:
    commands = (
        "SIG WAVE SINE",
        f"SIG FREQ {tone_hz:.3f}",
        "SIG AMP 1600",
        "SIG OFFSET 2048",
        "SIG ON",
    )
    for text in commands:
        try:
            reply = command(control, board, text)
        except (socket.timeout, OSError):
            print(f"warning: {text}: no reply", file=sys.stderr)
            return False
        if reply.startswith("ERR"):
            print(f"warning: {text}: {reply}", file=sys.stderr)
            return False
    return True


def stop_tone(control: socket.socket, board: tuple[str, int]) -> None:
    try:
        command(control, board, "SIG OFF", timeout=0.5)
    except OSError:
        pass


def estimate_lag_samples(ref: array, test: array, max_lag: int = 8,
                         max_frames: int = 131072):
    """Return (lag_samples, best_corr) for corr(lag)=sum ref[i]*test[i+lag].

    Positive lag means the test waveform matches a later test sample against
    the reference; a channel sampled later by d samples peaks at lag = -d.
    """
    n = min(len(ref), len(test), max_frames)
    if n < 1024:
        return None, 0.0
    x = [float(v) for v in ref[:n]]
    y = [float(v) for v in test[:n]]
    mx = sum(x) / n
    my = sum(y) / n
    x = [v - mx for v in x]
    y = [v - my for v in y]
    lags = list(range(-max_lag, max_lag + 1))
    corrs: list[float] = []
    for lag in lags:
        if lag >= 0:
            xs = x[: n - lag]
            ys = y[lag:]
        else:
            xs = x[-lag:]
            ys = y[: n + lag]
        m = len(xs)
        if m < 512:
            corrs.append(0.0)
            continue
        ex = sum(v * v for v in xs)
        ey = sum(v * v for v in ys)
        if ex <= 0.0 or ey <= 0.0:
            corrs.append(0.0)
            continue
        dot = sum(a * b for a, b in zip(xs, ys))
        corrs.append(dot / math.sqrt(ex * ey))
    peak = max(range(len(corrs)), key=corrs.__getitem__)
    delta = 0.0
    if 0 < peak < len(corrs) - 1:
        y0, y1, y2 = corrs[peak - 1], corrs[peak], corrs[peak + 1]
        denom = y0 - 2.0 * y1 + y2
        if denom != 0.0:
            delta = 0.5 * (y0 - y2) / denom
            if abs(delta) > 1.0:
                delta = 0.0
    return lags[peak] + delta, corrs[peak]


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture and validate a v7 spectrum stream and common-tone skew")
    parser.add_argument("--board", default="192.168.1.60")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--timeout", type=float, default=3.0, help="no-data timeout")
    parser.add_argument("--tone-hz", type=float, default=5000.0,
                        help="PA4 setup sine frequency (Hz)")
    parser.add_argument("--no-setup", action="store_true",
                        help="do not enable PA4; use an external common tone")
    parser.add_argument("--limit-us", type=float, default=1.0,
                        help="pass/fail bound for |CH1-CH0 sample skew| in microseconds")
    parser.add_argument("--no-lag", action="store_true",
                        help="skip the common-tone lag/correlation check")
    args = parser.parse_args()

    board = (args.board, args.port)
    control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    control.bind(("", 0))
    data_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    data_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    data_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    data_sock.bind(("", args.data_port))
    data_sock.settimeout(1.0)

    tone_on = False
    try:
        hello = query_hello(control, board)
        if hello is None:
            print("FAIL: no HELLO reply", file=sys.stderr)
            return 1
        identity, fields, names = hello
        print(f"device : {identity}")
        if fields.get("proto") in ("8", "9"):
            print("format : board is in spectrum mode; switching to raw v7")
            try:
                stop_reply = command(control, board, "STOP")
                raw_reply = command(control, board, "FORMAT RAW")
                print(f"format : {stop_reply}; {raw_reply}")
            except (socket.timeout, OSError) as exc:
                print(f"FAIL: could not switch board to raw format: {exc}", file=sys.stderr)
                return 1
            hello = query_hello(control, board)
            if hello is None:
                print("FAIL: no HELLO reply after FORMAT RAW", file=sys.stderr)
                return 1
            identity, fields, names = hello
            print(f"device : {identity}")
        if fields.get("proto") != str(SPEC_VERSION):
            print(f"FAIL: board is not reporting protocol v7 (proto={fields.get('proto')})",
                  file=sys.stderr)
            return 1
        hello_rate = int(fields.get("rate", "0") or 0)
        if (fields.get("ch") != "2" or fields.get("frames") != "256"
                or hello_rate not in SPEC_RATES):
            print(f"FAIL: unexpected spectrum HELLO fields: {identity}", file=sys.stderr)
            return 1
        if names and len(names) == 2:
            ch_names = tuple(names)
        else:
            ch_names = ("CH0", "CH1")

        if not args.no_setup:
            tone_on = configure_tone(control, board, args.tone_hz)
            if not tone_on:
                print("FAIL: could not configure PA4 test tone (use --no-setup for external tone)",
                      file=sys.stderr)
                return 1

        start_cmd = f"START {args.data_port}"
        start_reply = command(control, board, start_cmd)
        if not start_reply.startswith("OK START"):
            print(f"FAIL: {start_reply}", file=sys.stderr)
            return 1

        packets = 0
        invalid = 0
        lost = 0
        rate_seen = hello_rate
        expected_seq = None
        first_seq = None
        first_ts = None
        last_ts = None
        last_tick = None
        frames_total = 0
        stats = [[0xFFFF, 0, 0, 0.0] for _ in range(2)]  # min max count sumsq
        sums = [0, 0]
        ch0 = array("H")
        ch1 = array("H")
        max_store = 262144
        start = time.monotonic()
        last_data = start

        while time.monotonic() - start < args.seconds:
            try:
                data, _ = data_sock.recvfrom(2048)
            except socket.timeout:
                if time.monotonic() - last_data >= args.timeout:
                    print("error: no data from board", file=sys.stderr)
                    break
                continue
            if len(data) < 8 or not data.startswith(MAGIC):
                continue
            if len(data) != SPEC_DATAGRAM:
                invalid += 1
                continue
            fields_h = struct.unpack_from(HEADER_FMT, data, 0)
            (_magic, version, header_len, flags, seq, ts, rate, channels,
             frames, payload_bytes, crc, sync_tick) = fields_h
            if (version != SPEC_VERSION or header_len != HEADER_LEN
                    or channels != SPEC_CHANNELS or frames != SPEC_FRAMES
                    or payload_bytes != SPEC_PAYLOAD
                    or rate != hello_rate or rate not in SPEC_RATES):
                invalid += 1
                continue
            rate_seen = rate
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
            packets += 1
            frames_total += frames

            vals = array("H")
            vals.frombytes(payload)
            c0 = vals[0::2]
            c1 = vals[1::2]
            for ci, arr in ((0, c0), (1, c1)):
                st = stats[ci]
                lo = min(arr)
                hi = max(arr)
                if lo < st[0]:
                    st[0] = lo
                if hi > st[1]:
                    st[1] = hi
                st[2] += len(arr)
                st[3] += sum(v * v for v in arr)
                sums[ci] += sum(arr)
            if len(ch0) < max_store:
                room = max_store - len(ch0)
                ch0.extend(c0[:room])
                ch1.extend(c1[:room])
    finally:
        try:
            control.sendto(b"STOP\n", board)
            control.settimeout(0.5)
            control.recvfrom(1024)
        except OSError:
            pass
        if tone_on:
            stop_tone(control, board)
        data_sock.close()
        control.close()

    if packets == 0:
        print("FAIL: no valid v7 spectrum packets received", file=sys.stderr)
        return 1

    elapsed = (last_ts - first_ts) / 1000.0 if (first_ts is not None and last_ts is not None) else 0.0
    if elapsed <= 0:
        elapsed = max(time.monotonic() - start, 0.001)
    pps = packets / elapsed
    per_ch_rate = frames_total / elapsed

    print(f"channels     : 2 ({ch_names[0]}, {ch_names[1]})")
    print(f"packets      : {packets}")
    print(f"frames       : {frames_total}")
    print(f"invalid      : {invalid}")
    print(f"lost (seq)   : {lost}")
    print(f"last tick    : {last_tick}")
    print(f"packet rate  : {pps:.1f} pps")
    print(f"sample rate  : {per_ch_rate:.1f} SPS/ch ({per_ch_rate / 1000.0:.2f} kSPS/ch)")
    for ci, name in enumerate(ch_names):
        min_v, max_v, count, sumsq = stats[ci]
        avg = sums[ci] / count if count else 0.0
        var = max(sumsq / count - avg * avg, 0.0) if count else 0.0
        print(f"{name} raw       : min {min_v} avg {avg:.1f} max {max_v} "
              f"pp {max_v - min_v} std {math.sqrt(var):.1f}")

    lag_ok = True
    if not args.no_lag:
        lag, corr = estimate_lag_samples(ch0, ch1)
        if lag is None:
            print("lag          : insufficient samples")
            lag_ok = False
        else:
            skew_us = -lag * (1e6 / rate_seen)
            print(f"correlation  : best {corr:.4f} at lag {lag:+.4f} samples")
            print(f"skew         : CH1 vs CH0 {skew_us:+.4f} us "
                  f"(limit +/-{args.limit_us:g} us, 1 sample = {1e6 / rate_seen:.1f} us)")
            if corr < 0.5:
                print("FAIL: no common signal detected on CH0/CH1 (is PA4 wired to A0 and A1?)",
                      file=sys.stderr)
                lag_ok = False
            elif abs(skew_us) > args.limit_us:
                print(f"FAIL: skew {skew_us:+.3f} us exceeds +/-{args.limit_us:g} us",
                      file=sys.stderr)
                lag_ok = False

    if invalid or lost:
        print(f"FAIL: invalid={invalid} lost={lost}", file=sys.stderr)
        return 1
    if not lag_ok:
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
