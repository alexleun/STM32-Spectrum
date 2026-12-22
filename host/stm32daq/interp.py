"""Command interpreter shared by the console pane and, where sensible, the CLI.

Keeping one implementation means a command typed in the window behaves exactly
like the same command in a terminal, including its error messages.
"""
from __future__ import annotations

import math
import time
from dataclasses import replace
from typing import Callable

from .client import DaqClient, DaqError
from .session import Session, SessionError
from .trigger import TriggerConfig, TriggerEngine, TriggerError, TriggerStatus

HELP_TEXT = """\
help                      this list
info                      board identity, rate and channel names
status                    stream counters and recording state
rate <hz>                 set trigger rate (100000/200000/500000/1000000)
sync status               clock role, tick, latch epoch and offsets
sync role <r>             set standalone, master or slave
sync arm                  pulse SYNC on the master and latch the tick
sync rate <hz>            set or label the shared clock rate
sig [args]                PA4 signal generator: status, on, off, wave,
                          freq, amp, offset, reset
dio [args]                16-bit DIO: status, dir, out, set, clr, read,
                          pull, reset (16-bit hex masks)
stream start|stop         start or stop sample streaming
capture [start] [secs]    start a recording, optionally auto-stop
capture stop              stop the recording
mark <text>               add a marker to the current recording
trigger status            show trigger configuration and state
trigger source analog <channel> | dio <bit>
trigger edge rising|falling|either
trigger level <counts>    analog threshold in raw counts
trigger hysteresis <counts>
trigger mask <hex>        DIO masked-pattern condition (mask/value hex)
trigger value <hex>
trigger pre|post <sec>    pre/post window duration
trigger mode single|repeat | count <n> | holdoff <sec>
trigger timeout <sec>     maximum wait for a trigger (0 = forever)
trigger arm|cancel        arm/cancel host triggered capture
stop                      stop streaming and any recording"""


