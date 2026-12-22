"""Command-line front end.

The CLI is deliberately usable without the GUI dependencies: it imports only the
core package until ``daq ui`` is asked to open the window.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import time
from typing import Callable

from . import __version__
from .client import ClientStats, DaqClient, DaqError
from .paths import resolve_capture_root
from .pidlock import LockError, PidLock
from .protocol import RATE_PRESETS
from .session import Session, SessionError
from .trigger import TriggerConfig, TriggerEngine, TriggerError

DEFAULT_BOARD = "192.168.1.60"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--board", default=DEFAULT_BOARD, help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")


def _client(args: argparse.Namespace) -> DaqClient:
    return DaqClient(args.board, control_port=args.port, data_port=args.data_port)


class _ChannelStats:
    __slots__ = ("low", "high", "total", "squares", "count")

    def __init__(self) -> None:
        self.low = 0xFFFF
        self.high = 0
        self.total = 0
        self.squares = 0
        self.count = 0

    def add(self, value: int) -> None:
        self.low = min(self.low, value)
        self.high = max(self.high, value)
        self.total += value
        self.squares += value * value
        self.count += 1

    @property
    def average(self) -> float:
        return self.total / self.count if self.count else 0.0

    @property
    def deviation(self) -> float:
        if self.count < 2:
            return 0.0
        mean = self.average
        return math.sqrt(max(self.squares / self.count - mean * mean, 0.0))

    @property
    def peak_to_peak(self) -> int:
        return self.high - self.low


def _classify(average: float) -> str:
    if average < 50.0:
        return "near GND"
    if average > 4045.0:
        return "near VDDA"
    return "mid / floating"


def _status_line(stats: ClientStats) -> str:
    return (
        f"pps={stats.pps:6.1f} frames={stats.frames:8d} invalid={stats.invalid:3d} "
        f"lost={stats.lost:4d} gap={stats.sync_gaps:3d} "
        f"missing={stats.missing_frames:6d} "
        f"unknown={stats.timeline_unknown:2d} rate={stats.rate_hz:5d} "
        f"{'link' if stats.connected else 'silent'}"
    )


# -- commands --------------------------------------------------------------


def cmd_info(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        device = client.hello()
        print(f"device : {device.name} fw={device.firmware} proto={device.proto}")
        print(
            f"board  : {device.board} channels={device.channels} "
            f"frames={device.frames} rate={device.rate_hz} Hz"
        )
        print("channels: " + ", ".join(device.names))
        try:
            fields = client.status()
            keys = (
                "link",
                "stream",
                "tx",
                "skip",
                "test_skip",
                "pbuf_alloc_fail",
                "udp_send_fail",
                "link_unavailable",
                "rate",
                "port",
                "fault",
            )
            status = " ".join(f"{key}={fields.get(key, '-')}" for key in keys)
            print(f"status : {status}")
        except DaqError:
            pass
        return 0
    finally:
        client.close()


def cmd_check(args: argparse.Namespace) -> int:
    client = _client(args)
    stats = [_ChannelStats() for _ in range(17)]
    blocks = 0
    try:
        with PidLock():
            device = client.connect()
            names = device.names
            stats = [_ChannelStats() for _ in names]
            client.start()

            def collect(block) -> None:
                nonlocal blocks
                if block.channels != len(stats):
                    return
                blocks += 1
                for frame in block.values:
                    for channel, value in enumerate(frame):
                        stats[channel].add(value)

            client.subscribe(collect)
            _wait(args.seconds)
            client.unsubscribe(collect)
            client.stop()
            snapshot = client.snapshot()
    finally:
        client.close()

    if blocks == 0:
        print("FAIL: no valid packets received", file=sys.stderr)
        return 1

    vref = stats[names.index("VREF")]
    vdda = (1.210 * 4095.0 / vref.average) if vref.average > 0 else 0.0
    print(
        f"packets {snapshot.packets} frames {snapshot.frames} "
        f"invalid {snapshot.invalid} lost {snapshot.lost} channels {len(names)}"
    )
    print(f"VDDA estimate from VREFINT: {vdda:.3f} V (VREF avg {vref.average:.1f})")
    print()
    print(f"{'ch':<5} {'min':>6} {'avg':>8} {'max':>6} {'pp':>6} {'std':>6} {'volts':>8}  state")
    for name, channel_stats in zip(names, stats):
        volts = channel_stats.average * vdda / 4095.0
        print(
            f"{name:<5} {channel_stats.low:>6} {channel_stats.average:>8.1f} "
            f"{channel_stats.high:>6} {channel_stats.peak_to_peak:>6} "
            f"{channel_stats.deviation:>6.1f} {volts:>8.3f}  {_classify(channel_stats.average)}"
        )
    return 0 if snapshot.invalid == 0 else 1


def cmd_monitor(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        with PidLock():
            client.connect()
            client.start()
            print(_status_line(client.snapshot()))
            deadline = time.monotonic() + args.seconds if args.seconds > 0 else None
            try:
                while deadline is None or time.monotonic() < deadline:
                    time.sleep(args.interval)
                    print(_status_line(client.snapshot()), flush=True)
            except KeyboardInterrupt:
                pass
            client.stop()
        return 0
    finally:
        client.close()


def _hex_arg(text: str) -> int:
    return int(str(text), 16)


def _trigger_config_from_args(args: argparse.Namespace) -> TriggerConfig:
    source = args.trigger_source
    common = dict(
        edge=args.trigger_edge,
        pre_s=args.pre,
        post_s=args.post,
        mode=args.trigger_mode,
        count=args.trigger_count,
        holdoff_s=args.holdoff,
        timeout_s=args.trigger_timeout,
    )
    if source == "analog":
        return TriggerConfig(
            source="analog",
            channel=args.trigger_channel or "A0",
            threshold=args.trigger_level,
            hysteresis=args.trigger_hysteresis,
            **common,
        )
    if source == "dio":
        if args.trigger_bit is not None:
            if args.trigger_mask is not None or args.trigger_value is not None:
                raise TriggerError("use --trigger-bit or --trigger-mask/--trigger-value, not both")
            if not 0 <= args.trigger_bit <= 15:
                raise TriggerError("trigger bit must be 0-15")
            mask = 1 << args.trigger_bit
            value = mask
        else:
            mask = 1 if args.trigger_mask is None else int(args.trigger_mask)
            value = mask if args.trigger_value is None else int(args.trigger_value)
        return TriggerConfig(
            source="dio",
            mask=mask,
            value=value,
            **common,
        )
    raise TriggerError("trigger source must be analog or dio")


def _print_trigger_summary(folder, summary: dict) -> None:
    counts = summary.get("counts", {})
    trigger = summary.get("trigger", {})
    print(f"session : {folder}")
    print(f"status  : {summary.get('status', '?')}")
    print(f"blocks  : {counts.get('blocks', 0)}")
    print(f"frames  : {counts.get('frames', 0)}")
    print(f"invalid : {counts.get('invalid_packets', 0)}")
    print(f"lost    : {counts.get('lost_packets', 0)}")
    if trigger:
        print(
            "trigger : "
            f"state={trigger.get('state', '?')} time_s={trigger.get('time_s', '?')} "
            f"sequence={trigger.get('sequence', '?')} frame={trigger.get('frame_index', '?')}"
        )
        if trigger.get("error"):
            print(f"error   : {trigger['error']}")
    print(f"duration: {summary.get('duration_s', 0.0):.2f} s")


def _cmd_capture_triggered(args: argparse.Namespace, client: DaqClient) -> int:
    if args.seconds > 0:
        print(
            "ERR --seconds is for continuous capture; use --trigger-timeout with a trigger",
            file=sys.stderr,
        )
        return 1
    session: Session | None = None
    engine: TriggerEngine | None = None
    captured: list[dict] = []
    streaming_started = False
    status = None
    try:
        with PidLock():
            client.connect()
            session = Session(
                client,
                capture_root=resolve_capture_root(args.out),
                capture_format=getattr(args, "format", "csv"),
            )
            channels = (
                [name.strip() for name in args.channels.split(",") if name.strip()]
                if args.channels
                else None
            )
            config = _trigger_config_from_args(args)
            engine = TriggerEngine(
                client,
                session,
                on_capture=lambda summary: captured.append(summary),
            )
            engine.arm(
                config,
                channels=channels,
                run_name=args.run_name,
                operator=args.operator,
                note=args.note,
            )
            # Stream starts after the engine has subscribed so the first block is
            # never missed by the trigger evaluator.
            client.start()
            streaming_started = True
            print(f"armed trigger: source={config.source} edge={config.edge}", flush=True)
            try:
                while True:
                    status = engine.poll()
                    if status.state in ("complete", "incomplete"):
                        break
                    if not engine.busy:
                        break
                    time.sleep(0.02)
            except KeyboardInterrupt:
                status = engine.abort("capture interrupted")
            status = engine.status()
            if status.state not in ("complete", "incomplete"):
                if engine.busy:
                    status = engine.abort("capture interrupted")
                status = engine.status()
            try:
                client.stop()
            except DaqError:
                pass
            streaming_started = False
    finally:
        if engine is not None and engine.busy:
            try:
                engine.abort("capture interrupted")
            except Exception:
                pass
        if session is not None and session.recording:
            try:
                session.stop()
            except Exception:
                pass
        if streaming_started:
            try:
                client.stop()
            except Exception:
                pass
        client.close()

    folders = list(engine.folders) if engine is not None else []
    for index, summary in enumerate(captured):
        folder = folders[index] if index < len(folders) else "?"
        _print_trigger_summary(folder, summary)

    if status is None or status.state == "idle":
        message = status.error if status is not None and status.error else (
            status.message if status is not None else "trigger did not complete"
        )
        print(f"ERR trigger: {message}", file=sys.stderr)
        return 1
    if status.state != "complete":
        print("FAIL: triggered capture incomplete", file=sys.stderr)
        return 1
    if not captured:
        print("FAIL: no triggered capture recorded", file=sys.stderr)
        return 1
    if any(summary.get("status") != "complete" for summary in captured):
        print("FAIL: triggered capture incomplete", file=sys.stderr)
        return 1
    counts = captured[-1].get("counts", {})
    if counts.get("blocks", 0) == 0:
        print("FAIL: no data recorded", file=sys.stderr)
        return 1
    return 0 if counts.get("invalid_packets", 0) == 0 else 1


def cmd_capture(args: argparse.Namespace) -> int:
    client = _client(args)
    if getattr(args, "trigger_source", None):
        return _cmd_capture_triggered(args, client)
    session: Session | None = None
    try:
        with PidLock():
            client.connect()
            session = Session(
                client,
                capture_root=resolve_capture_root(args.out),
                capture_format=getattr(args, "format", "csv"),
            )
            channels = (
                [name.strip() for name in args.channels.split(",") if name.strip()]
                if args.channels
                else None
            )
            folder = session.start(
                run_name=args.run_name,
                operator=args.operator,
                note=args.note,
                channels=channels,
            )
            client.start()
            print(f"capturing {args.seconds or 'until Ctrl+C'} s -> {folder}", flush=True)
            try:
                if args.seconds > 0:
                    time.sleep(args.seconds)
                else:
                    while True:
                        time.sleep(0.25)
            except KeyboardInterrupt:
                pass
            summary = session.stop()
            session = None
            client.stop()
    finally:
        if session is not None and session.recording:
            session.stop()
        client.close()

    counts = summary.get("counts", {})
    print(f"session : {folder}")
    print(f"blocks  : {counts.get('blocks', 0)}")
    print(f"frames  : {counts.get('frames', 0)}")
    print(f"invalid : {counts.get('invalid_packets', 0)}")
    print(f"lost    : {counts.get('lost_packets', 0)}")
    print(
        f"timeline: gaps={counts.get('sync_gaps', 0)} "
        f"missing_frames={counts.get('missing_frames', 0)} "
        f"unknown={counts.get('timeline_unknown', 0)} "
        f"restarts={counts.get('timeline_restarts', 0)}"
    )
    print(f"duration: {summary.get('duration_s', 0.0):.2f} s")

    if counts.get("blocks", 0) == 0:
        print("FAIL: no data recorded", file=sys.stderr)
        return 1
    return 0 if counts.get("invalid_packets", 0) == 0 else 1


def cmd_rate(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.set_rate(args.hz)
        print(reply)
        return 0
    finally:
        client.close()


def cmd_sync(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        arguments = list(args.arguments)
        action = arguments[0].lower() if arguments else "status"
        if action in ("role", "rate"):
            if len(arguments) < 2:
                print(f"ERR sync {action} needs a value", file=sys.stderr)
                return 1
            reply = (
                client.sync_role(arguments[1])
                if action == "role"
                else client.sync_rate(int(arguments[1]))
            )
            print(reply)
            return 0
        if action == "arm":
            print(client.sync_arm())
            return 0
        fields = client.sync_status()
        order = ("role", "tick", "latched", "epoch", "armed", "rate", "meas", "lost")
        print(" ".join(f"{key}={fields[key]}" for key in order if key in fields))
        return 0
    except (DaqError, ValueError) as exc:
        print(f"ERR sync: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def cmd_sig(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.sig(" ".join(args.arguments))
        print(reply)
        return 0 if not reply.startswith("ERR") else 1
    finally:
        client.close()


def cmd_dio(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.dio(" ".join(args.arguments))
        print(reply)
        return 0
    except DaqError as exc:
        message = str(exc)
        print(message if message.startswith("ERR") else f"ERR {message}", file=sys.stderr)
        return 1
    finally:
        client.close()


def cmd_ui(args: argparse.Namespace) -> int:
    # In a packaged install the CLI deliberately does not carry Qt; if the
    # window executable sits beside it, hand the request over instead.
    if getattr(sys, "frozen", False):
        from pathlib import Path

        candidate = Path(sys.executable).with_name("STM32-DAQ.exe")
        if candidate.exists():
            command = [str(candidate)]
            if args.smoke > 0:
                command += ["--smoke", str(args.smoke)]
            subprocess.Popen(command)
            return 0

    try:
        run = _load_gui()
    except ImportError as exc:
        print(f"ERR GUI not installed: {exc}", file=sys.stderr)
        print('Install it with: python -m pip install -e "host[gui]"', file=sys.stderr)
        return 2
    return int(
        run(
            board=args.board,
            control_port=args.port,
            data_port=args.data_port,
            smoke_seconds=args.smoke,
        )
        or 0
    )


def _load_gui() -> Callable[..., int]:
    # import_module keeps PyInstaller from pulling Qt into the CLI executable:
    # only the window build imports the GUI package directly.
    from importlib import import_module

    return import_module("stm32daq.gui.app").run


def cmd_spectrum_gui(args: argparse.Namespace) -> int:
    try:
        from importlib import import_module

        runner = import_module("stm32daq.gui.spectrum_app").run
    except ImportError as exc:
        print(f"ERR spectrum GUI not installed: {exc}", file=sys.stderr)
        print('Install it with: python -m pip install -e "host[gui]"', file=sys.stderr)
        return 2
    return int(
        runner(
            board=args.board,
            control_port=args.port,
            data_port=args.data_port,
            smoke_seconds=args.smoke,
            auto_connect=not args.no_connect,
        )
        or 0
    )


def cmd_view(args: argparse.Namespace) -> int:
    try:
        from importlib import import_module

        viewer = import_module("stm32daq.gui.viewer")
    except ImportError as exc:
        print(f"ERR capture viewer requires the GUI extra: {exc}", file=sys.stderr)
        return 1
    return int(viewer.run(args.path, smoke_seconds=getattr(args, "smoke", 0.0)))


def _wait(seconds: float) -> None:
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="daq", description="STM32-DAQ host tools")
    parser.add_argument("--version", action="version", version=f"daq {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="query board identity and channels")
    _add_common(info)
    info.set_defaults(func=cmd_info)

    check = subparsers.add_parser("check", help="per-channel statistics")
    _add_common(check)
    check.add_argument("--seconds", type=float, default=3.0)
    check.set_defaults(func=cmd_check)

    monitor = subparsers.add_parser("monitor", help="live counters")
    _add_common(monitor)
    monitor.add_argument("--seconds", type=float, default=0.0)
    monitor.add_argument("--interval", type=float, default=2.0)
    monitor.set_defaults(func=cmd_monitor)

    capture = subparsers.add_parser("capture", help="record a session")
    _add_common(capture)
    capture.add_argument("--seconds", type=float, default=0.0)
    capture.add_argument("--out", default=None, help="capture root folder")
    capture.add_argument(
        "--format",
        choices=("csv", "daq"),
        default="csv",
        help="capture format: csv text or compact binary .daq",
    )
    capture.add_argument("--channels", default=None, help="comma-separated channel names to log")
    capture.add_argument("--run-name", default="")
    capture.add_argument("--operator", default="")
    capture.add_argument("--note", default="")
    capture.add_argument("--trigger-source", choices=("analog", "dio"), default=None)
    capture.add_argument("--trigger-channel", default=None)
    capture.add_argument("--trigger-edge", choices=("rising", "falling", "either"), default="rising")
    capture.add_argument("--trigger-level", type=int, default=2048)
    capture.add_argument("--trigger-hysteresis", type=int, default=16)
    capture.add_argument("--trigger-bit", type=int, default=None)
    capture.add_argument("--trigger-mask", type=_hex_arg, default=None)
    capture.add_argument("--trigger-value", type=_hex_arg, default=None)
    capture.add_argument("--pre", type=float, default=0.5)
    capture.add_argument("--post", type=float, default=0.1)
    capture.add_argument("--trigger-mode", choices=("single", "repeat"), default="single")
    capture.add_argument("--trigger-count", type=int, default=1)
    capture.add_argument("--holdoff", type=float, default=0.0)
    capture.add_argument("--trigger-timeout", type=float, default=0.0)
    capture.set_defaults(func=cmd_capture)

    rate = subparsers.add_parser("rate", help="set the trigger rate")
    _add_common(rate)
    rate.add_argument("--hz", type=int, default=RATE_PRESETS[0], choices=RATE_PRESETS)
    rate.set_defaults(func=cmd_rate)

    sync = subparsers.add_parser("sync", help="shared clock: role, arm, status")
    _add_common(sync)
    sync.add_argument(
        "arguments",
        nargs="*",
        help="status, role <standalone|master|slave>, arm, rate <hz>",
    )
    sync.set_defaults(func=cmd_sync)

    sig = subparsers.add_parser("sig", help="control the PA4 signal generator")
    _add_common(sig)
    sig.add_argument(
        "arguments",
        nargs="*",
        help="on, off, wave <name>, freq <hz>, amp <counts>, offset <counts>, reset",
    )
    sig.set_defaults(func=cmd_sig)

    dio = subparsers.add_parser("dio", help="control the 16-bit digital I/O port")
    _add_common(dio)
    dio.add_argument(
        "arguments",
        nargs="*",
        help="status, dir <mask>, out <mask>, set <mask>, clr <mask>, read, pull <mode>, reset",
    )
    dio.set_defaults(func=cmd_dio)

    ui = subparsers.add_parser("ui", help="open the window")
    _add_common(ui)
    ui.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    ui.set_defaults(func=cmd_ui)

    spectrum = subparsers.add_parser(
        "spectrum", help="open the on-board FFT spectrum desktop window"
    )
    _add_common(spectrum)
    spectrum.add_argument(
        "--no-connect", action="store_true", help="open the window without connecting"
    )
    spectrum.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    spectrum.set_defaults(func=cmd_spectrum_gui)

    view = subparsers.add_parser(
        "view", help="open a capture folder or data file in the viewer window"
    )
    view.add_argument(
        "path", nargs="?", default=None, help="capture folder or data.daq/data.csv"
    )
    view.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    view.set_defaults(func=cmd_view)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DaqError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except LockError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except SessionError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except TriggerError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
