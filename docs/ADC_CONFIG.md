# ADC configuration and acquisition path

## Pin mapping (spectrum inputs)

| Function | Pin | ADC channel | Notes |
|---|---|---|---|
| CH0 | PA3 (A0) | ADC1_IN3 + ADC2_IN3 | ADC1 master |
| CH1 | PC0 (A1) | ADC1_IN10 + ADC2_IN10 | ADC2 slave |
| Test tone | PA4 | DAC1_OUT1 | TIM6 + DMA1 Stream 5, off by default |

Both A0/PA3 and A1/PC0 reach ADC1 and ADC2. Other shared header pins:
A2/PC3 (IN13), A6/PA5 (IN5), A7/PA6 (IN6), A8/PB1 (IN9), A9/PC2 (IN12).
Avoid PA7 (`RMII_CRS_DV`).

## Clock tree (216 MHz)

`Core/Src/main.c` `SystemClock_Config()` is configured for 216 MHz:
HSE 8 MHz bypass, PLL M=4, N=216, P/2, Q=9 (USB 48 MHz), voltage scale 1,
overdrive enabled, FLASH_LATENCY_7, `SCB_EnableICache()`.

| Clock | Frequency | Notes |
|---|---:|---|
| SYSCLK / HCLK | 216 MHz | AHB /1 |
| APB1 / TIM2 clock | 54 MHz / 108 MHz | APB1 /4; timer x2 = 108 MHz |
| APB2 / PCLK2 | 108 MHz | APB2 /2 |
| ADC clock | 27 MHz | PCLK2 / 4 (≤ 36 MHz limit) |

`DAQBoard.ioc` RCC is synced to this 216 MHz clock tree via CubeMX
(`APB1 /4`, `APB2 /2`, ADC prescaler `PCLK2/4`, PLL M4/N216/P2/Q9); CubeMX
auto-generates voltage scale 1, over-drive enable and `FLASH_LATENCY_7` for
216 MHz. `Core/Src/main.c` is now CubeMX-generated with `SCB_EnableICache()`
preserved in `USER CODE BEGIN Init`. `spectrum.c` still owns the runtime
dual-channel ADC/DMA/TIM2 register setup.

## Spectrum acquisition configuration

| Item | Value |
|---|---|
| Mode | ADC1 master + ADC2 slave, `ADC_DUALMODE_REGSIMULT`, `ADC_DMAACCESSMODE_2` (32-bit `ADC->CDR`) |
| Resolution / alignment | 12-bit, right-aligned |
| Scan / continuous | 1 rank each, scan disabled, single conversion |
| Sample time | 15 cycles for 100/200/500 kSPS; 3 cycles for 1 MSPS |
| ADC1 trigger | `ADC_EXTERNALTRIGCONV_T2_TRGO`, rising edge |
| ADC2 trigger | software-start setting required for slave, enabled before master DMA start |
| TIM2 | prescaler 0, ARR = `108 MHz / rate - 1`, `TIM_TRGO_UPDATE`, **no update interrupt** |
| DMA | DMA2 Stream 0 / Channel 0, circular, word peripheral + word memory, 2 × 256 words |
| Block | 256 frames interleaved `(CH0, CH1)` u16 = 1024 B |
| Ring | 64-block drop-newest SPSC ring (~16 ms margin at 1 MSPS) |
| Raw transfer | protocol v7 (boot default), 1056 B UDP datagram, 256-frame paired blocks |
| Spectrum transfer | protocol v9 (`FORMAT SPECTRUM`), chunked frames ≤1200 B, 16 B spectrum header + planar CH0/CH1 magnitudes + planar CH1-CH0 phase (v8 magnitude-only accepted by host) |
| On-board analyzer | 1024/2048/4096-point real FFT (default 4096 Hann), DC removal, exponential average 1-64 (default 4), target 1-50 fps (default 15), `(dBFS+120)*256` encoding |
| CRC | CRC-16/CCITT-FALSE, table copied to RAM at `Net_Init` |

### Sample-rate presets

| Rate | Sample cycles | Conversion | Trigger period | Margin |
|---:|---:|---:|---:|---:|
| 100 kSPS | 15 | 27 / 27 MHz = 1.0 µs | 10 µs | large |
| 200 kSPS | 15 | 1.0 µs | 5 µs | 4 µs |
| 500 kSPS | 15 | 1.0 µs | 2 µs | 1 µs |
| 1 MSPS | 3 | 15 / 27 MHz = 0.556 µs | 1 µs | 0.444 µs |

`RATE` is refused while streaming. Changing among 100/200/500 kSPS updates TIM2
ARR and resets the counter; switching to/from 1 MSPS stops/restarts acquisition
to change the ADC sample-time register. The 3-cycle 1 MSPS mode needs a
low-impedance source (PA4 jumper works on the bench).

### Measured results (final firmware, NUCLEO-F746ZG)

- 100 kSPS, 31.25 kHz PA4 tone: 391.3 pps, 100.17 kSPS/ch, 0 invalid, 0 drops, skew 0.0000 µs
- 200 kSPS, 31.25 kHz PA4 tone: 781.7 pps, 200.12 kSPS/ch, 0 invalid, 0 drops, skew 0.0000 µs
- 500 kSPS, 31.25 kHz PA4 tone (2 s): 1954.0 pps, 500.23 kSPS/ch, 0 invalid, 0 drops, skew +0.0001 µs
- 1 MSPS, 31.25 kHz PA4 tone (3 s): 3907.1 pps, 1000.22 kSPS/ch, 0 invalid, 0 drops, skew +0.0000 µs
- Ring overflow (`debug stall 1000`): `acq_drop=360`, acquisition continued
- Fault (`debug fault`): `FAULT: TEST fault`, publishing stopped

