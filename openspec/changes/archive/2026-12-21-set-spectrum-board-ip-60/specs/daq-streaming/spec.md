# Spec Delta

## MODIFIED Requirements

### Requirement: Static network identity and link reporting

The board SHALL obtain the IPv4 address `192.168.1.60` with netmask
`255.255.255.0` and gateway `192.168.1.1`, using a locally administered MAC
address. It SHALL answer ICMP echo requests when the Ethernet link is up and SHALL
report link state changes on the serial console.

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
