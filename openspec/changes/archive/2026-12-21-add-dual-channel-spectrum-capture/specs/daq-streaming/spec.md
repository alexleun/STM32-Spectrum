# Spec Delta

## MODIFIED Requirements

### Requirement: UDP control plane

The board SHALL accept the case-insensitive IPv4/UDP commands `START`, `STOP`,
`STATUS`, `HELLO` (alias `INFO`), `RATE <hz>` and `MODE [daq|spectrum]` on port
`5000`. `START` streams to the sender, on port 5001 unless a port in 1024-65535
is given; `STOP` ends the stream; `STATUS` summarises state; `HELLO` reports
identity and capabilities; `RATE` selects the trigger rate for the active mode;
`MODE` reports or switches the acquisition mode. Unknown commands return an
error.

#### Scenario: Start streaming

- **WHEN** the host sends `START` to port 5000
- **THEN** the board replies with an acknowledgement containing the destination
  address and port 5001
- **AND** sample packets begin arriving at that destination

#### Scenario: Start with an explicit port

- **WHEN** the host sends `START 5002`
- **THEN** the board acknowledges port 5002
- **AND** sample packets arrive at the sender on port 5002

#### Scenario: Invalid data port is refused

- **WHEN** the host sends `START 0` or `START 70000`
- **THEN** the board replies with an error and does not change the stream

#### Scenario: Stop streaming

- **WHEN** the host sends `STOP` while streaming
- **THEN** the board acknowledges the command
- **AND** no new sample packets are sent after the acknowledgement

#### Scenario: Status query

- **WHEN** the host sends `STATUS`
- **THEN** the reply contains the streaming state, packet count, dropped and
  skipped packet count, channel count and the active sample rate

#### Scenario: Unknown command

- **WHEN** the host sends an unrecognized command
- **THEN** the board replies with an error indication
- **AND** the current streaming state is unchanged

#### Scenario: Rate change is accepted

- **WHEN** the host sends `RATE 5000` in DAQ mode while not streaming
- **THEN** the board acknowledges with the accepted rate
- **AND** subsequent packets report a sample rate of 5000 Hz

#### Scenario: Rate change is accepted in spectrum mode

- **WHEN** the host sends `RATE 100000` in spectrum mode while not streaming
- **THEN** the board acknowledges `OK RATE 100000`
- **AND** subsequent v7 packets report a sample rate of 100000 Hz

#### Scenario: Rate change is refused while streaming

- **WHEN** the host sends `RATE 5000` during an active stream
- **THEN** the board replies with an error and the stream continues at the
  previous rate

#### Scenario: Unsupported rate is refused

- **WHEN** the host sends a rate outside the active mode's supported presets
- **THEN** the board replies with an error and the rate is unchanged

#### Scenario: Mode command reports and switches

- **WHEN** the host sends `MODE` while idle
- **THEN** the reply states the active mode
- **AND** `MODE SPECTRUM` or `MODE DAQ` switches modes and is refused while streaming

### Requirement: Host and tools accept versions 1 to 6

The host library, UDP receiver, ADC/spectrum tools and raw-UDP example SHALL
accept packet versions 1 to 7, validating each version's payload layout and CRC.
Versions 1-5 have no DIO trailer, version 6 has an 80-byte DIO trailer, and
version 7 has two interleaved channels without a trailer. Unknown versions,
trailing bytes and length mismatches SHALL be rejected.

#### Scenario: Version 5 capture remains readable

- **WHEN** a version 5 packet is decoded
- **THEN** it is accepted with no DIO data and the existing channel layout

#### Scenario: Version 6 packet is decoded

- **WHEN** a version 6 packet is decoded
- **THEN** the decoder returns the analog frames and the 40-word DIO trailer

#### Scenario: Version 7 spectrum packet is decoded

- **WHEN** a version 7 packet is decoded
- **THEN** it is accepted with 2 channels, 256 frames, 1024 payload bytes and no DIO trailer
- **AND** its CRC-16 covers the full 1024-byte payload

#### Scenario: Invalid trailer size is refused

- **WHEN** a version 6 packet declares 1360 payload bytes instead of 1440
- **THEN** the decoder rejects it as invalid

#### Scenario: Oversized datagram is refused

- **WHEN** a valid v4, v5, v6 or v7 datagram has trailing bytes appended
- **THEN** the decoder rejects it as invalid

#### Scenario: Known-value binary fixtures decode

- **WHEN** a checked-in 1472-byte v6 fixture, legacy v5 fixture or v7 spectrum fixture is decoded
- **THEN** their header fields, samples, trailer (when present) and CRC match the known fixture values

## ADDED Requirements

### Requirement: Protocol version 7 spectrum packet

Protocol version 7 SHALL carry paired two-channel spectrum blocks in the
32-byte header plus a 1024-byte CRC-16 protected payload. Each frame SHALL be a
little-endian pair of unsigned 16-bit CH0 and CH1 samples with no DIO trailer.
A v7 datagram SHALL be 1056 bytes and fit one Ethernet frame without IP
fragmentation; `sync_tick` SHALL identify the block's last frame index.

#### Scenario: Version 7 datagram shape

- **WHEN** the host receives a version 7 data packet in spectrum mode
- **THEN** `version=7`, `header_len=32`, `channels=2`, `frames=256`, `sample_rate_hz=100000`, `payload_bytes=1024`
- **AND** the CRC-16/CCITT-FALSE over the 1024-byte payload matches `crc16`
- **AND** the datagram is 1056 bytes

#### Scenario: Paired samples are frame-major

- **WHEN** frame i is decoded from a v7 payload
- **THEN** its two values are the CH0 and CH1 samples taken on the same trigger
- **AND** the values occupy consecutive little-endian 16-bit words at frame offset i*4

#### Scenario: CRC protects the spectrum payload

- **WHEN** the host recomputes CRC-16/CCITT-FALSE over the 1024-byte v7 payload
- **THEN** it matches `crc16`
- **AND** a corrupted payload byte is rejected as invalid

#### Scenario: DAQ v6 stream is unchanged

- **WHEN** the board is in DAQ mode
- **THEN** it continues to emit 1472-byte protocol v6 packets with 17 analog channels and the DIO trailer

### Requirement: Mode-aware discovery and status

`HELLO` and `STATUS` SHALL report the active mode and the corresponding channel
count, frame count, protocol version and rate without breaking parsers for the
existing DAQ mode.

#### Scenario: HELLO in spectrum mode

- **WHEN** the host sends `HELLO` in spectrum mode
- **THEN** the identity line reports `proto=7`, `ch=2`, `frames=256`, `rate=100000` and `dio=0`
- **AND** the descriptor lines list CH0 and CH1 in packet order

#### Scenario: HELLO in DAQ mode stays compatible

- **WHEN** the host sends `HELLO` in DAQ mode
- **THEN** the reply still reports `proto=6`, `ch=17`, `frames=40`, `rate=10000` and `dio=16`
- **AND** the 17 analog descriptors are unchanged

#### Scenario: STATUS in spectrum mode

- **WHEN** the host sends `STATUS` in spectrum mode
- **THEN** the reply contains the existing streaming fields plus `mode=spectrum` and `channels=2`
