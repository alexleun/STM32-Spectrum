STM32-Spectrum host package @VERSION@
=====================================

This folder contains:

  STM32-Spectrum.exe      PySide6 dual-channel desktop spectrum GUI
  STM32-Spectrum-HF.exe   PySide6 single-channel high-frequency GUI (max SPS)
  stm32-spectrum-cli.exe  command line (spectrum, hf, info, status, rate, sig, config)

See README.md in this folder for the full GUI feature list, setup and release
notes. Documentation is included under docs\ (protocol, ADC, development,
pinout, boards, roadmap and the planned M5 analog front end).

Quick start
-----------

1. Connect the NUCLEO-F746ZG board directly with one Ethernet cable.
2. Set the wired adapter to a free address in 192.168.1.0/24, for example
   192.168.1.106 / 255.255.255.0.
3. The STM32-Spectrum board default address is 192.168.1.60. Raw protocol v7 is
   the boot default; the spectrum GUI selects FORMAT SPECTRUM automatically.
4. Start STM32-Spectrum.exe, enter the board address (default 192.168.1.60),
   and click Connect && Start. The window displays CH0/CH1 spectra, waterfall
   and phase, peak/THD/cursor readouts, markers, hold/average traces and the
   dockable Setup & Display panel. Closing the window stops the stream and
   releases the data-port lock.

Command line examples:

  stm32-spectrum-cli.exe --version
  stm32-spectrum-cli.exe info --board 192.168.1.60
  stm32-spectrum-cli.exe status --board 192.168.1.60
  stm32-spectrum-cli.exe config --board 192.168.1.60 --fft 2048 --window blackmanharris --avg 8 --fps 10
  stm32-spectrum-cli.exe rate --board 192.168.1.60 --hz 1000000
  stm32-spectrum-cli.exe sig --board 192.168.1.60 wave sine
  stm32-spectrum-cli.exe spectrum --board 192.168.1.60 --data-port 5002
  stm32-spectrum-cli.exe hf --board 192.168.1.61 --data-port 5002

STM32-Spectrum-HF.exe is for the HF single-channel firmware variant (default
5.4 MSPS, 2.7 MHz span; trial board 192.168.1.61 in this lab). The standard
STM32-Spectrum.exe remains for dual-channel release firmware.

Raw v7 bench tools (tools\udp_receiver.py and tools\spectrum_check.py) are in
the source repository; they auto-switch a board left in FORMAT SPECTRUM back to
FORMAT RAW. Repository links (security policy, contributing guide, issue
tracker and releases) are on GitHub:
https://github.com/alexleun/STM32-Spectrum
