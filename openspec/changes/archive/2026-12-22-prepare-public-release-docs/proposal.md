# Proposal

## Why

The repository is ready for its first public GitHub release, but it still lacks
standard open-source community/security files, some documents still describe
the older v8-only protocol or private/span-preset GUI, and stale inherited DAQ
helper scripts remain under `host/scripts/`. A public release should present
consistent, current documentation and pass GitHub community standards.

## What Changes

- Add public repository health files: `SECURITY.md`, `CODE_OF_CONDUCT.md`,
  `CHANGELOG.md`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/dependabot.yml`
  and `.editorconfig`.
- Update README, release notes, roadmap, technical plan, host README, protocol/
  ADC/development docs and issue template context for protocol v9, current GUI
  features, public-release download instructions and GitHub links.
- Remove stale inherited STM32-DAQ helper scripts under `host/scripts/` that
  still import deleted `stm32daq` modules.
- Update stale v8-only comments/help text and package the extra documentation
  files (including M5 and changelog) in the portable Windows ZIP.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-documentation`: public release community/security files, protocol
  v7/v8/v9 documentation consistency, current GUI/release notes and
  spectrum-only host tree without inherited DAQ scripts.

## Impact

- Documentation and repository metadata, stale script removal, minor comment/
  help-text clarification in firmware, and packaging copy list. No protocol or
  acquisition behavior changes.
