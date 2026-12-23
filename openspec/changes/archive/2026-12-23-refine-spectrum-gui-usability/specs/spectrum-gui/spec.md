# Spec Delta

## ADDED Requirements

### Requirement: Automatic frequency readout units

The GUI SHALL automatically format frequency readouts using Hz below 1 kHz,
kHz below 1 MHz and MHz at or above 1 MHz. Marker labels, marker table cells,
cursor, peak and status readouts SHALL use this formatting; signed frequency
deltas SHALL retain their sign.

#### Scenario: Marker table uses automatic units

- **WHEN** markers are added at 5.005 kHz and 1.350 MHz
- **THEN** the marker table displays `5.005 kHz` and `1.350 MHz`
- **AND** marker labels, cursor and peak readouts use the matching unit

#### Scenario: Signed delta formatting

- **WHEN** a marker delta is zero Hz or a positive/negative offset in kHz
- **THEN** the delta cell shows `0.0 Hz` or the signed value with its unit

### Requirement: Selectable markers with individual deletion

The GUI SHALL allow selecting a marker row in the marker table. The selected
marker's plot line SHALL be highlighted, and the Delete marker button or Delete
key SHALL remove only that marker. Clear markers SHALL continue to remove all
markers.

#### Scenario: Delete one selected marker

- **WHEN** two markers exist and the operator selects the second marker row and clicks Delete marker
- **THEN** only that marker is removed and the remaining marker is renumbered M1
- **AND** the table, plot markers and M1-relative deltas refresh

#### Scenario: Delete key and no selection

- **WHEN** a marker row is selected and Delete is pressed
- **THEN** the selected marker is removed
- **AND** Delete marker is disabled when no row is selected
