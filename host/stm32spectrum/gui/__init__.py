"""Qt front end for the STM32-Spectrum host application."""
from __future__ import annotations


def run(**kwargs) -> int:
    from .spectrum_app import run as _run

    return _run(**kwargs)
