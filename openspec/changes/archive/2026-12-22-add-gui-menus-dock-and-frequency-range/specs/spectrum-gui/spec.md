# Spec Delta

## ADDED Requirements

### Requirement: Standard menus and key-control toolbar

The GUI SHALL provide a Windows-style menu bar: File (Export CSV, Save
Screenshot, Exit), Setup (Show Controls Panel, Default Settings, Auto Set,
Clear Traces, Clear Markers), View (checkable Spectrum, Waterfall, Phase,
Marker Table, Legend, Cursor) and Help (About STM32-Spectrum). A visible top
toolbar SHALL contain Connect/Start, Stop, Default and Auto controls.

#### Scenario: Menu and toolbar available

- **WHEN** the spectrum window opens
- **THEN** File/Setup/View/Help menus and the Connect/Start, Stop, Default and Auto toolbar buttons are present and functional
- **AND** View menu checkable actions stay synchronized with their checkboxes

### Requirement: Dockable compact setup panel

The analyzer, display, trace, marker and view controls SHALL be arranged in a
compact right-side dockable, scrollable setup panel rather than multiple
full-width rows over the plots. The panel SHALL be movable/floatable and
toggleable from the Setup menu.

#### Scenario: Control panel visible and toggleable

- **WHEN** the operator unchecks Setup > Show Controls Panel
- **THEN** the controls dock hides and the plot area expands; re-checking restores it

### Requirement: Custom frequency display range

The GUI SHALL provide frequency start/stop controls (kHz) and a Full span button
to set the displayed frequency range. The selected range SHALL apply to the
spectrum and phase plots (linear or log axis) and waterfall frequency axis and
SHALL persist across incoming frames; Default/Auto SHALL restore full span.

#### Scenario: Display 10-50 kHz range

- **WHEN** the operator sets Start=10 kHz and Stop=50 kHz
- **THEN** spectrum, phase and waterfall X axes show 10 kHz..50 kHz
- **AND** Full span restores 0..current Nyquist

### Requirement: Marker overlays independent of marker table

Peak Marker and click-to-add markers SHALL work and remain visible on the
spectrum plot when only Spectrum view is enabled (waterfall and marker table
hidden); the Marker table toggle SHALL only hide/show the table.

#### Scenario: Only spectrum view enabled

- **WHEN** Waterfall view and Marker table are unchecked and the operator clicks Peak Marker
- **THEN** a marker is added, its marker line/label is visible on the spectrum, and the hidden marker table is updated
