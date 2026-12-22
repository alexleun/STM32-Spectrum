# Tasks

## 1. Firmware/host defaults

- [x] 1.1 Change `CMakeLists.txt` default `DAQ_BOARD_IP` to `0xC0A8013C` (`192.168.1.60`), host CLI/client/GUI config defaults to `192.168.1.60`, and standalone tool/example `--board` defaults accordingly; update affected tests/docs and verify `build.cmd` and host pytest pass. Result: build OK; 238 host tests passed; tools default to `192.168.1.60`.
- [x] 1.2 Rebuild and flash with `flash.cmd -BoardIp 192.168.1.60`; verify `ping 192.168.1.60`, `HELLO` reports `board=192.168.1.60`, `.50` no longer answers, and DAQ v6 plus spectrum v7 checks still pass. Result: flashed via SWD; ping/HELLO on `.60` OK, ping `.50` timeout; DAQ capture 250.3 pps 0 invalid; spectrum check 390.9 pps, 100.07 kSPS/ch, skew +0.0010 us, PASS; left in DAQ mode.
