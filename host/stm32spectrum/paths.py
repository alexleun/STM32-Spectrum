"""Where the STM32-Spectrum host keeps its files."""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "STM32-Spectrum"


def appdata_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def lock_path() -> Path:
    override = os.environ.get("STM32SPECTRUM_LOCK")
    return Path(override) if override else appdata_dir() / "spectrum.lock"
