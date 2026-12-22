# Design

## GitHub community files

- `SECURITY.md`: supported versions (firmware 1.3.x, host 0.3.x), private
  reporting via GitHub Security Advisories, and the unauthenticated UDP /
  bench-instrument security model.
- `CODE_OF_CONDUCT.md`: Contributor Covenant v2.1 with GitHub-based reporting.
- `CHANGELOG.md`: Keep a Changelog format; initial `0.3.0` entry covering
  firmware 1.3.0 and host 0.3.0.
- `.github/ISSUE_TEMPLATE/config.yml`: disable blank issues and link private
  security reporting plus documentation.
- `.github/dependabot.yml`: monthly GitHub Actions and `/host` pip updates.
- `.editorconfig`: shared LF/UTF-8/trim defaults.

## Documentation review

- Add CI/license badges, release download link, current GUI bullets and the new
  community docs to `README.md`; link protocol docs as v7 raw / v8/v9 spectrum.
- Fix `RELEASE_NOTES.md` title/version (`firmware 1.3.0, host 0.3.0`), stale
  `Firmware 1.2.0` heading, v8-only core wording and duplicate span-preset
  bullet; add changelog/security/conduct links.
- Update `ROADMAP.md`, `SPECTRUM_PLAN.md`, `DEVELOPMENT.md`, `ADC_CONFIG.md`,
  `UDP_PROTOCOL.md`, `host/README.md`, `AGENTS.md` and `bug_report.yml` to
  current public/protocol v9 wording.
- Remove inherited `host/scripts/*` files that import deleted `stm32daq` GUI
  modules so the host tree is genuinely spectrum-only.
- Clarify stale firmware comments/help text (`v8` -> `v9`, removed DAQ mode
  note) without changing behavior; re-run firmware build/flash/smoke checks.
- Extend `host/packaging/build.py` to copy changelog/community docs and
  `docs/AFE_M5.md` into the portable release folder.

## Verification

- Host pytest (56 tests), OpenSpec strict validation, document link scan.
- Firmware `build.cmd` + `flash.cmd` + serial/UDP smoke after comment/help text
  edits; restore board to RAW/100 kSPS and SIG off.
- Portable package build (or existing CI build) after copy-list change.
