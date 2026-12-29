"""Spectrum-only command-line front end.

The CLI is usable without Qt: only ``stm32-spectrum spectrum`` imports the PySide6 GUI.
Control commands use ``SpectrumClient`` without opening the data socket.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from typing import Callable

from . import __version__
from .pidlock import LockError, PidLock
from .protocol import (
    CONTROL_PORT,
    DATA_PORT,
    SPECTRUM_FFT_SIZES,
    SPECTRUM_RATES,
    SPECTRUM_WINDOW_NAMES,
)
from .spectrum_client import SpectrumClient, SpectrumError

DEFAULT_BOARD = "192.168.1.60"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--board", default=DEFAULT_BOARD, help="board IPv4 address")
    parser.add_argument("--port", type=int, default=CONTROL_PORT, help="UDP control port")
    parser.add_argument(
        "--data-port", type=int, default=DATA_PORT, help="local UDP data port"
    )


def _client(args: argparse.Namespace) -> SpectrumClient:
    return SpectrumClient(args.board, control_port=args.port, data_port=args.data_port)


def _error_text(exc: BaseException) -> str:
    text = str(exc)
    return text if text.startswith("ERR") else f"ERR {text}"


def cmd_info(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        info = client.hello()
        print(f"device : {info.name} fw={info.firmware} proto={info.proto}")
        print(
            f"board  : {info.board} channels={info.channels} "
            f"frames={info.frames} rate={info.rate_hz} Hz"
        )
        print(
            f"config : format={info.format or '-'} fft={info.fft_size} "
            f"window={info.window or '-'} avg={info.avg} fps={info.fps} "
            f"bins={info.bins} raw={int(info.raw_supported)} "
            f"spectrum={int(info.spectrum_supported)}"
        )
        print(
            "channels: "
            + ", ".join(
                f"{desc.name}:{desc.unit} ({desc.scale_uv} uV/count)"
                for desc in info.descriptors
            )
        )
        try:
            print(f"status : {client.command('STATUS')}")
        except SpectrumError:
            pass
        return 0
    finally:
        client.close()


def cmd_status(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        print(client.command("STATUS"))
        return 0
    finally:
        client.close()


def cmd_rate(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        print(client.set_rate(args.hz))
        return 0
    finally:
        client.close()


def cmd_sig(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        command = "SIG"
        if args.arguments:
            command += " " + " ".join(args.arguments)
        print(client.command(command))
        return 0
    finally:
        client.close()


def cmd_config(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        replies: list[str] = []
        if args.format is not None:
            replies.append(client.set_format(args.format))
        if args.rate is not None:
            replies.append(client.set_rate(args.rate))
        if args.fft is not None:
            replies.append(client.set_fft(args.fft))
        if args.window is not None:
            replies.append(client.set_window(args.window))
        if args.avg is not None:
            replies.append(client.set_avg(args.avg))
        if args.fps is not None:
            replies.append(client.set_fps(args.fps))
        if not replies:
            info = client.hello()
            print(
                f"format={info.format} rate={info.rate_hz} fft={info.fft_size} "
                f"window={info.window} avg={info.avg} fps={info.fps} bins={info.bins}"
            )
        else:
            for reply in replies:
                print(reply)
        return 0
    finally:
        client.close()


def _load_spectrum_gui() -> Callable[..., int]:
    from importlib import import_module

    return import_module("stm32spectrum.gui.spectrum_app").run


def _load_spectrum_hf_gui() -> Callable[..., int]:
    from importlib import import_module

    return import_module("stm32spectrum.gui.spectrum_hf_app").run


def cmd_spectrum(args: argparse.Namespace) -> int:
    # In the packaged install the CLI hands off to the separate GUI executable.
    if getattr(sys, "frozen", False):
        from pathlib import Path

        candidate = Path(sys.executable).with_name("STM32-Spectrum.exe")
        if candidate.exists():
            command = [str(candidate)]
            if args.board:
                command += ["--board", args.board]
            command += [
                "--port",
                str(args.port),
                "--data-port",
                str(args.data_port),
            ]
            if args.config:
                command += ["--config", str(Path(args.config).expanduser())]
            if args.no_connect:
                command.append("--no-connect")
            if args.smoke > 0:
                command += ["--smoke", str(args.smoke)]
            subprocess.Popen(command)
            return 0
    try:
        runner = _load_spectrum_gui()
    except ImportError as exc:
        print(f"ERR spectrum GUI not installed: {exc}", file=sys.stderr)
        print(
            'Install it with: python -m pip install -e "host[gui]"',
            file=sys.stderr,
        )
        return 2
    return int(
        runner(
            board=args.board,
            control_port=args.port,
            data_port=args.data_port,
            config_path=args.config,
            smoke_seconds=args.smoke,
            auto_connect=not args.no_connect,
        )
        or 0
    )


def cmd_spectrum_hf(args: argparse.Namespace) -> int:
    # In the packaged install the CLI hands off to the separate HF GUI exe.
    if getattr(sys, "frozen", False):
        from pathlib import Path

        candidate = Path(sys.executable).with_name("STM32-Spectrum-HF.exe")
        if candidate.exists():
            command = [str(candidate)]
            if args.board:
                command += ["--board", args.board]
            command += [
                "--port",
                str(args.port),
                "--data-port",
                str(args.data_port),
            ]
            if args.config:
                command += ["--config", str(Path(args.config).expanduser())]
            if args.no_connect:
                command.append("--no-connect")
            if args.smoke > 0:
                command += ["--smoke", str(args.smoke)]
            subprocess.Popen(command)
            return 0
    try:
        runner = _load_spectrum_hf_gui()
    except ImportError as exc:
        print(f"ERR HF GUI not installed: {exc}", file=sys.stderr)
        print(
            'Install it with: python -m pip install -e "host[gui]"',
            file=sys.stderr,
        )
        return 2
    return int(
        runner(
            board=args.board,
            control_port=args.port,
            data_port=args.data_port,
            config_path=args.config,
            smoke_seconds=args.smoke,
            auto_connect=not args.no_connect,
        )
        or 0
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stm32-spectrum", description="STM32-Spectrum host CLI"
    )
    parser.add_argument("--version", action="version", version=f"stm32-spectrum {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="query board identity and analyzer config")
    _add_common(info)
    info.set_defaults(func=cmd_info)

    status = subparsers.add_parser("status", help="show board STATUS counters")
    _add_common(status)
    status.set_defaults(func=cmd_status)

    rate = subparsers.add_parser("rate", help="set the sample rate while idle")
    _add_common(rate)
    rate.add_argument("--hz", type=int, default=SPECTRUM_RATES[0], choices=SPECTRUM_RATES)
    rate.set_defaults(func=cmd_rate)

    sig = subparsers.add_parser("sig", help="control the PA4 test generator")
    _add_common(sig)
    sig.add_argument(
        "arguments",
        nargs="*",
        help="status, on, off, wave <name>, freq <hz>, amp <counts>, offset <counts>, reset",
    )
    sig.set_defaults(func=cmd_sig)

    config = subparsers.add_parser("config", help="configure the on-board analyzer while idle")
    _add_common(config)
    config.add_argument("--format", choices=("raw", "spectrum"), default=None)
    config.add_argument("--rate", type=int, choices=SPECTRUM_RATES, default=None)
    config.add_argument("--fft", type=int, choices=SPECTRUM_FFT_SIZES, default=None)
    config.add_argument(
        "--window", choices=tuple(SPECTRUM_WINDOW_NAMES), default=None
    )
    config.add_argument("--avg", type=int, default=None, help="averaging 1-64")
    config.add_argument("--fps", type=int, default=None, help="target fps 1-50")
    config.set_defaults(func=cmd_config)

    gui = subparsers.add_parser(
        "spectrum", help="open the on-board FFT spectrum desktop window"
    )
    _add_common(gui)
    gui.set_defaults(board=None)
    gui.add_argument(
        "--config",
        "--project",
        dest="config",
        default=None,
        metavar="PATH",
        help="load a saved project/config file (*.spectrum-project.json) at startup",
    )
    gui.add_argument(
        "--no-connect", action="store_true", help="open the window without connecting"
    )
    gui.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    gui.set_defaults(func=cmd_spectrum)

    hf = subparsers.add_parser(
        "hf", help="open the single-channel high-frequency (max SPS) desktop window"
    )
    _add_common(hf)
    hf.set_defaults(board=None)
    hf.add_argument(
        "--config",
        "--project",
        dest="config",
        default=None,
        metavar="PATH",
        help="load a saved project/config file (*.spectrum-project.json) at startup",
    )
    hf.add_argument(
        "--no-connect", action="store_true", help="open the window without connecting"
    )
    hf.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    hf.set_defaults(func=cmd_spectrum_hf)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (SpectrumError, LockError, OSError) as exc:
        print(_error_text(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
