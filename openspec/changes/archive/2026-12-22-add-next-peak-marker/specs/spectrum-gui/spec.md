# Spec Delta

## ADDED Requirements

### Requirement: Next-highest peak marker

Peak Marker SHALL add the highest unmarked local peak on the selected CH0/CH1
trace: the first click adds M1 at the global peak; each subsequent click adds
M2, M3, ... at the next-highest distinct local peak, excluding bins within
three bins of existing markers on that channel. If no strict local peak exists,
the highest unmarked bin SHALL be used.

#### Scenario: Repeat Peak Marker for second-highest peak

- **WHEN** a frame has a highest peak at bin 205 and a second distinct peak at bin 410
- **THEN** the first Peak Marker click creates M1 at bin 205 and the second click creates M2 at bin 410
- **AND** the marker table shows M2's calibrated dBFS and delta relative to M1

#### Scenario: Sidelobe near existing marker is skipped

- **WHEN** a smaller local peak exists within three bins of an existing marker
- **THEN** the next Peak Marker click selects the next-highest peak outside that exclusion zone

#### Scenario: Marker limit remains enforced

- **WHEN** eight markers already exist and Peak Marker is clicked
- **THEN** no ninth marker is added and the status area shows the marker limit message
