# Design

## Context

See `proposal.md` (Why). The inherited DAQ path is CubeMX-owned: ADC1 scans 8
ranks and ADC3 scans 9 ranks, TIM2 update interrupt runs at 10 kHz and writes
`SWSTART` to both, DMA2 Stream 0/1 are circular half-word streams, callbacks
merge into 17-channel `AcqBlock`s and `net_udp.c` emits protocol v6 (1472 B).
`DAQBoard.ioc` also owns the PA3/PC0 analog pin setup, TIM2, DMA2, DAC/TIM6
and the LwIP glue. The new spectrum path must coexist with that baseline at
runtime without changing its default boot behavior or packet format.

## Goals / Non-Goals

**Goals:**

- Dual-channel simultaneous sampling on ADC1+ADC2 regular simultaneous, 12-bit,
  100 kSPS per channel, with TIM2 TRGO hardware trigger and circular DMA.
- Fixed paired blocks and a bounded SPSC ring with explicit drop/fault
  accounting, plus a runtime mode switch back to the untouched DAQ baseline.
- Protocol v7 for spectrum packets, mode-aware control/discovery/status, and a
  bench tool that proves common-tone simultaneous capture and zero sample lag.
- Verify the ADC2 clock pin mapping and TIM2 TRGO route on the actual board.

**Non-Goals:**

- Higher spectrum rate presets (200/500 kSPS, 1 MSPS) and sample-time tuning;
  M2 fixes the spectrum rate at 100 kSPS.
- Shared-clock master/slave operation in spectrum mode, external trigger,
  DIO sampling in v7, host FFT/spectrum GUI, `.daq` spectrum logging, and analog
  front-end hardware.
- Changing the inherited DAQ v6 wire format, shared-clock behavior or host GUI.

## Decisions

### Pin pair: A0 = PA3 (IN3) and A1 = PC0 (IN10)

CubeMX MCU database confirms PA3, PC0 and PC3 carry ADC1/ADC2/ADC3 channels
(`ADCx_IN3`, `IN10`, `IN13`); PA5/PA6/PB1 carry ADC1/ADC2 `IN5/IN6/IN9`. A0 and
A1 are adjacent on the Arduino analog header, are already configured as analog
inputs by `MX_GPIO_Init()`, and have no RMII conflict. Choosing `CH0 = PA3
(IN3)`, `CH1 = PC0 (IN10)` leaves the other shared pins available for M3
reassignment. Both pins reach ADC1 and ADC2, so ADC1 samples IN3 while ADC2
samples IN10 in dual regular simultaneous mode.

### Dual regular simultaneous mode via runtime reconfiguration

`DAQBoard.ioc` stays the source of truth for the DAQ baseline; modifying it to
dual mode would replace the generated 8-rank/9-rank baseline init. Instead
`App/Src/spectrum.c` configures the spectrum path at mode-switch time:

- Enable ADC2 clock (`__HAL_RCC_ADC2_CLK_ENABLE()`), keep the ADC common
  prescaler at PCLK2/2 (36 MHz), and set `ADC->CCR` to
  `ADC_DUALMODE_REGSIMULT`, `ADC_DMAACCESSMODE_2` (32-bit `ADC->CDR` DMA) with
  a 5-cycle sampling-phase delay.
- ADC1 handle: 1 rank, IN3, 15-cycle sample time, 12-bit right-aligned,
  single conversion (scan disabled), `DMAContinuousRequests=ENABLE`,
  external trigger `ADC_EXTERNALTRIGCONV_T2_TRGO` rising edge.
- ADC2 handle: 1 rank, IN10, 15-cycle sample time, 12-bit right-aligned,
  single conversion, `DMAContinuousRequests=DISABLE`, trigger software start
  (required for the slave in multimode). ADC2 is enabled by `HAL_ADC_Start()`
  before the master starts (`HAL_ADCEx_MultiModeStart_DMA()`); in multimode
  HAL does not issue a slave `SWSTART`, so both converters wait on the master's
  TIM2 trigger.
- DMA2 Stream 0 / Channel 0 is reconfigured circular, peripheral and memory
  word-aligned, peripheral `ADC->CDR`, into a 512-word double-half buffer
  (`2 x 256` 32-bit CDR words). Each word holds ADC1 in bits 15:0 and ADC2 in
  bits 31:16, which on little-endian memory is the interleaved `(CH0, CH1)`
  u16 frame order.
