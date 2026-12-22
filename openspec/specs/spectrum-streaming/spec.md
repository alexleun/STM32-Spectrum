# spectrum-streaming Specification

## Purpose

Defines the spectrum-mode network identity, UDP control plane, protocol v7
self-describing data packets, host/tools validation and loss-aware diagnostics.

## Requirements

### Requirement: Static network identity and link reporting

The board SHALL obtain the IPv4 address `192.168.1.60` with netmask
`255.255.255.0` and gateway `192.168.1.1`, using a locally administered MAC
address. It SHALL answer ICMP echo requests when the Ethernet link is up and
SHALL report link state changes on the serial console.

#### Scenario: Board is reachable

- **WHEN** the Ethernet cable is connected and the host runs `ping 192.168.1.60`
- **THEN** the board replies to the echo requests

#### Scenario: Link loss is reported

- **WHEN** the Ethernet cable is disconnected while the board is running
- **THEN** the serial console reports the link-down transition
- **AND** the board stops transmitting sample packets

### Requirement: Per-board static IPv4 configuration

The board IPv4 address SHALL be selectable at build time without editing
CubeMX-generated code. The default SHALL be `192.168.1.60`. Building with a
different address SHALL make the board use that address and report it in the
boot banner and status display.

#### Scenario: Unique board address

- **WHEN** the firmware is built with `192.168.1.61` and flashed
- **THEN** the board responds at `192.168.1.61`
- **AND** the banner/status reports `192.168.1.61`

#### Scenario: Default address

- **WHEN** the firmware is built without an override
- **THEN** the board uses `192.168.1.60`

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

### Requirement: Streaming never blocks acquisition

If the transmitter has no free buffer or no complete block is available, the
board SHALL skip that packet rather than block the acquisition path. It SHALL
increment a skip/drop counter and expose the counter in `STATUS` and in periodic
serial diagnostics.

#### Scenario: Host stops reading

- **WHEN** the host stops receiving while acquisition continues
- **THEN** sampling and acquisition counters continue to advance
- **AND** the packet skip/drop counter increases

### Requirement: Discovery and capability reporting

`HELLO` SHALL return in one datagram the device name, firmware revision,
`proto=7`, `ch=2`, `frames=256`, `rate=100000`, `dio=0`, board IPv4 address and
uptime plus one descriptor line per channel giving index, name, unit and nominal
scale.

#### Scenario: HELLO in spectrum mode

- **WHEN** the host sends `HELLO`
- **THEN** the identity line reports `proto=7`, `ch=2`, `frames=256`, `rate=100000`, `dio=0`, `board=192.168.1.60`
- **AND** descriptor lines list `CH0` and `CH1` with unit `V` and nominal scale

#### Scenario: Descriptors match the data

- **WHEN** a capture is decoded using the `HELLO` descriptors
- **THEN** the number of descriptors equals the header channel count and the names line up with the payload

### Requirement: Host tools validate the spectrum stream

The repository SHALL provide a host protocol library and CLI tools that decode
and validate v7 packets, report packet/frame/per-channel rates, invalid packets
and sequence gaps, and provide a spectrum check tool that estimates CH0/CH1
common-tone lag.

#### Scenario: Successful spectrum check

- **WHEN** `tools/spectrum_check.py` captures a stream with a common PA4 tone connected to A0 and A1
- **THEN** it reports 0 invalid packets, ~390.6 packets/s, ~100 kSPS per channel, high CH0/CH1 correlation and skew within the configured limit
- **AND** it exits with status 0

#### Scenario: No stream available

- **WHEN** no valid spectrum packets arrive within the timeout
- **THEN** the tool exits with a non-zero status and an explanatory message

### Requirement: Spectrum analysis configuration commands

The UDP control plane SHALL additionally accept `FORMAT RAW|SPECTRUM`,
`FFT <1024|2048|4096>`, `WINDOW <hann|blackmanharris|flattop>`, `AVG <1..64>`
and `FPS <1..50>`. Commands SHALL be accepted only while not streaming
(`ERR ... BUSY` otherwise), invalid values SHALL return an error without
changing state, and `STATUS`/`HELLO` SHALL report the active format and
analysis configuration plus `raw=1 spectrum=1` capability tokens.

#### Scenario: Format command validation

- **WHEN** the host sends `FORMAT SPECTRUM` while idle
- **THEN** the reply is `OK FORMAT spectrum` and `HELLO` reports `proto=8` and `format=spectrum`
- **WHEN** the host sends `FORMAT BAD` or `FORMAT RAW` while streaming
- **THEN** the board returns an error and keeps the previous format

#### Scenario: Analyzer config reported

- **WHEN** the host sends `STATUS` after `FFT 2048`, `WINDOW BLACKMANHARRIS`, `AVG 8`, `FPS 10`
- **THEN** the reply contains `fft=2048 window=blackmanharris avg=8 fps=10 bins=1025`
