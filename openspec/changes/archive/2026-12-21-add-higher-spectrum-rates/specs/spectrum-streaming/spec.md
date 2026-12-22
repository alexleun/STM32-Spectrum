# Spec Delta

## MODIFIED Requirements

### Requirement: UDP control plane

The board SHALL accept the case-insensitive IPv4/UDP commands `START`, `STOP`,
`STATUS`, `HELLO` (alias `INFO`), `RATE <hz>` and `SIG <args>` on port `5000`.
`START` streams to the sender on port 5001 unless a port in 1024-65535 is given;
`STOP` ends the stream; `STATUS` summarises state; `HELLO` reports identity and
capabilities; `RATE` selects one of the supported spectrum rates; `SIG` controls
the PA4 test generator. Unknown commands return an error.

#### Scenario: Start streaming

- **WHEN** the host sends `START` to port 5000
- **THEN** the board replies with an acknowledgement containing the destination address and port 5001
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
- **THEN** the reply contains `link`, `stream`, `tx`, `skip`, `channels=2`, `rate`, `tick`, `fault`, `acq_drop` and `acq_err`

#### Scenario: Rate change is accepted only for 100000

- **WHEN** the host sends `RATE 100000` while not streaming
- **THEN** the board acknowledges `OK RATE 100000`
- **AND** other supported presets are accepted by the high-rate requirement while unsupported rates or rates sent while streaming are refused

#### Scenario: Supported spectrum rates are accepted

- **WHEN** the host sends `RATE 200000`, `RATE 500000` or `RATE 1000000` while not streaming
- **THEN** the board acknowledges `OK RATE <hz>`
- **AND** subsequent packets report that sample rate

#### Scenario: Rate change is refused while streaming

- **WHEN** the host sends `RATE 500000` during an active stream
- **THEN** the board replies `ERR RATE BUSY` and the rate stays unchanged

#### Scenario: Unsupported rate is refused

- **WHEN** the host sends a rate outside 100000/200000/500000/1000000
- **THEN** the board replies with an error and the rate is unchanged

#### Scenario: Unknown command

- **WHEN** the host sends an unrecognized command
- **THEN** the board replies with an error indication
- **AND** the current streaming state is unchanged

### Requirement: Self-describing protocol v7 spectrum packet

Each data packet SHALL use a 32-byte little-endian header: magic `DAQ1`,
`version=7`, `header_len=32`, streaming/tick flags, sequence, timestamp,
`sample_rate_hz` in {100000, 200000, 500000, 1000000}, `channels=2`,
`frames=256`, `payload_bytes=1024`, CRC-16/CCITT-FALSE and `sync_tick` (last
frame index). Payload SHALL be frame-major interleaved little-endian `(CH0,CH1)`
u16 pairs with no DIO trailer; datagram size SHALL be 1056 bytes.

#### Scenario: Version 7 datagram shape

- **WHEN** the host receives a spectrum packet
- **THEN** `version=7`, `header_len=32`, `channels=2`, `frames=256`, `payload_bytes=1024`
- **AND** `sample_rate_hz` is one of the supported spectrum rates
- **AND** the CRC-16 over the 1024-byte payload matches `crc16`
- **AND** the datagram is 1056 bytes

#### Scenario: Paired samples are frame-major

- **WHEN** frame i is decoded from a v7 payload
- **THEN** its two values are the CH0 and CH1 samples taken on the same trigger
- **AND** the values occupy consecutive little-endian 16-bit words at frame offset i*4

#### Scenario: Corrupt or malformed packet is rejected

- **WHEN** a packet has bad magic, invalid v7 shape, unsupported rate, bad length, trailing bytes or bad CRC
- **THEN** the host counts it as invalid and does not add it to the capture

#### Scenario: Sequence continuity

- **WHEN** the host receives a continuous stream without loss
- **THEN** each packet's sequence number is exactly one greater than the previous packet's sequence number, modulo 2^32