- TIM2 is stopped and its update interrupt disabled; prescaler 0, ARR = 719
  (72 MHz / 100 kHz), `TIM_TRGO_UPDATE` master output, started with
  `HAL_TIM_Base_Start()` only. No TIM2 ISR runs at 100 kHz.

At 36 MHz ADC clock, 15+12 = 27 cycles = 0.75 us per conversion versus the
10 us trigger period, leaving ample margin. `Spec_ValidateClock()` rejects a
TIM2 clock/ARR or ADC clock mismatch before starting, analogous to `Acq`.

### Snapshot/restore of the DAQ hardware for mode switching

On first switch to spectrum, `Acq_Stop()` stops TIM2/ADC DMA. Before spectrum
reconfigures ADC1, it snapshots the CubeMX-generated DAQ configuration:
ADC1 config registers (`CR1`, `CR2`, `SMPR1/2`, `HTR/LTR`, `SQR1/2/3`,
`JOFR1-4`, `JSQR`), common `ADC->CCR`, `hadc1.Init`, and `hdma_adc1.Init`
(plus DMA handle link). `Acq_Stop()` also leaves ADC3 configured but stopped.
On `MODE DAQ`: spectrum stops TIM2, aborts dual DMA, disables ADC1/ADC2 and
clears multimode; then the saved ADC1/CCR/DMA registers and `hadc1.Init` are
restored, `hadc1.State=READY`, TIM2 ARR is restored from the active DAQ rate
via `Acq_SetRate()`, and `Acq_Start()` restarts ADC1/ADC3 DMA + TIM2 update
interrupt. This preserves CubeMX channel order and sampling times without
duplicating the 17-channel table in application code. Mode switches are refused
while streaming so the host never sees a mid-stream format change.

### 100 kSPS spectrum block, ring and DMA accounting

`SpecBlock` holds `uint16_t samples[2 * 256]` (1024 B) plus sequence,
`timestamp_ms`, `sync_tick` and a small flag/state. The DMA buffer is two
halves of 256 words. The single DMA stream's half/full callbacks push the
completed half directly into a 32-block drop-newest SPSC ring (32.8 KiB RAM,
82 ms margin at 390.6 blocks/s). The callback only copies/publishes and updates
counters; `sync_tick` is a monotonic frame counter advanced by 256 per
published block (last frame index). `Spec_PopBlock()` copies out the oldest
block. Full ring increments `dropped`; HAL error callbacks increment
`dma_errors`; fault state stops publishing and is reported by `STATUS`/serial.

### Protocol v7 and mode-aware control plane

Spectrum packets reuse the 32-byte v5/v6 header: `version=7`, `header_len=32`,
streaming/tick flags and role, `sequence`, `timestamp_ms`,
`sample_rate_hz=100000`, `channels=2`, `frames=256`, `payload_bytes=1024`,
CRC-16/CCITT-FALSE over the 1024-byte payload, `sync_tick` = last frame index.
Payload is frame-major interleaved `(CH0, CH1)` u16, no DIO trailer; datagram
is 1056 B. The CRC uses the existing table-driven routine. `NET_PROTOCOL_VERSION`
stays 6 for DAQ; a separate spectrum constant is 7.

Control/CLI changes:

- `MODE` reports `OK MODE daq|spectrum`; `MODE DAQ`/`MODE SPECTRUM` switches
  when not streaming and (for spectrum) role is standalone. Refusals:
  `ERR MODE BUSY`, `ERR MODE (standalone only)`, `ERR MODE (daq|spectrum)`.
- `RATE` delegates to `App_SetRate()`: DAQ accepts 10000/5000/2000/1000;
  spectrum accepts 100000 only. Refused while streaming like before.
- `HELLO` selects the active mode's identity: DAQ keeps the existing line
  (`proto=6 ch=17 frames=40 rate=... dio=16`); spectrum returns
  `proto=7 ch=2 frames=256 rate=100000 dio=0 mode=spectrum` and two
  `CH 0 CH0 V 811`, `CH 1 CH1 V 811` descriptors.
