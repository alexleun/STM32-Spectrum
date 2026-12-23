# M5 analog front end (AFE) — requirements, breadboard prototype and test plan

Status: **suspended (2026-12-23) — planned / prototype not yet built**. This
document is the design and bench plan for the M5 dual-channel analog front end
between external signals and the NUCLEO-F746ZG ADC inputs (CH0=PA3/A0,
CH1=PC0/A1). The M4 firmware, protocol and GUI are used unchanged for bring-up
and characterization. Work is suspended while the ADC physical-limit trial
([docs/adc_limit_trial/README.md](adc_limit_trial/README.md)) runs.

## 1. Scope and acceptance targets

The bare NUCLEO inputs are unbuffered, unipolar 0–3.3 V, unprotected and have no
anti-alias filter. The M5 prototype adds two identical conditioned channels.

| Item | Target |
|---|---|
| Channels | 2 matched channels (CH0, CH1), single-ended, common ground |
| Coupling | AC (default for signals) or DC via jumper; mid-rail bias ≈1.65 V in AC mode |
| Direct range | 1x, ±1.5 V around bias (3 Vpp), input impedance ≥100 kΩ |
| Attenuated range | ≥10:1 divider, accepts at least ±15 V at connector |
| Protection | Series R + rail clamps; ±15 V at connector causes no damage/latch-up |
| Buffer | Rail-to-rail low-noise op-amp, ≥20 MHz GBW, non-inverting gain 1 |
| Anti-alias filter | 4th-order low-pass, -3 dB cutoff 350–450 kHz, ≥20 dB at 1 MHz |
| Passband flatness | 10 Hz–100 kHz within ±0.5 dB |
| Channel match | Gain within ±0.5 dB, phase within 2° over 1 kHz–100 kHz |
| ADC drive | Series isolation resistor; settles with 15-cycle (≤500 kSPS) and 3-cycle (1 MSPS) sampling |
| Power | NUCLEO 3.3 V; per-IC 100 nF decoupling + bulk |
| Calibration | Documented gain/offset; calibrated tone amplitude within ±1 dB |

The prototype prioritizes 1 MSPS alias rejection and low distortion; a fixed
~400 kHz filter is assumed (switchable filters are out of scope for the first
prototype).

## 2. Per-channel topology

```text
connector -> range/coupling network -> protection -> buffer -> 4th-order LPF -> series R -> PA3/PC0
                     ^ 1.65 V bias (buffered divider)              test points
```

1. **Connector and test points:** pin header/BNC adapter with adjacent ground;
   test points for input, bias, filter output and ADC pin. Keep leads short and
   away from digital/RMII lines.
2. **Range/coupling network:**
   - DC coupling: direct path through the protection network (or selected
     attenuator).
   - AC coupling: series film/C0G capacitor (starting value 1 µF, 16 V) into a
     100 kΩ bias resistor; high-pass corner ≈1.6 Hz.
   - Attenuated range: ~10:1 divider before the buffer; starting values
     90.9 kΩ series / 10 kΩ shunt, 1% resistors (input impedance ≈100 kΩ).
3. **Bias:** 10 kΩ/10 kΩ divider from clean 3.3 V with 10 µF + 100 nF bypass
   and optional op-amp buffer, shared by both channels for tracking. Check that
   the op-amp common-mode range covers 0.15–3.15 V.
4. **Protection:** 220 Ω series resistor + dual Schottky clamp (e.g. BAT54S)
   to 3.3 V/GND before the buffer input. Verify clamp current at maximum input.
5. **Buffer:** one section of an RRIO low-noise op-amp with ≥20 MHz GBW and
   adequate slew rate for 500 kHz (starting choice OPA2365/OPA4365, 50 MHz,
   3.3 V, or equivalent), non-inverting gain 1.
6. **Anti-alias filter:** 4th-order Butterworth low-pass, -3 dB at ≈400 kHz,
   implemented as two Sallen-Key or MFB stages with 1% resistors and C0G
   capacitors. Use a filter calculator for initial values, then verify on the
   built prototype (breadboard capacitance shifts cutoff).
7. **ADC drive:** 33–100 Ω series resistor from filter output to PA3/PC0; keep
   output close to the NUCLEO header. Verify 1 MSPS settling with a tone.
