# Proposal

> Status: **SUSPENDED (2026-12-23)** — hardware-development milestone deferred.
> Documentation tasks are complete; tasks 2.x/3.x remain parked until reopened.
> Current focus: `trial-adc-physical-limits`.

## Why

The M4 firmware, protocol and GUI are ahead of the hardware. The bare
NUCLEO-F746ZG inputs are unbuffered, unipolar 0–3.3 V, have no input protection
and no anti-alias filter, so real measurements are limited by the board rather
than the analyzer code. M5 adds the analog front end (AFE) needed to make the
calibrated spectrum/THD results meaningful on external signals.

## What Changes

- Define requirements for a matched dual-channel analog front end:
  - AC/DC coupling with mid-rail bias (~1.65 V), selectable input range and
    input protection
  - low-impedance op-amp buffer driving PA3/PC0
  - anti-alias low-pass filter compatible with 1 MSPS (3-cycle sampling)
  - channel-to-channel gain and phase matching
  - 3.3 V NUCLEO power with decoupling, test points and configuration jumpers
- Plan and document a breadboard/perfboard prototype: schematic/topology,
  starter BOM/component values, wiring, bring-up checks and bench measurement
  procedure.
- Add a bench characterization report for noise floor, frequency response,
  THD/SFDR/ENOB, crosstalk, alias rejection, input impedance and gain/offset
  calibration at 100 kSPS and 1 MSPS using the existing on-board FFT/raw tools.
- Keep firmware/protocol changes out of scope unless calibration data requires
  a small documented amplitude-correction step.

## Capabilities

### New Capabilities

- `analog-front-end`: electrical, mechanical/prototype, protection,
  anti-alias, matching and characterization requirements for the M5 input board.

### Modified Capabilities

None. Existing acquisition, protocol v7/v8 and GUI behavior remain unchanged.

## Impact

- New documentation/plan: `docs/AFE_M5.md` (requirements, topology, BOM,
  breadboard wiring and measurement results), plus README/roadmap updates.
- Hardware prototype work: two identical channels on breadboard/perfboard,
  passive components, protection diodes, rail-to-rail op-amps, decoupling and
  test points, powered from the NUCLEO 3.3 V rail.
- No firmware rebuild or host test changes are required to start the prototype;
  characterization uses existing `FORMAT SPECTRUM`/`FORMAT RAW`, GUI and bench
  tools.
