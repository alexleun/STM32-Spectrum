# Spec Delta

## ADDED Requirements

### Requirement: Trend legend visibility is toggleable and persistent

The main window SHALL provide a checkable View -> Show legend action that shows
or hides the channel legend box on every board trend pane and the Overlay chart,
with the legend hidden by default and rendered compactly when shown. The chosen
visibility SHALL persist in application configuration and apply to panes added
later.

#### Scenario: Hide or show the legend

- **WHEN** the operator toggles View -> Show legend
- **THEN** every connected board trend pane and the Overlay chart show or hide their legend box immediately
- **AND** newly connected boards respect the current setting
- **AND** channel display names still update the legend labels when shown

#### Scenario: Legend setting persists

- **WHEN** the operator changes Show legend and closes/reopens the window
- **THEN** `config.json` contains `show_legend` with the selected boolean value
- **AND** the action checked state and all trend panes/overlay reflect that value on startup
