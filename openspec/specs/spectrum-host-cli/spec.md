# spectrum-host-cli Specification

## Purpose

Defines the spectrum-only command-line tooling for controlling and inspecting
an STM32-Spectrum board and launching the Windows spectrum GUI.

## Requirements

### Requirement: Spectrum-only host CLI

The `stm32-spectrum` command-line tool SHALL support only STM32-Spectrum
operations: `spectrum` to launch the PySide6 desktop window, `info` and
`status` to query the board, `rate` to set the sample rate, `sig` to control
the PA4 generator, and `config` to set format/FFT/window/averaging/fps while
idle. Commands SHALL accept `--board`, `--port` and `--data-port`; errors SHALL
print an `ERR` message and exit non-zero. Qt SHALL be imported only when
`stm32-spectrum spectrum` is invoked.

#### Scenario: Configure on-board analyzer from CLI

- **WHEN** the operator runs `stm32-spectrum config --board 192.168.1.60 --fft 2048 --window blackmanharris --avg 8 --fps 10`
- **THEN** the CLI sends the corresponding UDP control commands and prints their OK replies

#### Scenario: Invalid/control error

- **WHEN** the board replies `ERR RATE BUSY` or is unreachable
- **THEN** the CLI prints an error to stderr and exits non-zero

#### Scenario: Launch spectrum GUI

- **WHEN** the operator runs `stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002`
- **THEN** the PySide6 spectrum window is launched and the CLI stays Qt-free until this command

#### Scenario: Coexist with STM32-DAQ

- **WHEN** STM32-Spectrum and STM32-DAQ host tools are installed on the same computer
- **THEN** the spectrum CLI command is `stm32-spectrum`, the import package is `stm32spectrum`, and neither shadows `daq`/`stm32daq`
