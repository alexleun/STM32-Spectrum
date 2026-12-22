# Design

## Context

See `proposal.md`. The firmware previously kept CubeMX-generated DAQ setup plus
a runtime-switchable spectrum path and snapshot/restore code. With M2 proven,
only the spectrum acquisition path is needed; CubeMX generated clock/pin/LwIP/
DAC/TIM6 code remains infrastructure and `App/Src/spectrum.c` owns the runtime
ADC1+ADC2/common CCR/DMA2 Stream 0/TIM2 configuration.

## Decisions

- Spectrum is the only acquisition path and starts at boot from `App_Init()`.
  Delete `acq`, `acq_ring`, `clock_sync`, `dio` modules; move HAL ADC DMA
  callbacks into `spectrum.c`; drop `MODE`, `SYNC`, `DIO` control commands and
  DAQ-only CLI/status branches.
- Simplify `net_udp` to v7 only (HELLO identity `stm32-spectrum`, fixed
  `ch=2/frames=256/rate=100000/dio=0`, STATUS without mode/clock fields).
- Keep `sig_gen` and PA4 test tone; keep CoAP-free raw LwIP control/data code.
- Keep host framework/tests; remove only host `MODE` helper and inherited
  experimental examples/DAQ tools/docs. Defaults remain board `192.168.1.60`.
- Rename firmware target to `STM32_Spectrum`; update build/flash/debug/package
  scripts. Keep `DAQBoard.ioc` generated infrastructure unchanged so CubeMX
  regeneration remains possible; document that spectrum runtime config owns
  dual-mode registers until the `.ioc` is migrated.

## Risks / Trade-offs

- Removing `MODE DAQ` removes the old 17-channel regression tool from the
  board; baseline remains accessible in git history/backup.
- CubeMX `.ioc` still describes inherited ADC/GPIO/clock settings; don't
  regenerate blindly without re-verifying `spectrum.c` runtime setup.
- Host GUI still contains inherited DAQ views (DIO/trigger) as scaffolding;
  they are not part of the current spectrum protocol and will be replaced in
  M4.
