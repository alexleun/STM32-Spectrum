STM32-Spectrum host package @VERSION@
=====================================

This folder contains:

  STM32-Spectrum.exe    PySide6 desktop spectrum GUI
  daq.exe               command line (spectrum, info, status, rate, sig, config)

Quick start
-----------

1. Connect the NUCLEO-F746ZG board directly with one Ethernet cable.
2. Set the wired adapter to a free address in 192.168.1.0/24, for example
   192.168.1.106 / 255.255.255.0.
3. The STM32-Spectrum board default address is 192.168.1.60. Raw protocol v7 is
   the boot default; the spectrum GUI selects FORMAT SPECTRUM automatically.
4. Start STM32-Spectrum.exe, enter the board address (default 192.168.1.60),
   and click Connect && Start. The window displays CH0/CH1 spectra and
   waterfall, peak/THD/cursor readouts and analyzer controls. Closing the window
   stops the stream and releases the data-port lock.

Command line examples:

  daq.exe --version
  daq.exe info --board 192.168.1.60
  daq.exe status --board 192.168.1.60
  daq.exe config --board 192.168.1.60 --fft 2048 --window blackmanharris --avg 8 --fps 10
  daq.exe rate --board 192.168.1.60 --hz 1000000
  daq.exe sig --board 192.168.1.60 wave sine
  daq.exe spectrum --board 192.168.1.60 --data-port 5002

Raw v7 bench tools (tools\udp_receiver.py and tools\spectrum_check.py) are in
the source repository; they auto-switch a board left in FORMAT SPECTRUM back to
FORMAT RAW. Documentation is included under docs\ and in README.md.
