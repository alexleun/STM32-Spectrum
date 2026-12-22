# Boards

## STM32-Spectrum board

| Label | Board IP | Board | VCP | MBED |
|---|---|---|---|---|
| SPECTRUM-01 | `192.168.1.60` | NUCLEO-F746ZG | COM6 | `E:` |

The host PC wired Ethernet address is `192.168.1.106/24` (set once with
`host-ip.cmd`; Wi-Fi stays DHCP).

The default firmware IP is `192.168.1.60` so this board can share the
`192.168.1.0/24` LAN with an STM32-DAQ board at `192.168.1.50`. Override a
build with:

```bat
build.cmd -BoardIp 192.168.1.60
flash.cmd -BoardIp 192.168.1.60
```

`flash.cmd -BoardIp <ip>` rebuilds and flashes in one step. Select a probe with
`flash.cmd -StlinkSn <SN>` if more than one ST-LINK is attached.

## Monitoring and checks

```bat
probe.cmd
monitor.cmd -Port COM6 -Seconds 10
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
```

Both boards on the same LAN use distinct static IPs; do not run another DHCP
client for those addresses.
