"""Launch the single-channel High-Frequency PySide6 GUI with PID lock."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from ..pidlock import LockError, PidLock


def run(
    *,
    board: str | None = None,
    control_port: int = 5000,
    data_port: int = 5001,
    config_path: str | Path | None = None,
    smoke_seconds: float = 0.0,
    auto_connect: bool = True,
) -> int:
    if smoke_seconds <= 0 and "--smoke" in sys.argv:
        index = sys.argv.index("--smoke")
        try:
            smoke_seconds = float(sys.argv[index + 1]) if index + 1 < len(sys.argv) else 3.0
        except ValueError:
            smoke_seconds = 3.0

    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("STM32-Spectrum HF")
    lock = PidLock()
    try:
        lock.acquire()
    except LockError as exc:
        QMessageBox.critical(None, "STM32-Spectrum HF", str(exc))
        return 1

    from .spectrum_hf_window import SpectrumHFWindow

    window = SpectrumHFWindow(
        board=board or "192.168.1.60",
        control_port=control_port,
        data_port=data_port,
        auto_connect=auto_connect,
    )
    if config_path:
        try:
            window.load_project(Path(config_path).expanduser())
        except Exception as exc:
            print(f"Config error: {exc}", file=sys.stderr)
            QMessageBox.critical(
                None,
                "STM32-Spectrum HF",
                f"Could not load config file:\n{config_path}\n\n{exc}",
            )
            window.close()
            lock.release()
            return 1
        if board:
            window.board_edit.setText(board)
    window.show()
    if smoke_seconds > 0:
        QTimer.singleShot(int(smoke_seconds * 1000), window.close)
    try:
        return int(application.exec())
    finally:
        lock.release()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="STM32-Spectrum HF single-channel GUI")
    parser.add_argument("--board", default=None)
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument(
        "--config",
        "--project",
        dest="config",
        default=None,
        metavar="PATH",
        help="load a saved project/config file (*.spectrum-project.json) at startup",
    )
    parser.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    parser.add_argument("--no-connect", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    return run(
        board=args.board,
        control_port=args.port,
        data_port=args.data_port,
        config_path=args.config,
        smoke_seconds=args.smoke,
        auto_connect=not args.no_connect,
    )


if __name__ == "__main__":
    raise SystemExit(main())