- `STATUS` keeps all existing fields, adds `mode=...`, and reports the active
  channel count/rate/fault. Spectrum mode also exposes `acq_drop`/`acq_err`.
- `App_Loop()` drains the active mode's ring up to 4 blocks per pass and calls
  `Net_SendBlock()` (v6) or `Net_SendSpectrumBlock()` (v7). `debug fault`/
  `debug stall`/`debug txskip` route to the active mode.
- Spectrum requires standalone clock role; `SYNC ROLE`, `SYNC ARM` and
  `SYNC RATE` are refused in spectrum mode in M2.

### Host/tools and bench verification

- `host/stm32daq/protocol.py`: keep `PROTOCOL_VERSION=6` as DAQ default; accept
  versions 1-7; v7 payload validation `frames*channels*2` with no trailer;
  add `LAYOUTS[7]=("CH0","CH1")`; `build_packet(version=7)` omits DIO and
  rejects `dio=`; update `client.py`/`interp.py` so DIO only exists for v6.
- `tools/spectrum_check.py`: query HELLO, require spectrum proto 7, START a
  capture, validate header/CRC/length/sequence, report packet/frame/per-channel
  rates, per-channel statistics, and estimate CH0/CH1 lag by fractional
  cross-correlation (with a synthetic-tone unit test). `tools/udp_receiver.py`
  and `adc_check.py`/`adc_skew.py` accept v7 layouts and omit v6-only trailer
  and VREF handling when absent.
- Fixture `host/tests/fixtures/v7_packet_1056.bin` + protocol/tool tests.

### Verification strategy

1. Host tests before/after host changes (`python -m pytest host\tests`), plus
   new v7 fixture/round-trip/trailer-rejection and spectrum tool lag tests.
2. Build/flash firmware; boot default still shows DAQ v6 10 kSPS and 60 s
   capture has 0 invalid/0 drops.
3. `MODE SPECTRUM`; verify `HELLO` proto 7, `STATUS` mode=spectrum, serial
   rate ~100 kSPS, capture 1056 B v7 packets ~390.6 pps, 0 invalid, 0 drops;
   verify TIM2 TRGO cadence by measured rate and no TIM2 ISR overhead.
4. Wire PA4 (DAC common tone; e.g. 1 kHz sine) to A0 and A1; run
   `tools/spectrum_check.py` for 10 s, check CH0/CH1 amplitude correlation and
   lag near 0 us (simultaneous), then `MODE DAQ` and confirm v6 backup path.
5. Archive with synced specs after bench evidence.

## Risks / Trade-offs

- **TRGO route was previously found not to trigger in the inherited project.**
  The prior failure likely had `TIM_TRGO_RESET`/unverified trigger config. We
  explicitly set `TIM_TRGO_UPDATE`, ADC1 `T2_TRGO` rising, and verify cadence
  on hardware; if it still fails, fallback options are another timer TRGO
  (TIM1/TIM8) or a minimal compare event, but no software SWSTART ISR in the
  spectrum path without re-evaluation.
- **Runtime reconfiguration can diverge from CubeMX.** The snapshot/restore
  approach preserves the exact generated DAQ config; validate `MODE DAQ`
  after spectrum with 60 s v6 capture and verify `Acq_ValidateClock`/`HELLO`.
- **ADC2 slave start/synchronization edge cases.** Follow the ST F7 dual-mode
  example (slave software trigger, slave DMA disabled, ADC2 enabled before
  master multimode DMA start); verify CDR word low/high halves map to CH0/CH1
  and that both converters advance on the same trigger by common-tone test.
- **DMA callback load and ring memory.** 1024 B copy every 2.56 ms is small,
  but check RAM map (32 blocks ~33 KiB) and 60 s zero-drop soak; reduce ring
  depth if needed while preserving >40 ms margin.
- **Common-tone bench requires jumper wires** PA4→A0 and PA4→A1. If not
  present, hardware verification is limited to rate/format checks until wired;
  the script and docs specify the exact wiring.
- **Host compatibility:** v7 is a new version; keep v1-v6 paths untouched and
  default `protocol.PROTOCOL_VERSION=6` so existing tests/simulator stay stable.

## Open Questions

None blocking M2. Higher-rate presets, external/shared clock in spectrum mode
and the host spectrum UI remain for subsequent changes.
