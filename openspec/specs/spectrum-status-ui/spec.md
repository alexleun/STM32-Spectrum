# spectrum-status-ui Specification

## Purpose

Defines the serial status display, LEDs, button behavior and interactive CLI for
spectrum acquisition.

## Requirements

### Requirement: Human-readable spectrum status

The system SHALL print a compact spectrum status line over USART3 at least every
2 seconds. The line SHALL include the measured per-channel frame rate, published
block count, dropped block count, DMA/ADC error count, link state, stream state,
TX/skip counters, latest CH0/CH1 samples, PHY link and generator state.

#### Scenario: Status line is observable

- **WHEN** the serial console is opened at 115200 8N1
- **THEN** a status line appears every 2 seconds with a `SPEC` rate, `blk`, `drop`, `err`, net and `CH0`/`CH1` fields

#### Scenario: Loss is visible

- **WHEN** blocks are dropped because the consumer is stalled
- **THEN** the next status line reports a larger `drop` count

#### Scenario: Dashboard mode

- **WHEN** the operator sends `ui dashboard` or short-presses B1
- **THEN** the display switches to the full-screen spectrum dashboard
- **AND** sending `ui compact` or short-pressing B1 returns to the compact line

### Requirement: Status LEDs and user button

The firmware SHALL drive LD1 as a 1 Hz heartbeat, LD2 while acquisition is
running, LD3 as link/stream indication, and all three together at about 5 Hz to
indicate an acquisition fault. B1 on PC13 (active-high) SHALL short-press toggle
compact/dashboard mode and long-press (2 s) print help.

#### Scenario: Fault pattern

- **WHEN** an acquisition fault is present
- **THEN** all three LEDs blink together
- **AND** `FAULT: <reason>` is printed once per second

#### Scenario: Streaming LED

- **WHEN** the link is up and streaming is active
- **THEN** LD3 is solid on
- **AND** when link is up and not streaming LD3 blinks at 1 Hz

### Requirement: Serial command console

The serial console SHALL accept `help`, `status`, `stream start|stop`, `rate
[<hz>]`, `ui compact|dashboard`, `reset`, `sig <args>`, and the test hooks
`debug fault`, `debug stall <ms>`, `debug txskip <ms>`, `debug linkdown`,
`debug linkup` and `debug sig on|off`. Invalid commands SHALL leave state
unchanged.

#### Scenario: Status command

- **WHEN** the operator sends `status`
- **THEN** the console prints uptime, acquisition counters, rate, net counters, button, signal generator, latest block and any fault

#### Scenario: Stream start and stop from console

- **WHEN** the operator sends `stream start 192.168.1.106 5002` then `stream stop`
- **THEN** the board reports the destination and then reports stream stopped

#### Scenario: Unknown command

- **WHEN** the operator sends an unrecognized command
- **THEN** the console prints `ERR unknown command` and changes nothing
