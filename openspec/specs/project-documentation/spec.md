# project-documentation Specification

## Purpose

Defines the repository documentation and release metadata expectations for
STM32-Spectrum so maintained documents stay accurate and link to existing files.

## Requirements

### Requirement: Maintained documentation describes STM32-Spectrum

Maintained root, host, packaging and release documents SHALL describe
STM32-Spectrum (dual-channel spectrum analyzer, protocol v7 raw and v8 spectrum,
on-board FFT, Windows 11 PySide6 GUI) rather than the inherited 17-channel
STM32-DAQ. Stale inherited documents and references to removed files SHALL be
removed or rewritten. Intentional coexistence notes about an STM32-DAQ board on
the same LAN are allowed.

#### Scenario: Release and contribution documents are current

- **WHEN** the reader opens `README.md`, `RELEASE_NOTES.md` or `CONTRIBUTING.md`
- **THEN** it describes STM32-Spectrum, its current build/flash/GUI commands and the M4 feature set
- **AND** it has no references to deleted documents such as `docs/HOST_APP.md` or `docs/PROGRAMMING_GUIDE.md`

#### Scenario: Packaging and issue templates match the project

- **WHEN** the reader opens the host packaging README, firmware release README text or issue templates
- **THEN** they use STM32-Spectrum naming, board IP `192.168.1.60` defaults and current spectrum commands
- **AND** they do not instruct the operator to check removed DIO or 17-channel DAQ behavior

### Requirement: Firmware protocol and ADC docs cover M4

The ADC/protocol references SHALL document the on-board FFT analyzer settings,
protocol v8 chunk stream and the raw v7 default, in addition to the rate/clock/
pin configuration. Pin documentation SHALL use consistent signal names.

#### Scenario: Protocol and ADC reference reflects M4

- **WHEN** the reader opens `docs/UDP_PROTOCOL.md` or `docs/ADC_CONFIG.md`
- **THEN** both document v7 raw and v8 spectrum behavior, the analyzer commands and dBFS encoding
- **AND** `docs/ADC_CONFIG.md` records the measured on-board FFT verification results

### Requirement: Documentation metadata and references validate

Host package metadata SHALL use STM32-Spectrum wording, and maintained documents
SHALL link only to existing repository files. OpenSpec validation SHALL pass
strictly and host tests SHALL pass after the housekeeping change.

#### Scenario: Validation after housekeeping

- **WHEN** the housekeeping change is applied
- **THEN** `openspec validate --specs --strict` passes with all capabilities valid
- **AND** host tests pass and no maintained document links to a missing local file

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

### Requirement: Public GitHub community files

The repository SHALL provide public-release GitHub metadata: a security policy
with private vulnerability reporting, a contributor code of conduct, a
changelog, issue-template configuration linking security/docs, Dependabot
configuration and a PR/contributing workflow. Maintained docs SHALL link to
these files.

#### Scenario: Community health files present

- **WHEN** the repository is viewed on GitHub for a public release
- **THEN** `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `LICENSE`, issue templates and PR template are present and consistent with STM32-Spectrum versions and links

### Requirement: Current public protocol and GUI documentation

Maintained docs SHALL describe protocol v7 raw, protocol v9 spectrum with
phase (v8 magnitude-only accepted by the host), the current GUI (dockable setup
panel, menus/toolbar, custom frequency Start/Stop, cursor, view toggles,
markers, hold/average traces), GitHub release downloads and the planned M5
analog front end. The host tree SHALL not contain stale inherited DAQ helper
scripts.

#### Scenario: Public docs and host tree are current

- **WHEN** README, release notes, protocol/ADC/roadmap/plan/host docs and `host/` are reviewed
- **THEN** they consistently describe v7/v8/v9 behavior and current GUI features, contain no private/span-preset/inherited DAQ-script leftovers, and local documentation links resolve
