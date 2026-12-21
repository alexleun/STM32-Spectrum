# Spec Delta

## ADDED Requirements

### Requirement: Trend waveform shows local wall-clock datetime

The trend waveform SHALL label its bottom time axis with sparse local wall-clock
dates/times (`HH:MM:SS`) anchored to the host receipt time of the board's first
block, without labeling every sample point. The hover cursor readout SHALL show
the full local datetime including date and milliseconds. Relative seconds SHALL
remain the internal coordinate so zoom/pan, downsampling, trigger markers and
captures are unchanged.

#### Scenario: Display wall-clock labels on the waveform

- **WHEN** a board is streaming and blocks include a host receipt timestamp
- **THEN** the trend bottom axis shows local `HH:MM:SS` labels only at automatic tick positions (not per sample)
- **AND** the axis label reads `Local time`
- **AND** zooming below one second adds fractional seconds
- **AND** when visible ticks cross midnight the labels include the date (`MM-DD HH:MM:SS`)

#### Scenario: Cursor identifies the logged event time

- **WHEN** the operator hovers over the trend waveform
- **THEN** the cursor readout shows the nearest sample's full local datetime (`YYYY-MM-DD HH:MM:SS.mmm`) and the channel value for the first visible channel
- **AND** trigger markers and pan/zoom coordinates remain aligned with the same time scale

#### Scenario: Overlay and unanchored fallback

- **WHEN** the Overlay chart is shown with anchored boards
- **THEN** its time axis uses the active board's local wall-clock anchor (falling back to the first anchored board) and overlaid curves are shifted by their board anchor differences
- **AND** a trend with no wall anchor still displays relative seconds and a relative cursor readout
