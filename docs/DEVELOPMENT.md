# Development workflow

## Build / flash / observe

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Port COM6 -Seconds 10
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
# spectrum GUI needs host[gui]; offscreen smoke on Windows:
$env:PYTHONPATH = Join-Path $PWD 'host'
$env:QT_QPA_PLATFORM = 'offscreen'
python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002 --smoke 5
```

The raw tools auto-switch a board left in `FORMAT SPECTRUM` back to `FORMAT
RAW`; `spectrum_check.py` requires PA4 wired to A0/A1.

Serial/UDP analyzer commands are also available: `format [raw|spectrum]`,
`fft [1024|2048|4096]`, `window [hann|blackmanharris|flattop]`, `avg [1-64]`
and `fps [1-50]` (refused while streaming).

The firmware target is `build/Debug/STM32_Spectrum.elf` (also `.bin`, `.hex`).
Default board IP is `192.168.1.60`; CMake caches `DAQ_BOARD_IP`, so pass
`-BoardIp` when changing it.

## Test hooks (serial console and/or UDP)

| Hook | Effect |
|---|---|
| `debug fault` | inject acquisition fault (reset to recover) |
| `debug stall <ms>` | stop draining spectrum blocks; ring drops when full |
| `debug txskip <ms>` | simulate UDP TX backpressure; increments skip |
| `debug linkdown` / `linkup` | simulate link down/up for START refusal |
| `debug sig on` / `off` | PA4 122.07 Hz triangle skew preset (1 count/µs) |
| `sig ...` | configure PA4 generator (sine/triangle/ramp/square/saw/dc, 1 Hz-31.25 kHz) |

USART3 RX uses single-byte interrupts with blocking echo; scripted serial
writes must be paced (~8 ms/char) or characters/echo can drop. UDP streaming is
unaffected.

## Host tests

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q
```

Host setup and CLI/GUI usage:

```powershell
python -m pip install -e "host[gui,test]"
stm32-spectrum info --board 192.168.1.60
stm32-spectrum config --fft 2048 --window blackmanharris --avg 8 --fps 10
stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002
```

The host tree is spectrum-only: protocol v7/v8/v9, spectrum client/reassembly,
peak/THD math, trace/marker math, PySide6 spectrum GUI, spectrum CLI, PID lock
and packaging.

## OpenSpec

```powershell
cmd /c "openspec validate --specs --strict"
cmd /c "openspec list"
```
