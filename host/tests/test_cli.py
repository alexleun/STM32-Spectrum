from __future__ import annotations

import pytest

from stm32spectrum import __version__, cli, protocol as p
from stm32spectrum.spectrum_client import SpectrumError


class FakeClient:
    def __init__(self, board: str = "192.168.1.60", **kwargs) -> None:
        self.board = board
        self.kwargs = kwargs
        self.commands: list[str] = []
        self.closed = False
        self.fail_with: Exception | None = None

    def hello(self) -> p.DeviceInfo:
        return p.parse_hello(
            "HELLO stm32-spectrum fw=1.3.0 proto=7 ch=2 frames=256 rate=100000 "
            "dio=0 board=192.168.1.60 up=5s format=raw fft=4096 window=hann "
            "avg=4 fps=15 bins=2049 raw=1 spectrum=1\n"
            "CH 0 CH0 V 811\nCH 1 CH1 V 811\nCHEND"
        )

    def command(self, command: str) -> str:
        self.commands.append(command)
        if self.fail_with is not None:
            raise self.fail_with
        if command == "STATUS":
            return (
                "STATUS link=up stream=off tx=0 skip=0 rate=100000 "
                "format=raw fft=4096 window=hann avg=4 fps=15 bins=2049"
            )
        if command.startswith("SIG"):
            return f"OK {command} state=off wave=sine freq=1000.000"
        return f"OK {command}"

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

    def close(self) -> None:
        self.closed = True
        self.commands.append("CLOSE")


@pytest.fixture()
def fake(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(cli, "_client", lambda args: client)
    return client


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert f"stm32-spectrum {__version__}" in capsys.readouterr().out


def test_info(fake: FakeClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["info", "--board", "192.168.1.60"]) == 0
    out = capsys.readouterr().out
    assert "device : stm32-spectrum fw=1.3.0 proto=7" in out
    assert "board  : 192.168.1.60 channels=2 frames=256 rate=100000 Hz" in out
    assert "config : format=raw fft=4096 window=hann avg=4 fps=15 bins=2049" in out
    assert "CH0:V" in out and "CH1:V" in out
    assert "STATUS link=up" in out
    assert fake.closed is True


def test_status_and_rate(fake: FakeClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["status"]) == 0
    assert "STATUS link=up" in capsys.readouterr().out

    assert cli.main(["rate", "--hz", "200000"]) == 0
    assert capsys.readouterr().out.strip() == "OK RATE 200000"
    assert "RATE 200000" in fake.commands


def test_sig(fake: FakeClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sig", "wave", "triangle"]) == 0
    assert "OK SIG wave triangle" in capsys.readouterr().out
    assert "SIG wave triangle" in fake.commands

    fake.fail_with = SpectrumError("ERR SIG freq range")
    assert cli.main(["sig", "freq", "1"]) == 1
    err = capsys.readouterr().err
    assert err.strip() == "ERR SIG freq range"


def test_config(fake: FakeClient, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(
        [
            "config",
            "--fft",
            "2048",
            "--window",
            "blackmanharris",
            "--avg",
            "8",
            "--fps",
            "10",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "OK FFT 2048" in out
    assert "OK WINDOW blackmanharris" in out
    assert "OK AVG 8" in out
    assert "OK FPS 10" in out
    assert [c for c in fake.commands if c in (
        "FFT 2048", "WINDOW blackmanharris", "AVG 8", "FPS 10"
    )] == ["FFT 2048", "WINDOW blackmanharris", "AVG 8", "FPS 10"]

    assert cli.main(["config"]) == 0
    assert "format=raw rate=100000 fft=4096" in capsys.readouterr().out


def test_control_error_exits_nonzero(
    fake: FakeClient, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.fail_with = SpectrumError("ERR RATE BUSY")
    assert cli.main(["rate", "--hz", "500000"]) == 1
    err = capsys.readouterr().err
    assert err.strip() == "ERR RATE BUSY"


def test_spectrum_command_parses() -> None:
    args = cli.build_parser().parse_args(
        ["spectrum", "--board", "127.0.0.1", "--data-port", "5002", "--no-connect"]
    )
    assert args.command == "spectrum"
    assert args.board == "127.0.0.1"
    assert args.data_port == 5002
    assert args.no_connect is True
    assert args.config is None


def test_spectrum_config_dispatches(monkeypatch) -> None:
    called: dict = {}

    def fake_runner(**kwargs):
        called.update(kwargs)
        return 0

    monkeypatch.setattr(cli, "_load_spectrum_gui", lambda: fake_runner)
    assert (
        cli.main(
            [
                "spectrum",
                "--config",
                "site.spectrum-project.json",
                "--data-port",
                "5002",
                "--no-connect",
            ]
        )
        == 0
    )
    assert called["board"] is None
    assert called["config_path"] == "site.spectrum-project.json"
    assert called["data_port"] == 5002
    assert called["auto_connect"] is False

    args = cli.build_parser().parse_args(
        ["spectrum", "--project", "other.spectrum-project.json"]
    )
    assert args.config == "other.spectrum-project.json"
    assert args.board is None


def test_frozen_cli_forwards_config(tmp_path, monkeypatch) -> None:
    import sys

    exe = tmp_path / "stm32-spectrum-cli.exe"
    exe.write_text("", encoding="utf-8")
    (tmp_path / "STM32-Spectrum.exe").write_text("", encoding="utf-8")
    (tmp_path / "STM32-Spectrum-HF.exe").write_text("", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    calls: list[list[str]] = []
    monkeypatch.setattr(cli.subprocess, "Popen", lambda command: calls.append(command))
    assert (
        cli.main(
            [
                "spectrum",
                "--board",
                "192.168.1.61",
                "--data-port",
                "5002",
                "--config",
                "site.spectrum-project.json",
            ]
        )
        == 0
    )
    assert calls[-1] == [
        str(tmp_path / "STM32-Spectrum.exe"),
        "--board",
        "192.168.1.61",
        "--port",
        "5000",
        "--data-port",
        "5002",
        "--config",
        "site.spectrum-project.json",
    ]
    assert (
        cli.main(["hf", "--config", "hf.spectrum-project.json", "--no-connect"])
        == 0
    )
    assert calls[-1] == [
        str(tmp_path / "STM32-Spectrum-HF.exe"),
        "--port",
        "5000",
        "--data-port",
        "5001",
        "--config",
        "hf.spectrum-project.json",
        "--no-connect",
    ]


def test_hf_command_parses_and_dispatches(monkeypatch) -> None:
    args = cli.build_parser().parse_args(
        ["hf", "--board", "192.168.1.61", "--data-port", "5002", "--no-connect"]
    )
    assert args.command == "hf"
    assert args.board == "192.168.1.61"
    assert args.no_connect is True
    called: dict = {}

    def fake_runner(**kwargs):
        called.update(kwargs)
        return 0

    monkeypatch.setattr(cli, "_load_spectrum_hf_gui", lambda: fake_runner)
    assert cli.main(["hf", "--board", "192.168.1.61", "--data-port", "5002", "--no-connect"]) == 0
    assert called["board"] == "192.168.1.61"
    assert called["data_port"] == 5002
    assert called["auto_connect"] is False


def test_spectrum_reports_missing_gui(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing():
        raise ImportError("PySide6 not installed")

    monkeypatch.setattr(cli, "_load_spectrum_gui", missing)
    assert cli.main(["spectrum"]) == 2
    assert "spectrum GUI not installed" in capsys.readouterr().err
