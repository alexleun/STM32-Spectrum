# Design

## Context

- M4 NUCLEO-F746ZG inputs: CH0=PA3/A0, CH1=PC0/A1, ADC1+ADC2 simultaneous,
  12-bit, 0–3.3 V unipolar; 15-cycle sampling ≤500 kSPS, 3-cycle at 1 MSPS.
- Existing on-chip PA4 DAC (1 Hz–31.25 kHz) is a convenient low-distortion
  common-tone source for loopback checks; an external generator is needed for
  higher frequencies and noise/THD measurements.
- No analog hardware changes are needed for firmware to capture data; the
  prototype is tested through the existing v7 raw/v8 spectrum streams.

## Per-channel topology

```
connector -> range/coupling jumper -> series R + clamp -> buffer -> 4th-order LPF -> series R -> PA3/PC0
                   ^ bias 1.65 V (buffered divider)                         ^ test points
```

1. **Input connector / test points:** pin header or BNC adapter with adjacent
   ground; test points at input, bias, filter output and ADC pin. Keep input
   and output leads short and away from digital lines.
2. **Range/coupling network:**
   - DC coupling: direct path (or 10:1 divider selected by jumper).
   - AC coupling: series film/C0G capacitor (starting value 1 µF, 16 V) into
     the bias network; high-pass corner with 100 kΩ bias ≈ 1.6 Hz.
   - Attenuated range: approximately 10:1 divider (starting values 90.9 kΩ
     series / 10 kΩ shunt, 1% resistors) before the buffer, giving an input
     impedance near 100 kΩ and ±15 V capability.
3. **Bias:** 10 kΩ/10 kΩ divider from clean 3.3 V with 10 µF + 100 nF bypass,
   optionally buffered by a spare op-amp section to provide a low-impedance
   1.65 V reference to both channels. Use the same bias node for CH0/CH1 for
     tracking.
4. **Protection:** 220 Ω series resistor followed by a dual Schottky clamp
   (e.g. BAT54S) to 3.3 V/GND, placed before the op-amp input; verify clamp
   current at the maximum specified input.
5. **Buffer:** one section of a rail-to-rail, low-noise op-amp with ≥20 MHz
   gain-bandwidth and sufficient slew rate for 500 kHz; starting choice
   OPA2365/OPA4365 (50 MHz, 3.3 V) or an equivalent RRIO part. Non-inverting
   gain 1 keeps ±1.5 V signals inside 0–3.3 V around 1.65 V.
6. **Anti-alias filter:** 4th-order Butterworth low-pass, -3 dB at ~400 kHz,
   implemented as two Sallen-Key or MFB stages using C0G capacitors and 1%
   resistors; use a filter-design calculator and verify actual response on the
   breadboard (parasitics shift cutoff). Target ≥20 dB at 1 MHz.
7. **ADC drive:** 33–100 Ω series resistor from filter output to PA3/PC0;
   keep the filter/op-amp output close to the NUCLEO pins. Verify settling at
   1 MSPS with 3-cycle sampling using a 31.25 kHz and higher-frequency tone.
8. **Power/decoupling:** supply from NUCLEO 3.3 V (check current budget); one
   100 nF ceramic per op-amp supply pin plus 10 µF bulk at the board entry;
   single-point analog/digital ground return near the NUCLEO GND pin.

## Starter BOM (prototype)

| Item | Qty | Starting value / part |
|---|---:|---|
| RRIO low-noise op-amp (dual/quad) | 2–4 | OPA2365/OPA4365 or equivalent ≥20 MHz, 3.3 V |
| Film/C0G coupling capacitors | 2/ch | 1 µF, 16 V (AC coupling) |
| Bias divider resistors | 2 + bypass | 10 kΩ 1%, 10 µF + 100 nF |
| Bias resistors per channel | 2/ch | 100 kΩ 1% |
| Attenuator resistors | 2/ch | 90.9 kΩ / 10 kΩ 1% |
| Protection series R + dual Schottky | 2/ch | 220 Ω + BAT54S |
| Filter R/C | 4/ch | 1% resistors + C0G capacitors per ~400 kHz 4th-order design |
| ADC series resistors | 2/ch | 33–100 Ω |
| Decoupling | several | 100 nF ceramic + 10 µF bulk |
| Connectors/jumpers/test points | — | pin headers/BNC adapters, 0.1" jumpers |

## Breadboard build and measurement plan

- Build two identical channels; keep symmetry (same layout, component values,
  lead lengths). Prefer perfboard/short wiring for the characterization run
  after verifying the breadboard topology.
- Bring-up sequence: check 3.3 V and 1.65 V bias without ADC connection; check
  quiescent current and op-amp warm-up; short inputs and verify DC output near
  1.65 V; then connect to PA3/PC0 and run raw/spectrum captures.
- Measurements (document in `docs/AFE_M5.md`):
  - DC: output bias, gain/offset error, input impedance, max input before
    clipping and clamp behavior in direct/attenuated ranges.
  - Spectral: 4096-point Hann FFT at 100 kSPS and 1 MSPS with shorted input
    (noise floor), swept tones 10 Hz–500 kHz (response/flatness), 1 kHz/10 kHz/
    31.25 kHz (THD/SFDR/ENOB), CH0/CH1 crosstalk with one input driven and the
    other terminated, and an above-Nyquist tone for alias rejection.
  - Calibration: fit tone amplitude vs reported dBFS at 100 kSPS and 1 MSPS;
    record gain/offset correction and verify ±1 dB end-to-end.
- Compare against the bare NUCLEO baseline to quantify improvement; record
  any firmware/host scaling note if a calibration factor is needed.

## Risks / Trade-offs

- Breadboard parasitics (lead inductance/capacitance, ground bounce) can hurt
  flatness and distortion; perfboard with short leads and solid ground is the
  reference build.
- A 4th-order ~400 kHz filter limits signals close to 500 kHz Nyquist; the
  prototype prioritizes alias rejection below 1 MSPS. Document passband/stopband
  and consider switchable filters only if low-rate wideband use is required.
- Op-amp output swing near rails and clamp leakage may limit input range;
  verify with actual rail-to-rail parts.
- 3.3 V rail current is shared with the NUCLEO; check total consumption before
  powering both channels.
- No firmware protocol change is required for M5; only small documentation or
  calibration constants may follow.
