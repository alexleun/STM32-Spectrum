# Spec Delta

## ADDED Requirements

### Requirement: HF live CH0 trace toggle

The HF GUI SHALL provide a `CH0 live` checkbox (default checked) that controls
visibility of the live CH0 spectrum trace independently of the Max hold, Min
hold and Average trace toggles. Unchecking it SHALL leave selected hold/average
traces visible.

#### Scenario: Show only hold and average traces

- **WHEN** Max hold is enabled and `CH0 live` is unchecked
- **THEN** the live CH0 curve is hidden and the Max hold trace remains visible
- **AND** re-checking `CH0 live` restores the live CH0 curve

#### Scenario: Default restores CH0 live

- **WHEN** the operator clicks Default
- **THEN** `CH0 live` is checked again

## MODIFIED Requirements

### Requirement: HF frequency range and markers up to Nyquist

The HF GUI SHALL provide dynamic frequency Start/Stop controls up to active
Nyquist (1800/2700/3600 kHz at 3.6/5.4/7.2 MSPS), Full span, in-plot marker
anchoring, range-limited Peak Marker and automatic Hz/kHz/MHz frequency
formatting. Marker rows SHALL be selectable for individual deletion; Clear
markers removes all.

#### Scenario: Select high-frequency range

- **WHEN** the 5.4 MSPS profile is active and Start=10 kHz, Stop=2700 kHz
- **THEN** the spectrum and CH0 waterfall display 10–2700 kHz
- **AND** Peak Marker only selects peaks within that range
- **AND** marker table frequency/delta columns display automatic Hz/kHz/MHz units

#### Scenario: Max span at 5.4 MSPS

- **WHEN** the operator clicks Full span on the 5.4 MSPS profile
- **THEN** Start=0 kHz and Stop=2700 kHz

#### Scenario: HF marker selection and deletion

- **WHEN** two CH0 markers exist and the operator selects one marker row and deletes it
- **THEN** only the selected marker is removed and remaining markers are renumbered and redrawn