8. **Power/decoupling:** NUCLEO 3.3 V rail; one 100 nF ceramic at each op-amp
   supply pin plus 10 µF bulk at board entry; single-point analog ground return
   near the NUCLEO GND pin. Measure total supply current before connecting both
   channels.

## 3. Starter BOM (prototype)

| Item | Qty | Starting value / part |
|---|---:|---|
| RRIO low-noise op-amp (dual/quad) | 2–4 | OPA2365 / OPA4365 or equivalent ≥20 MHz, 3.3 V |
| AC coupling capacitors | 2/ch | 1 µF, 16 V film/C0G |
| Bias divider + bypass | 1 set | 10 kΩ 1%, 10 µF + 100 nF |
| AC bias resistors | 2/ch | 100 kΩ 1% |
| Attenuator resistors | 2/ch | 90.9 kΩ / 10 kΩ 1% |
| Protection R + dual Schottky | 2/ch | 220 Ω + BAT54S |
| Filter resistors/capacitors | 4/ch | 1% R + C0G C per ~400 kHz 4th-order design |
| ADC series resistors | 2/ch | 33–100 Ω |
| Decoupling | several | 100 nF ceramic per supply pin + 10 µF bulk |
| Connectors/jumpers/test points | — | headers/BNC adapters, 0.1" jumpers |

## 4. Build and bring-up sequence

1. Build two identical channels with matched layout/component values; keep
   input/output leads short and add labelled test points.
2. Power from NUCLEO 3.3 V with **outputs disconnected from PA3/PC0**. Verify
   3.3 V, 1.65 V bias, quiescent current and DC output near 1.65 V; check no
   excessive heating.
3. Short both inputs through AC coupling (or apply bias) and verify quiet DC
   outputs near bias.
4. Connect series resistors to PA3/PC0; run raw v7 (`FORMAT RAW`) and spectrum
   v8/v9 (`FORMAT SPECTRUM`) captures; verify no ADC overrange/fault and
   CH0/CH1 behave similarly.
5. Apply PA4 common tone through a resistive divider/attenuator (PA4 outputs
   up to ±1800 counts around 2048; do not exceed the selected range) and run
   `tools/spectrum_check.py --no-setup` or the GUI.

## 5. Characterization matrix and record

Record results, date, setup photos/scope notes and any deviations in this
document (replace the TBD entries below). Use on-board FFT (`FORMAT SPECTRUM`,
4096-point Hann, avg 1, 100 kSPS and 1 MSPS) plus external generator/scope.

| Test | Method | Acceptance | Measured |
|---|---|---|---|
| Bias and supply | DMM at TP_bias/3.3 V/GND; measure current | Bias 1.65 ±0.05 V; current documented | TBD |
| DC offset/gain | DC input at 1x and 10x range | Document offset/gain | TBD |
| Input impedance | Known series resistor / LCR at 1 kHz | ≥100 kΩ direct | TBD |
| Frequency response | Sweep 10 Hz–2 MHz at fixed amplitude | ±0.5 dB 10 Hz–100 kHz; -3 dB 350–450 kHz | TBD |
| Alias/stopband | Tone at 1 MHz and above Nyquist | ≥20 dB attenuation at 1 MHz | TBD |
| Noise floor | Shorted input, 4096 FFT, 100 kSPS/1 MSPS | Record dBFS/bin and µVrms; compare bare NUCLEO | TBD |
| THD/SFDR/ENOB | 1 kHz, 10 kHz, 31.25 kHz, near full-scale | Record dBc/dB/%/bits | TBD |
| Crosstalk | Drive CH0, terminate CH1 (and reverse) | Record dB | TBD |
| Max input/protection | ±15 V at attenuated input; direct clamp check | No damage/latch-up; ADC within rails | TBD |
| 1 MSPS settling | 31.25 kHz (and higher) tone, 3-cycle sampling | Peak within ±1 dB; 0 board drops | TBD |
| Calibration | Fit tone amplitude vs reported dBFS at 100 kSPS/1 MSPS | End-to-end within ±1 dB | TBD |

## 6. Calibration and documentation

- Derive per-board gain/offset or dB offset from measured known-amplitude tones
  if needed; record the correction here. The current firmware dBFS reference is
  a 2048-count sine; if a board-specific correction is required, document it
  and add a small host/firmware calibration note/task.
- Update `README.md`, `docs/ADC_CONFIG.md`, `docs/ROADMAP.md` and release notes
  with final measured M5 results once the prototype is characterized.
