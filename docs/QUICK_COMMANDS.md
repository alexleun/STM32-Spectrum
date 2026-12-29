# Quick command tips

Board defaults: `192.168.1.60` production/release board, `192.168.1.61`
trial/HF board. Use `COM6` for the release board and `COM7` for the trial board.

## First-time setup

```bat
fetch-deps.cmd
```

## Build and flash firmware

### Low speed — production dual-channel (100 kSPS–1 MSPS/ch)

```bat
:: Clean Debug build and flash to default .60 board
build.cmd -Clean
build.cmd
flash.cmd
monitor.cmd -Port COM6 -Seconds 6

:: Production firmware on trial board .61
build.cmd -BoardIp 192.168.1.61
flash.cmd -BoardIp 192.168.1.61
```

### High speed — HF single-channel (5.4 MSPS default)

```bat
:: Build and flash HF firmware to trial board .61
build.cmd -Hf -BoardIp 192.168.1.61
flash.cmd -Hf -BoardIp 192.168.1.61
monitor.cmd -Port COM7 -Seconds 6
```

HF profiles selectable in the HF GUI/CLI: 5.4 MSPS max (default), 3.6/4.8 MSPS
dual-interleaved fallbacks, and experimental 7.2 MSPS.

### Trial firmware build

```bat
build.cmd -Trial -BoardIp 192.168.1.61
flash.cmd -Trial -BoardIp 192.168.1.61
```

### Restore low-speed release firmware on trial board `.61`

```bat
flash.cmd -BoardIp 192.168.1.61
```

### Release configuration / MBED fallback

```bat
build.cmd -Config Release
flash.cmd -Config Release
flash.cmd -MbedOnly -Drive E:
```

## Run GUIs

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'

# Production dual-channel GUI
python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002
stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002

# HF single-channel GUI
python -m stm32spectrum.gui.spectrum_hf_app --board 192.168.1.61 --data-port 5002
stm32-spectrum hf --board 192.168.1.61 --data-port 5002

# Auto-load a saved project/config at startup (shortcut-friendly; use absolute paths)
python -m stm32spectrum.gui.spectrum_app --config "C:\Spectrum\site.spectrum-project.json"
stm32-spectrum spectrum --config "C:\Spectrum\site.spectrum-project.json"
python -m stm32spectrum.gui.spectrum_hf_app --config "C:\Spectrum\hf.spectrum-project.json"
stm32-spectrum hf --config "C:\Spectrum\hf.spectrum-project.json"
```

`--config PATH` (alias `--project PATH`) loads the saved project settings and
compensation; an explicit `--board` overrides the project board. Missing or
invalid config files show an error dialog and exit non-zero.

Shortcut targets can pass the same flag, for example:

```text
"C:\Tools\STM32-Spectrum\STM32-Spectrum.exe" --config "C:\Spectrum\site.spectrum-project.json"
"C:\Tools\STM32-Spectrum\STM32-Spectrum-HF.exe" --config "C:\Spectrum\hf.spectrum-project.json"
```

Packaged executables:

```text
STM32-Spectrum.exe
STM32-Spectrum-HF.exe
stm32-spectrum-cli.exe
```

## Tests and packaging

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q
python host\packaging\build.py
```

## CLI control examples

```powershell
stm32-spectrum info --board 192.168.1.60
stm32-spectrum status --board 192.168.1.60
stm32-spectrum config --board 192.168.1.60 --fft 2048 --window blackmanharris --avg 8 --fps 10
stm32-spectrum rate --board 192.168.1.60 --hz 1000000
stm32-spectrum sig --board 192.168.1.60 on
```

## Raw v7 bench tools

```powershell
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
```

`spectrum_check.py` needs PA4 wired to A0/A1, or `--no-setup` for an external
common tone.
