# Proposal

## Why

The inherited STM32-DAQ baseline samples 17 channels sequentially on ADC1 and
ADC3 at 10 kSPS (5 kHz Nyquist) with a software `SWSTART` trigger and about 2 us
of converter-to-converter skew. A spectrum analyzer needs two channels sampled
at the same instant at a much higher rate. The STM32F746 can run ADC1 and ADC2
in dual regular simultaneous mode with a hardware timer trigger and circular
DMA, so the next step is a bench-proven 100 kSPS/channel (50 kHz Nyquist) path
while keeping the inherited DAQ stream as the regression reference.

## What Changes

- Add a runtime-selectable **spectrum acquisition mode** alongside the
  inherited 17-channel DAQ mode. DAQ remains the boot default and still streams
  protocol v6 unchanged.
- Configure **ADC1 (master) + ADC2 (slave) dual regular simultaneous** capture
  on two shared analog header pins, `A0 = PA3 / IN3` (CH0) and
  `A1 = PC0 / IN10` (CH1), using the **TIM2 TRGO update** hardware trigger,
  circular DMA on the common 32-bit `ADC->CDR`, and **100 kSPS per channel**.
- Publish fixed **256-frame paired blocks** (CH0/CH1 unsigned 16-bit samples)
  through a bounded SPSC ring with drop-newest accounting and explicit fault
  reporting.
- Add `MODE [daq|spectrum]` to the UDP control plane and serial CLI; adapt
  `STATUS`, `HELLO`, `RATE` and streaming to the active mode.
- Add **protocol version 7** for spectrum mode: the 32-byte header with
  `channels=2`, `frames=256`, `payload_bytes=1024`, CRC-16 over 1024 bytes,
  interleaved little-endian `(CH0, CH1)` u16 pairs, 1056-byte datagram. v6 is
  unchanged; host parsers and tools accept v1-v7.
- Add a bench tool that captures a v7 stream and measures CH0/CH1 lag and
  signal quality with a common PA4 test tone; add host protocol/tool tests.
- Document the verified pin map, timer-trigger route, packet layout, mode
  switching and bench results; update the roadmap.

## Capabilities

### New Capabilities

- `spectrum-acquisition`: dual-channel simultaneous-sampling spectrum capture
  mode, its hardware trigger/DMA path, paired blocks, mode switching and bench
  verification.

### Modified Capabilities

- `daq-streaming`: control-plane `MODE` command, mode-dependent `RATE`,
  protocol v7 spectrum packets and `HELLO`/`STATUS` reporting, plus host/tool
  acceptance of v1-v7 while preserving legacy v6 behavior.

## Impact

- Firmware: new `App/Src/spectrum.c` and `App/Inc/spectrum.h`; mode
  orchestration and dispatch in `app.c`/`app.h`; callbacks and DAQ hardware
  snapshot/restore in `acq.c`; control/data packets in `net_udp.c`/`net_udp.h`;
  status/CLI in `ui.c`; clock-role guard in `clock_sync.c`.
- Host/tools: `host/stm32daq/protocol.py`, `client.py`, `interp.py`; new
  `tools/spectrum_check.py`; v7 support in `tools/udp_receiver.py`; tests and
  fixtures.
- Docs/OpenSpec: `docs/SPECTRUM_PLAN.md`, `docs/ROADMAP.md`,
  `docs/ADC_CONFIG.md`, `docs/UDP_PROTOCOL.md`, `docs/PINOUT.md`, README/AGENTS
  notes and this change's specs/design/tasks.
- Hardware: no new components for M2; PA4 must be jumpered to A0 (PA3) and A1
  (PC0) for the common-tone simultaneous-sampling proof.