class Interpreter:
    def __init__(
        self,
        client: DaqClient,
        session: Session,
        *,
        schedule: Callable[[float, Callable[[], None]], None] | None = None,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self.client = client
        self.session = session
        self.schedule = schedule
        self.on_change = on_change
        self._streaming = False
        self._clock: dict | None = None
        self._trigger_config = TriggerConfig()
        self.trigger_engine = TriggerEngine(client, session)

    @property
    def streaming(self) -> bool:
        return self._streaming

    @property
    def trigger_config(self) -> TriggerConfig:
        return self._trigger_config

    def set_trigger_config(self, config: TriggerConfig) -> TriggerConfig:
        if self.trigger_engine.busy:
            raise TriggerError("trigger capture is active; cancel before changing configuration")
        validated = self._validated_trigger_config(config)
        self._trigger_config = validated
        self._changed()
        return validated

    def _validated_trigger_config(self, config: TriggerConfig) -> TriggerConfig:
        device = getattr(self.client, "device", None)
        names = tuple(getattr(device, "names", ())) if device is not None else None
        has_dio = getattr(device, "proto", 0) == 6 if device is not None else True
        return config.validate(names, has_dio=has_dio)

    def trigger_arm(
        self,
        *,
        channels: list[str] | None = None,
        run_name: str = "",
        operator: str = "",
        note: str = "",
    ) -> TriggerStatus:
        if self.session.recording:
            raise TriggerError("stop the active recording before arming a trigger")
        validated = self._validated_trigger_config(self._trigger_config)
        status = self.trigger_engine.arm(
            validated,
            channels=channels,
            clock=self._clock,
            run_name=run_name,
            operator=operator,
            note=note,
        )
        if not self._streaming:
            try:
                self.client.start()
            except Exception:
                self.trigger_engine.cancel()
                raise
            self._streaming = True
        self._changed()
        return status

    def trigger_cancel(self) -> TriggerStatus:
        status = self.trigger_engine.cancel()
        self._changed()
        return status

    def trigger_abort(self, reason: str) -> TriggerStatus:
        status = self.trigger_engine.abort(reason)
        self._changed()
        return status

    def trigger_status_text(self) -> str:
        status = self.trigger_engine.status()
        cfg = self._trigger_config
        parts = [f"state={status.state}", f"source={cfg.source}"]
        if cfg.source == "analog":
            parts.extend(
                [
                    f"channel={cfg.channel}",
                    f"edge={cfg.edge}",
                    f"level={cfg.threshold}",
                    f"hysteresis={cfg.hysteresis}",
                ]
            )
        else:
            parts.extend(
                [
                    f"edge={cfg.edge}",
                    f"mask={cfg.mask:04x}",
                    f"value={cfg.value:04x}",
                ]
            )
        parts.extend(
            [
                f"pre={cfg.pre_s:g}",
                f"post={cfg.post_s:g}",
                f"mode={cfg.mode}",
                f"count={cfg.count}",
                f"holdoff={cfg.holdoff_s:g}",
                f"timeout={cfg.timeout_s:g}",
                f"captures={status.captures}",
            ]
        )
        if status.folder is not None:
            parts.append(f"folder={status.folder}")
        if status.error:
            parts.append(f"error={status.error}")
        return " ".join(parts)

    # -- entry point -------------------------------------------------------

    def execute(self, line: str) -> str:
        text = line.strip()
        if not text:
            return ""
        parts = text.split()
        command = parts[0].lower()

        try:
            if command == "help":
                return HELP_TEXT
            if command == "info":
                return self._info()
            if command == "status":
                return self._status()
            if command == "rate":
                return self._rate(parts[1:])
            if command == "sig":
                return self._sig(parts[1:])
            if command == "dio":
                return self._dio(parts[1:])
            if command == "sync":
                return self._sync(parts[1:])
            if command == "stream":
                return self._stream(parts[1:])
            if command == "capture":
                return self._capture(parts[1:])
            if command == "trigger":
                return self._trigger(parts[1:])
            if command == "mark":
                return self._mark(text[4:].strip())
            if command == "stop":
                return self._stop_all()
        except (DaqError, SessionError, TriggerError) as exc:
            text = str(exc)
            return text if text.startswith("ERR") else f"ERR {text}"

        return f"ERR unknown command '{parts[0]}' (type help)"

    # -- commands ----------------------------------------------------------

    def _info(self) -> str:
        device = self.client.device
        if device is None:
            device = self.client.hello()
        lines = [
            f"device   : {device.name} fw={device.firmware} proto={device.proto}",
            f"board    : {device.board}  channels={device.channels} frames={device.frames}",
            f"rate     : {device.rate_hz} Hz",
            f"clock    : {getattr(device, 'clock_role', 'standalone')}",
            "channels : " + ", ".join(device.names),
        ]
        mode = getattr(device, "mode", "")
        if mode:
            lines.insert(3, f"mode     : {mode}")
        return "\n".join(lines)

    def _status(self) -> str:
        stats = self.client.snapshot()
        recording = "on" if self.session.recording else "off"
        line = (
            f"stream={'on' if self._streaming else 'off'} packets={stats.packets} "
            f"frames={stats.frames} pps={stats.pps:.1f} invalid={stats.invalid} "
            f"lost={stats.lost} gap={stats.sync_gaps} "
            f"missing={stats.missing_frames} unknown={stats.timeline_unknown} "
            f"rate={stats.rate_hz} port={self.client.data_port} "
            f"recording={recording}"
        )
        if self.session.recording:
            line += f" elapsed={self.session.elapsed_s:.3f}s folder={self.session.folder}"
        trigger_state = self.trigger_engine.state
        if trigger_state != "idle":
            line += f" trigger={trigger_state}"
        return line

    def _rate(self, arguments: list[str]) -> str:
        if not arguments:
            stats = self.client.snapshot()
            return f"OK rate {stats.rate_hz} Hz"
        try:
            requested = int(arguments[0])
        except ValueError:
            device = self.client.device
            if getattr(device, "proto", 0) == 7:
                return "ERR rate expects 100000, 200000, 500000 or 1000000"
            return "ERR rate expects 10000, 5000, 2000 or 1000"
        try:
            reply = self.client.set_rate(requested)
        except DaqError as exc:
            text = str(exc)
            if text.startswith("ERR rate expects"):
                return text
            raise
        self._changed()
        return reply

    def _sig(self, arguments: list[str]) -> str:
        return self.client.sig(" ".join(arguments))

    def _dio(self, arguments: list[str]) -> str:
        return self.client.dio(" ".join(arguments))

    def _sync(self, arguments: list[str]) -> str:
        action = arguments[0].lower() if arguments else "status"
        if action == "status":
            fields = self.client.sync_status()
            order = ("role", "tick", "latched", "epoch", "armed", "rate", "meas", "lost")
            return " ".join(f"{key}={fields[key]}" for key in order if key in fields)
        if action == "role":
            if len(arguments) < 2:
                return "ERR sync role expects standalone, master or slave"
            reply = self.client.sync_role(arguments[1])
            self._clock = None
            self._changed()
            return reply
        if action == "arm":
            before = self.client.sync_status()
            reply = self.client.sync_arm()
            self._clock = None
            deadline = time.monotonic() + 0.5
            after = before
            while time.monotonic() < deadline:
                after = self.client.sync_status()
                try:
                    if int(after.get("epoch", "0")) > int(before.get("epoch", "0")):
                        break
                except ValueError:
                    break
                time.sleep(0.02)
            role = after.get("role", "standalone")
            latched = after.get("latched", "no")
            fresh = latched.isdigit()
            self._clock = {
                "role": role,
                "master": self.client.board if role == "master" else None,
                "armed": fresh,
                "latched_tick": int(latched) if fresh else None,
                "offset_ticks": 0 if role == "master" else None,
            }
            return reply
        if action == "rate":
            if len(arguments) < 2:
                return "ERR sync rate expects 10000, 5000, 2000 or 1000"
            try:
                hz = int(arguments[1])
            except ValueError:
                return "ERR sync rate expects 10000, 5000, 2000 or 1000"
            reply = self.client.sync_rate(hz)
            self._changed()
            return reply
        return "ERR sync expects status, role, arm or rate"

    def _stream(self, arguments: list[str]) -> str:
        action = arguments[0].lower() if arguments else ""
        if action == "start":
            reply = self.client.start()
            self._streaming = True
            self._changed()
            return reply
        if action == "stop":
            if self.trigger_engine.busy:
                self.trigger_engine.abort("stream stopped")
            reply = self.client.stop()
            self._streaming = False
            self._changed()
            return reply
        return "ERR stream expects start or stop"

    def _trigger(self, arguments: list[str]) -> str:
        if not arguments or arguments[0].lower() == "status":
            return self.trigger_status_text()
        action = arguments[0].lower()
        rest = arguments[1:]
        if action == "source":
            if len(rest) != 2:
                return "ERR trigger source expects analog <channel> or dio <bit>"
            kind = rest[0].lower()
            if kind == "analog":
                candidate = replace(self._trigger_config, source="analog", channel=rest[1])
                self.set_trigger_config(candidate)
                return f"OK trigger source analog {self._trigger_config.channel}"
            if kind == "dio":
                try:
                    bit = int(rest[1], 10)
                except ValueError:
                    bit = -1
                if not 0 <= bit <= 15:
                    return "ERR trigger source dio expects bit 0-15"
                mask = 1 << bit
                candidate = replace(
                    self._trigger_config, source="dio", mask=mask, value=mask
                )
                self.set_trigger_config(candidate)
                return f"OK trigger source dio {bit}"
            return "ERR trigger source expects analog <channel> or dio <bit>"
        if action == "edge":
            if len(rest) != 1 or rest[0].lower() not in ("rising", "falling", "either"):
                return "ERR trigger edge expects rising, falling or either"
            self.set_trigger_config(replace(self._trigger_config, edge=rest[0].lower()))
            return f"OK trigger edge {self._trigger_config.edge}"
        if action in ("level", "hysteresis", "count"):
            if len(rest) != 1:
                return f"ERR trigger {action} expects an integer"
            try:
                value = int(rest[0], 10)
            except ValueError:
                return f"ERR trigger {action} expects an integer"
            field_name = {"level": "threshold", "hysteresis": "hysteresis", "count": "count"}[action]
            self.set_trigger_config(replace(self._trigger_config, **{field_name: value}))
            return f"OK trigger {action} {value}"
        if action in ("mask", "value"):
            if len(rest) != 1:
                return f"ERR trigger {action} expects a 16-bit hex value"
            try:
                value = int(rest[0], 16)
            except ValueError:
                value = -1
            if not 0 <= value <= 0xFFFF:
                return f"ERR trigger {action} expects a 16-bit hex value"
            candidate = replace(self._trigger_config, **{action: value})
            self.set_trigger_config(candidate)
            normalized = getattr(self._trigger_config, action)
            return f"OK trigger {action} {normalized:04x}"
        if action in ("pre", "post", "holdoff", "timeout"):
            if len(rest) != 1:
                return f"ERR trigger {action} expects seconds"
            try:
                value = float(rest[0])
            except ValueError:
                value = math.nan
            field_name = {"pre": "pre_s", "post": "post_s", "holdoff": "holdoff_s", "timeout": "timeout_s"}[action]
            candidate = replace(self._trigger_config, **{field_name: value})
            self.set_trigger_config(candidate)
            current = getattr(self._trigger_config, field_name)
            return f"OK trigger {action} {current:g}"
        if action == "mode":
            if len(rest) != 1 or rest[0].lower() not in ("single", "repeat"):
                return "ERR trigger mode expects single or repeat"
            self.set_trigger_config(replace(self._trigger_config, mode=rest[0].lower()))
            return f"OK trigger mode {self._trigger_config.mode}"
        if action == "arm":
            status = self.trigger_arm()
            return f"OK trigger armed state={status.state}"
        if action == "cancel":
            if not self.trigger_engine.busy:
                return "ERR trigger is not active"
            status = self.trigger_cancel()
            return f"OK trigger cancelled state={status.state}"
        return (
            "ERR trigger expects status, source, edge, level, hysteresis, mask, "
            "value, pre, post, mode, count, holdoff, timeout, arm or cancel"
        )

    def _capture(self, arguments: list[str]) -> str:
        if self.trigger_engine.busy:
            return "ERR trigger capture is active; cancel it first"
        if arguments and arguments[0].lower() == "stop":
            return self._stop_capture()

        seconds = 0.0
        if arguments and arguments[0].lower() == "start":
            arguments = arguments[1:]
        if arguments:
            try:
                seconds = float(arguments[0])
            except ValueError:
                return "ERR capture expects an optional duration in seconds"
            if seconds < 0:
                return "ERR capture duration must be positive"

        if not self._streaming:
            self.client.start()
            self._streaming = True

        folder = self.session.start(clock=self._clock)
        if seconds > 0:
            if self.schedule is None:
                self._stop_capture()
                return "ERR auto-stop unsupported in this front end"
            self.schedule(seconds, self._scheduled_stop)
        self._changed()
        return f"OK capture {folder}"

    def _scheduled_stop(self) -> None:
        try:
            if self.session.recording:
                self._stop_capture()
        except SessionError:
            pass

    def _stop_capture(self) -> str:
        if not self.session.recording:
            return "ERR capture is not running"
        summary = self.session.stop()
        counts = summary.get("counts", {})
        self._changed()
        return (
            f"OK capture stopped: {counts.get('blocks', 0)} blocks, "
            f"{summary.get('duration_s', 0.0):.2f} s"
        )

    def _mark(self, text: str) -> str:
        if not text:
            return "ERR mark expects text"
        when = self.session.mark(text)
        self._changed()
        return f"OK mark {when:.3f}s {text}"

    def _stop_all(self) -> str:
        messages = []
        if self.trigger_engine.busy:
            status = self.trigger_engine.abort("stop requested")
            messages.append(
                "trigger incomplete" if status.state == "incomplete" else "trigger cancelled"
            )
        if self.session.recording:
            messages.append(self._stop_capture())
        if self._streaming:
            messages.append(self.client.stop())
            self._streaming = False
        self._changed()
        return "; ".join(messages) if messages else "OK already stopped"

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()
