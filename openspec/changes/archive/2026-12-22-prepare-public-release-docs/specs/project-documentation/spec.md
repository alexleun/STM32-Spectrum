# Spec Delta

## ADDED Requirements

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
