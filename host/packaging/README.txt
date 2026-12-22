STM32-Spectrum host package @VERSION@
=====================================

This folder contains the retained portable Windows host tools:

  STM32-DAQ.exe         legacy host window
  STM32-DAQ-Viewer.exe  offline capture viewer
  daq.exe               command line (info/check/monitor/capture/rate/ui/view/spectrum)

The spectrum desktop GUI (PySide6) is launched from the host source tree:

  python -m stm32daq.gui.spectrum_app --board 192.168.1.60 --data-port 5002
  # or, after installing host[gui]: daq spectrum --data-port 5002

Quick start
-----------

1. Connect the board directly with one Ethernet cable.
2. Set the wired adapter to a free address in 192.168.1.0/24, for example
   192.168.1.106 / 255.255.255.0.
3. The STM32-Spectrum board default address is 192.168.1.60. Raw v7 is the
   boot default; spectrum analysis is selected with FORMAT SPECTRUM.
4. Use daq.exe --version and daq.exe info --board 192.168.1.60 to check the
   CLI and board link. On the legacy window, use the board address field and
   Connect; File > Exit (Ctrl+Q) disconnects cleanly.

No board at hand? The source simulator and GUI tests run without hardware:

  $env:PYTHONPATH = Join-Path $PWD 'host'
  python -m pytest host\tests -q

Documentation lives in the repository rather than in this package: see
README.md, docs/UDP_PROTOCOL.md, docs/ADC_CONFIG.md and docs/DEVELOPMENT.md.
