"""Triggered capture configuration dialog (host-side scope mode)."""
from __future__ import annotations

from typing import Callable, Sequence

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..trigger import TriggerConfig, TriggerError, TriggerStatus


class TriggerDialog(QDialog):
    """Modeless trigger setup and arm/cancel controls."""

    def __init__(
        self,
        *,
        names: Sequence[str] = (),
        on_arm: Callable[[TriggerConfig], str] | None = None,
        on_cancel: Callable[[], str] | None = None,
        on_error: Callable[[str], None] | None = None,
        config: TriggerConfig | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Triggered capture")
        self.on_arm = on_arm
        self.on_cancel = on_cancel
        self.on_error = on_error
        self._local_error: str | None = None
        self._status = QLabel("state=idle")
        self._status.setWordWrap(True)

        self.source = QComboBox()
        self.source.addItems(["analog", "dio"])
        self.channel = QComboBox()
        for name in names:
            self.channel.addItem(str(name))
        self.edge = QComboBox()
        self.edge.addItems(["rising", "falling", "either"])

        self.level = QSpinBox()
        self.level.setRange(0, 4095)
        self.level.setSuffix(" counts")
        self.hysteresis = QSpinBox()
        self.hysteresis.setRange(0, 4095)
        self.hysteresis.setSuffix(" counts")

        self.mask = QLineEdit("0001")
        self.mask.setMaxLength(6)
        self.value = QLineEdit("0001")
        self.value.setMaxLength(6)
        self.value.setToolTip("16-bit hex masked pattern value; compared as (DIO & mask) == value")

        self.pre = QDoubleSpinBox()
        self.pre.setRange(0.0, 5.0)
        self.pre.setDecimals(3)
        self.pre.setSingleStep(0.05)
        self.pre.setSuffix(" s")
        self.post = QDoubleSpinBox()
        self.post.setRange(0.001, 60.0)
        self.post.setDecimals(3)
        self.post.setSingleStep(0.05)
        self.post.setSuffix(" s")

        self.mode = QComboBox()
        self.mode.addItems(["single", "repeat"])
        self.count = QSpinBox()
        self.count.setRange(1, 100000)
        self.holdoff = QDoubleSpinBox()
        self.holdoff.setRange(0.0, 3600.0)
        self.holdoff.setDecimals(3)
        self.holdoff.setSingleStep(0.1)
        self.holdoff.setSuffix(" s")
        self.timeout = QDoubleSpinBox()
        self.timeout.setRange(0.0, 3600.0)
        self.timeout.setDecimals(3)
        self.timeout.setSingleStep(0.1)
        self.timeout.setSuffix(" s")

        analog_form = QFormLayout()
        analog_form.setContentsMargins(0, 0, 0, 0)
        analog_form.addRow("Analog channel", self.channel)
        analog_form.addRow("Level", self.level)
        analog_form.addRow("Hysteresis", self.hysteresis)
        self.analog_box = QWidget(self)
        self.analog_box.setLayout(analog_form)

        dio_form = QFormLayout()
        dio_form.setContentsMargins(0, 0, 0, 0)
        dio_form.addRow("Mask (hex)", self.mask)
        dio_form.addRow("Value (hex)", self.value)
        self.dio_box = QWidget(self)
        self.dio_box.setLayout(dio_form)

        form = QFormLayout()
        form.addRow("Trigger source", self.source)
        form.addRow("Edge", self.edge)
        form.addRow("Pre-trigger", self.pre)
        form.addRow("Post-trigger", self.post)
        form.addRow("Mode", self.mode)
        form.addRow("Count", self.count)
        form.addRow("Holdoff", self.holdoff)
        form.addRow("Timeout", self.timeout)

        self.arm_button = QPushButton("Arm")
        self.arm_button.clicked.connect(self.arm)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addWidget(self.arm_button)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.analog_box)
        layout.addWidget(self.dio_box)
        layout.addWidget(self._status)
        layout.addLayout(buttons)

        self.source.currentTextChanged.connect(self._sync_fields)
        self._config_widgets = [
            self.source,
            self.channel,
            self.edge,
            self.level,
            self.hysteresis,
            self.mask,
            self.value,
            self.pre,
            self.post,
            self.mode,
            self.count,
            self.holdoff,
            self.timeout,
        ]
        if config is not None:
            self.set_config(config)
        else:
            self._sync_fields()

    # -- configuration -----------------------------------------------------

    def set_names(self, names: Sequence[str]) -> None:
        current = self.channel.currentText()
        self.channel.blockSignals(True)
        self.channel.clear()
        for name in names:
            self.channel.addItem(str(name))
        index = self.channel.findText(current)
        self.channel.setCurrentIndex(index if index >= 0 else 0)
        self.channel.blockSignals(False)

    def set_config(self, config: TriggerConfig) -> None:
        widgets = self._config_widgets
        for widget in widgets:
            widget.blockSignals(True)
        try:
            index = self.source.findText(config.source)
            if index >= 0:
                self.source.setCurrentIndex(index)
            self.set_names([self.channel.itemText(i) for i in range(self.channel.count())])
            channel_index = self.channel.findText(config.channel)
            if channel_index < 0:
                self.channel.addItem(config.channel)
                channel_index = self.channel.findText(config.channel)
            if channel_index >= 0:
                self.channel.setCurrentIndex(channel_index)
            edge_index = self.edge.findText(config.edge)
            if edge_index >= 0:
                self.edge.setCurrentIndex(edge_index)
            self.level.setValue(int(config.threshold))
            self.hysteresis.setValue(int(config.hysteresis))
            self.mask.setText(f"{config.mask:04x}")
            self.value.setText(f"{config.value:04x}")
            self.pre.setValue(float(config.pre_s))
            self.post.setValue(float(config.post_s))
            mode_index = self.mode.findText(config.mode)
            if mode_index >= 0:
                self.mode.setCurrentIndex(mode_index)
            self.count.setValue(int(config.count))
            self.holdoff.setValue(float(config.holdoff_s))
            self.timeout.setValue(float(config.timeout_s))
        finally:
            for widget in widgets:
                widget.blockSignals(False)
            self._sync_fields()

    def config(self) -> TriggerConfig:
        source = self.source.currentText().lower()
        if source == "dio":
            try:
                mask = int(self.mask.text().strip(), 16)
            except ValueError as exc:
                raise TriggerError("trigger mask must be 16-bit hex") from exc
            try:
                value = int(self.value.text().strip(), 16)
            except ValueError as exc:
                raise TriggerError("trigger value must be 16-bit hex") from exc
        else:
            mask = 1
            value = 1
        config = TriggerConfig(
            source=source,
            channel=self.channel.currentText() or "A0",
            edge=self.edge.currentText().lower(),
            threshold=int(self.level.value()),
            hysteresis=int(self.hysteresis.value()),
            mask=mask,
            value=value,
            pre_s=float(self.pre.value()),
            post_s=float(self.post.value()),
            mode=self.mode.currentText().lower(),
            count=int(self.count.value()),
            holdoff_s=float(self.holdoff.value()),
            timeout_s=float(self.timeout.value()),
        )
        return config

    # -- commands ----------------------------------------------------------

    def arm(self) -> bool:
        self._local_error = None
        try:
            config = self.config()
        except TriggerError as exc:
            message = f"ERR {exc}"
            self._local_error = message
            self.set_status(message, error=True)
            if self.on_error is not None:
                self.on_error(message)
            return False
        if self.on_arm is None:
            message = "ERR no active board"
            self._local_error = message
            self.set_status(message, error=True)
            if self.on_error is not None:
                self.on_error(message)
            return False
        reply = self.on_arm(config)
        error = reply.startswith("ERR")
        self._local_error = reply if error else None
        self.set_status(reply, error=error)
        if not error:
            self._set_busy_controls(True)
        return not error

    def cancel(self) -> bool:
        if self.on_cancel is None:
            return False
        reply = self.on_cancel()
        error = reply.startswith("ERR")
        self._local_error = reply if error else None
        self.set_status(reply, error=error)
        if not error:
            self._set_busy_controls(False)
        return not error

    # -- status ------------------------------------------------------------

    def set_status(self, text: str, *, error: bool = False) -> None:
        self._status.setText(text)
        self._status.setStyleSheet("color: #c0392b;" if error else "color: #2e7d32;")

    def status_text(self) -> str:
        return self._status.text()

    def refresh_status(self, status: TriggerStatus) -> None:
        busy = status.state in ("arming", "armed", "triggered", "saving")
        self._set_busy_controls(busy)
        if self._local_error is not None:
            # Keep the last arm/cancel/validation error visible instead of
            # letting the periodic status poll overwrite it.
            self.set_status(self._local_error, error=True)
            return
        text = f"state={status.state} captures={status.captures}"
        if status.message:
            text += f" ({status.message})"
        if status.folder is not None:
            text += f" folder={status.folder}"
        error = bool(status.error) or status.state == "incomplete"
        if status.error:
            text += f" error={status.error}"
        self.set_status(text, error=error)

    def _set_busy_controls(self, busy: bool) -> None:
        for widget in self._config_widgets:
            widget.setEnabled(not busy)
        self.arm_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def _sync_fields(self) -> None:
        is_analog = self.source.currentText().lower() == "analog"
        self.analog_box.setVisible(is_analog)
        self.dio_box.setVisible(not is_analog)
