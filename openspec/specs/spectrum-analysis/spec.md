# spectrum-analysis Specification

## Purpose

Defines on-board spectrum computation and its compact network stream so the
STM32 produces calibrated spectrum frames and a host GUI only displays them.

## Requirements

### Requirement: On-board FFT spectrum analysis

In `SPECTRUM` format the firmware SHALL compute a windowed real FFT for both
simultaneous channels and emit spectrum frames. Supported: FFT sizes 1024/2048/
4096 (default 4096), windows Hann (default)/Blackman-Harris/flat-top, exponential
linear-magnitude averaging 1-64 (default 4), target fps 1-50 (default 15), DC
removal. Magnitudes SHALL be uint16 `(dBFS + 120) * 256` clamped to 0-65535
relative to a 2048-count sine; config changes are refused while streaming.

#### Scenario: Default configuration

- **WHEN** the board boots
- **THEN** data format is `RAW` v7, FFT size 4096, window `hann`, average 4, fps 15, bins 2049

#### Scenario: Switch to on-board spectrum output

- **WHEN** the host sends `FORMAT SPECTRUM`, `FFT 2048`, `WINDOW BLACKMANHARRIS`, `AVG 8`, `FPS 10` while idle
- **THEN** each command replies `OK` and `STATUS`/`HELLO` report the new configuration

#### Scenario: Config change refused while streaming

- **WHEN** a stream is active and the host sends `FORMAT`, `FFT`, `WINDOW`, `AVG` or `FPS`
- **THEN** the board replies `ERR ... BUSY` and the active configuration is unchanged

#### Scenario: Known tone produces calibrated peak

- **WHEN** a 5 kHz or 31.25 kHz PA4 sine is sampled with `FORMAT SPECTRUM`, 4096-point Hann FFT at 100 kSPS
- **THEN** the peak bin lies within one bin of the tone frequency
- **AND** its dBFS magnitude is within ±0.5 dB of the expected full-scale tone level

#### Scenario: Dual-channel alignment in spectrum frames

- **WHEN** the same common tone drives A0 and A1
- **THEN** CH0 and CH1 spectrum frames are emitted together with matching peak bins and near-equal magnitudes

### Requirement: Protocol v8 spectrum frame chunks

A spectrum chunk SHALL use the 32-byte header with `version=8`, `channels=2`,
`frames=total_bins`, `sample_rate_hz`, `payload_bytes` and CRC-16 over payload.
The payload SHALL start with a 16-byte LE header (`bin_start, bin_count,
total_bins, fft_size, window, avg` u16, `frame_seq` u32), then `bin_count` CH0
and `bin_count` CH1 uint16 magnitudes. Chunks SHALL carry up to 256 bins per
channel covering all `total_bins`.

#### Scenario: Chunk shape and reassembly

- **WHEN** a 4096-point FFT spectrum frame (2049 bins) is streamed
- **THEN** it arrives as 9 v8 datagrams with `bin_start` 0,256,...2048 and total payload length matching `16 + 4*bin_count`
- **AND** the host reassembles one complete SpectrumFrame with 2049 bins per channel and one `frame_seq`

#### Scenario: Incomplete spectrum frame is discarded

- **WHEN** a chunk for a spectrum frame is missing or has an invalid CRC/length
- **THEN** the host does not publish that frame and counts the loss

### Requirement: Raw v7 remains selectable

The board SHALL accept `FORMAT RAW` while idle and restore v7 256-frame raw
packet streaming with no analyzer output; existing raw verification tools and
regression captures SHALL continue to work after issuing `FORMAT RAW`.

#### Scenario: Raw fallback

- **WHEN** the host sends `FORMAT RAW` and starts a stream
- **THEN** packets are protocol v7 raw paired frames as before

### Requirement: Host protocol and spectrum client

The host protocol library SHALL accept versions 1 to 8, validate v8 chunks and
expose frames; a standard-library spectrum client SHALL reassemble chunks in
sequence and expose frame callbacks/counters; existing client raw behavior
stays compatible.

#### Scenario: Host decodes v8 fixture

- **WHEN** a checked-in v8 chunk is decoded
- **THEN** its header fields, spectrum metadata and planar magnitudes match known values

#### Scenario: Live spectrum stream via client

- **WHEN** the spectrum client starts a v8 stream from the board
- **THEN** it receives complete frames, reports packet/frame rates, invalid and lost counts

### Requirement: Protocol v9 phase-difference chunks

Protocol v9 SHALL use the 32-byte header and 16-byte spectrum metadata of v8
with chunks of up to 192 bins. Payload SHALL be planar CH0 uint16 magnitudes,
CH1 uint16 magnitudes, then int16 CH1-minus-CH0 phase in 0.01° units
(-18000..18000), length 16 + 6*bin_count (datagram <=1200 bytes). Spectrum
mode HELLO SHALL report proto=9; host SHALL accept v7, v8 and v9.

#### Scenario: v9 chunk shape and reassembly

- **WHEN** a 4096-point frame (2049 bins) is sent as v9 chunks
- **THEN** it arrives as 11 chunks with bin_start 0,192,...1920
- **AND** each payload is 16+6*bin_count bytes and the host reassembles magnitudes and phase per bin

#### Scenario: Common tone phase near zero

- **WHEN** the same PA4 tone drives A0 and A1 and FORMAT SPECTRUM streams v9 at 100 kSPS or 1 MSPS
- **THEN** the reported CH1-CH0 phase at the peak is near 0° and 0 board drops occur

#### Scenario: v8 compatibility remains

- **WHEN** the host decodes a v8 magnitude-only frame or a v7 raw packet
- **THEN** it still produces valid frames/packets and GUI phase is unavailable rather than failing