### On-board FFT measurements (M4/M4.1, firmware 1.2.0/1.3.0)

- Incremental analyzer service keeps each `App_Loop` slice bounded; 0 board
  drops at 1 MSPS with 4096-point FFT.
- 100 kSPS, 4096 Hann avg 1, 5 kHz PA4 amp 1800: peak bin 205 / 4999.66 Hz,
  −1.07 dBFS (expected −1.12), CH0=CH1.
- 100 kSPS, 4096 Hann avg 1, 31.25 kHz: 31250.00 Hz, −1.14 dBFS.
- 1 MSPS, 4096 Hann avg 1, 31.25 kHz: 31250.00 Hz, −1.13 dBFS, 0 drops.
- 1 MSPS, 1024 flat-top avg 4: 31250.00 Hz, −1.13 dBFS, 0 drops.
- 100 kSPS, 4096 Blackman-Harris avg 8: 31250.00 Hz, −1.17 dBFS, 0 drops.
- Measured update rate: 12.11 fps (100 kSPS/4096), 14.31 fps (1 MSPS/4096),
  12.23 fps (100 kSPS/2048).
- Protocol v9 phase (firmware 1.3.0): common PA4 31.25 kHz tone gives CH1-CH0
  phase 0.0° at 100 kSPS and 1 MSPS, 2049 phase bins, 0 drops/invalid/lost;
  build RAM 234,336 B (71.51%), FLASH 80,656 B (7.69%).

### ADC physical-limit trial (trial-only build, 2026-12-23)

A separate `-Trial` build (`SPECTRUM_TRIAL_LIMITS=1`, board `192.168.1.61`,
COM7) adds extended rates, the 144 MHz SYSCLK / 36 MHz ADC clock profile,
10/8-bit resolution, single-channel dual/triple interleaved and 3-channel
triple simultaneous modes, plus trial-only `ADCMODE`/`CLOCK`/`RES` commands
and telemetry. Production defaults are unchanged.

Measured summary (details in
[docs/adc_limit_trial/RESULTS.md](adc_limit_trial/RESULTS.md)):

- 12-bit 36 MHz ADC clock = 2.4 MSPS/ADC; raw v7 saturates at ~4–5 kpps
  (~1.0 MSPS/ch clean); on-board FFT/decimation is the usable high-rate path.
- Single-channel interleaved + FFT 1024: 3.6 MSPS dual (27 MHz) and 5.4 MSPS
  triple (27 MHz) run at ~15 fps with negligible drops; 4.8 MSPS dual (36 MHz)
  and 2.4 MSPS dual (36 MHz) are near-clean with loop drain 64; 7.2 MSPS
  (36 MHz, 144 MHz CPU) drops due to CPU/loop, not ADC.
- `RATE 2700000` rejected at 12-bit; 10-bit accepts actual 2.6667 MSPS.
- Triple regular simultaneous works as `channels=3 frames=168` (1008 B) at low
  rate; high-rate raw exceeds loop/LAN budget. Signal-based ordering/spur/ENOB
  and optional 54 MHz ADC overclock remain pending.

### HF single-channel firmware variant (`build.cmd -Hf`)

`SPECTRUM_HF_SINGLE` (also enabling trial mode support) boots directly into
single-channel ADC1+ADC2+ADC3 triple-interleaved acquisition at 5.4 MSPS
(27 MHz ADC clock, 2.7 MHz Nyquist), on-board spectrum v9 with FFT 1024,
Hann/avg 4/fps 15, while keeping the production dual-channel `STM32_Spectrum`
defaults unchanged. `dual_interl` 3.6/4.8 MSPS and experimental `triple_interl`
7.2 MSPS (36 MHz ADC clock / 144 MHz SYSCLK) profiles remain selectable through
the HF GUI/CLI commands; the HF GUI is launched with `stm32-spectrum hf` or
`STM32-Spectrum-HF.exe`. The HF GUI displays CH0 only (no CH1/phase/diff/ratio),
formats frequency readouts automatically in Hz/kHz/MHz, supports marker row
selection and individual deletion, and provides a `CH0 live` toggle to hide the
live trace while viewing Max/Min/Average traces.

## PA4 test signal generator

| Item | Value |
|---|---|
| Pin | PA4 (DAC1_OUT1, buffer enabled) |
| Trigger | TIM6 TRGO, DMA1 Stream 5 circular table |
| Waveforms | sine, triangle, ramp, square, saw, dc |
| Frequency | 1.000 Hz - 31250.000 Hz (≥32 points/period at 1 MSPS DAC update) |
| Default | sine 1 kHz, amp 1241, offset 2048, output off |
| Skew preset | `debug sig on`: 122.07 Hz triangle, 1 count/µs rising slope |

`SIG` commands are available on UDP 5000 and the serial console; `SIG OFF`
drives PA4 to 0 V. The output buffer clips near the rails (about 61-4043 counts).
Above ~31.25 kHz use the external desk generator for bench tests.
