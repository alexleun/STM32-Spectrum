# Security policy

## Supported versions

STM32-Spectrum is a hardware/software project released as source and portable
Windows host packages. Security fixes are provided for the latest release only.

| Component | Version | Supported |
|---|---|---|
| Firmware | 1.3.x | Yes |
| Host CLI / GUI (`stm32-spectrum`) | 0.3.x | Yes |
| Older firmware or host versions | < 1.3 / < 0.3 | No |

## Reporting a vulnerability

Please **do not** open a public issue for a security problem. Report it
privately through GitHub's private vulnerability reporting:

1. Open the repository's **Security** tab.
2. Click **Report a vulnerability**.
3. Include a description, affected component/version, steps to reproduce, and
   any proposed fix or mitigation.

Direct link:
<https://github.com/alexleun/STM32-Spectrum/security/advisories/new>

You can expect an initial acknowledgement within a few days. Please allow time
for a fix and coordinated disclosure before publishing details.

## Scope and security model

STM32-Spectrum is a bench/laboratory instrument prototype, not a hardened or
safety-certified product. In particular:

- The UDP control plane on port 5000 is **unauthenticated** and has no
  encryption. Any host on the same network can send commands. Run the board on
  an isolated or trusted LAN; do not expose it directly to the Internet.
- The firmware has no user accounts, filesystem, or remote shell. Commands can
  change acquisition settings, start/stop streams and control the PA4 test
  signal.
- The host tools open local UDP sockets and a data-port PID lock. Review the
  code before running a packaged executable from an untrusted source.
- Hardware inputs are unprotected on the bare NUCLEO board and accept 0–3.3 V
  only. Over-voltage damage is a hardware limitation, not a software
  vulnerability; see [docs/AFE_M5.md](docs/AFE_M5.md) for the planned input
  front end.

Reports about denial of service from crafted UDP packets, unsafe parsing in the
host or firmware, path handling in packaging, or workflow supply-chain issues
are in scope. Please redact MAC addresses, probe serial numbers and personal
paths from logs and attachments.
