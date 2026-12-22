# Spec Delta

## ADDED Requirements

### Requirement: Spectrum-only repository contents

The `host/` tree, packaging, CI workflows, tests and `openspec/specs/` SHALL
contain only STM32-Spectrum functionality (protocol v7/v8, spectrum client/math,
PySide6 GUI/CLI, PID lock, packaging, tests). Inherited DAQ host modules
(viewer, session/recorder, trigger, DIO/sync, simulator, viewer packaging) and
DAQ specs SHALL be removed. Maintained docs SHALL describe the spectrum-only
host workflow.

#### Scenario: Repository audit finds no inherited DAQ host code

- **WHEN** the host tree, packaging, CI files and OpenSpec specs are inspected
- **THEN** they contain only spectrum tools/protocol/GUI/CLI and no DAQ session, recorder, trigger, DIO or legacy viewer modules
- **AND** the documentation describes only the spectrum host workflow and protocol v7/v8
