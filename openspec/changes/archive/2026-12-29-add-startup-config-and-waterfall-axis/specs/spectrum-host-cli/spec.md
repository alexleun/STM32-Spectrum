# Spec Delta

## ADDED Requirements

### Requirement: GUI launcher startup config option

The `stm32-spectrum spectrum` and `stm32-spectrum hf` commands SHALL accept
`--config PATH` (alias `--project PATH`) and pass the path to the corresponding
GUI so the project loads at startup. An explicitly supplied `--board` SHALL be
forwarded and override the project board. In packaged installs the CLI SHALL
forward `--config <expanded path>` to `STM32-Spectrum.exe` or
`STM32-Spectrum-HF.exe`.

#### Scenario: Launch GUI with startup config

- **WHEN** the operator runs `stm32-spectrum spectrum --config PATH` or `stm32-spectrum hf --config PATH`
- **THEN** the corresponding GUI runner receives the config path and any explicitly supplied board address

#### Scenario: Packaged CLI forwards startup config

- **WHEN** the packaged CLI is run with `--config PATH` for `spectrum` or `hf`
- **THEN** it spawns the matching sibling GUI executable with `--config <expanded PATH>`
- **AND** it includes `--board` only when the operator explicitly supplied it
