# UDP protocol (STM32-Spectrum)

| Item | Value |
|---|---|
| Board IP | `192.168.1.60` default; override with `build.cmd -BoardIp` |
| Netmask / gateway | `255.255.255.0` / `192.168.1.1` |
| MAC | UID-derived locally administered `02:xx:xx:xx:xx:xx` |
| Control port | UDP `5000` |
| Data port | UDP `5001` default; `START <port>` selects 1024-65535 |

## Control plane (UDP 5000)

Commands are ASCII, case-insensitive, terminated by `\n`, `\r\n` or nothing.
Replies go to the sender. Configuration commands (`RATE`, `FORMAT`, `FFT`,
`WINDOW`, `AVG`, `FPS`) are refused while streaming with `ERR <CMD> BUSY`.

| Command | Reply | Effect |
|---|---|---|
| `START [<port>]` | `OK START <ip>:<port>` | Stream to sender on 5001 or `<port>` |
| `STOP` | `OK STOP` | Stop the stream |
| `STATUS` | `STATUS link=... stream=... tx=... ...` | State, counters, active rate, tick, fault, drops, and analyzer config |
| `HELLO` / `INFO` | identity line + 2 `CH` lines + `CHEND` | Discovery and channel descriptors |
| `RATE <hz>` | `OK RATE <hz>` | `100000`, `200000`, `500000` or `1000000` |
| `FORMAT [raw\|spectrum]` | `OK FORMAT raw\|spectrum` | Select v7 raw (default) or v8 on-board FFT stream |
| `FFT <1024\|2048\|4096>` | `OK FFT <n>` | On-board FFT size (default `4096`) |
| `WINDOW <hann\|blackmanharris\|flattop>` | `OK WINDOW <name>` | On-board FFT window (default `hann`) |
| `AVG <1..64>` | `OK AVG <n>` | Exponential linear-amplitude averaging (default `4`) |
| `FPS <1..50>` | `OK FPS <n>` | Target spectrum updates/s (default `15`) |
| `SIG <args>` | `OK SIG ...` / `ERR SIG ...` | PA4 test generator (see `spectrum-signal-generator` spec) |
| anything else | `ERR UNKNOWN` | No state change |

`START` is refused with `ERR LINK DOWN` while the Ethernet link is down, and an
out-of-range port returns `ERR PORT`. A new `START` from another host replaces
the destination. `FORMAT` defaults to `raw` at boot; the on-board analyzer
settings are kept independently and reported even while raw is active.

Example:

```text
STATUS link=up stream=off tx=0 skip=0 test_skip=0 pbuf_alloc_fail=0 udp_send_fail=0 link_unavailable=0 channels=2 rate=100000 port=5001 tick=12345 fault=none acq_drop=0 acq_err=0 format=raw fft=4096 window=hann avg=4 fps=15 bins=2049
```

Discovery (`HELLO`, raw default, `proto=7`):

```text
HELLO stm32-spectrum fw=1.2.0 proto=7 ch=2 frames=256 rate=100000 dio=0 board=192.168.1.60 up=123s format=raw fft=4096 window=hann avg=4 fps=15 bins=2049 raw=1 spectrum=1
CH 0 CH0 V 811
CH 1 CH1 V 811
CHEND
```

After `FORMAT SPECTRUM` while idle, `HELLO` reports `proto=8` and
`format=spectrum`; `RATE`, `FFT`, `WINDOW`, `AVG`, `FPS` and `bins` reflect the
active analyzer configuration. `raw=1 spectrum=1` advertise both formats.

Each `CH` line is `<index> <name> <unit> <nominal uV/count>`. `811` is
`VDDA/4095` at 3.32 V. `dio=0` means no DIO trailer.

## Data plane: protocol v7 raw (default, `FORMAT RAW`)

One 1056-byte UDP datagram = 32-byte header + 1024-byte payload. Little-endian.

| Offset | Size | Field | Value |
|---:|---:|---|---|
| 0 | 4 | magic | `DAQ1` |
| 4 | 1 | version | `7` |
| 5 | 1 | header_len | `32` |
| 6 | 2 | flags | bit 0 streaming, bit 1 tick valid |
| 8 | 4 | sequence | increments per transmitted packet |
| 12 | 4 | timestamp_ms | board tick at block publication |
| 16 | 4 | sample_rate_hz | `100000`, `200000`, `500000` or `1000000` |
| 20 | 2 | channels | `2` |
| 22 | 2 | frames | `256` |
| 24 | 2 | payload_bytes | `1024` |
| 26 | 2 | crc16 | CRC-16/CCITT-FALSE over the 1024-byte payload |
| 28 | 4 | sync_tick | last frame index of the block |
| 32 | 1024 | payload | 256 × frame-major pairs `(CH0 u16 LE, CH1 u16 LE)` |

- `CH0` = A0/PA3, `CH1` = A1/PC0; both sampled on the same TIM2 TRGO trigger.
- Consecutive blocks' `sync_tick` differ by 256 while streaming.
- No DIO trailer exists in v7.
- Datagram length must equal `header_len + payload_bytes` exactly; truncated,
  trailing-byte, wrong-shape, bad-CRC or wrong-length packets are rejected.

## Data plane: protocol v8 spectrum (`FORMAT SPECTRUM`)

The analyzer produces one spectrum frame per processed window containing bins
`0..N/2` (`N/2 + 1` bins: 513/1025/2049 for 1024/2048/4096-point FFT). Each
frame is split into chunks of up to 256 bins per channel and sent as v8
datagrams:

- 4096-point FFT (2049 bins): 9 chunks (8 × 256 + 1 bin)
- 2048-point FFT (1025 bins): 5 chunks (4 × 256 + 1 bin)
- 1024-point FFT (513 bins): 3 chunks (2 × 256 + 1 bin)

Frames are emitted at approximately the configured `FPS`, using window
decimation (`decim = ceil(rate / (FFT_size * FPS))`). Chunk datagrams are at
most 1072 bytes (`32 + 16 + 4 * 256`).

### Common 32-byte header

| Offset | Size | Field | Value |
|---:|---:|---|---|
| 0 | 4 | magic | `DAQ1` |
| 4 | 1 | version | `8` |
| 5 | 1 | header_len | `32` |
| 6 | 2 | flags | bit 0 streaming, bit 1 tick valid |
| 8 | 4 | sequence | increments per transmitted datagram |
| 12 | 4 | timestamp_ms | board tick when the spectrum frame completed |
| 16 | 4 | sample_rate_hz | `100000`, `200000`, `500000` or `1000000` |
| 20 | 2 | channels | `2` |
| 22 | 2 | frames | `total_bins` (513/1025/2049) |
| 24 | 2 | payload_bytes | `16 + 4 * bin_count` |
| 26 | 2 | crc16 | CRC-16/CCITT-FALSE over the payload |
| 28 | 4 | sync_tick | board sample tick of the last sample in the window |

### Spectrum chunk payload

| Offset | Size | Field | Value |
|---:|---:|---|---|
| 0 | 2 | bin_start | first bin index in this chunk (`0, 256, ...`) |
| 2 | 2 | bin_count | bins in this chunk, `1..256` |
| 4 | 2 | total_bins | `fft_size / 2 + 1` |
| 6 | 2 | fft_size | `1024`, `2048` or `4096` |
| 8 | 2 | window | `0` Hann, `1` Blackman-Harris, `2` flat-top |
| 10 | 2 | avg | averaging count `1..64` |
| 12 | 4 | frame_seq | increments once per completed spectrum frame |
| 16 | `2 * bin_count` | mag_ch0 | CH0 magnitudes for bins `bin_start..bin_start+bin_count-1` |
| `16 + 2*bin_count` | `2 * bin_count` | mag_ch1 | CH1 magnitudes for the same bins |

Magnitude encoding:

```text
code = clamp(round((dBFS + 120) * 256), 0, 65535)
dBFS = code / 256 - 120
```

- `0 dBFS` corresponds to a full-scale sine of amplitude 2048 counts.
- Each channel's DC mean is removed before applying the window.
- FFT magnitudes are normalized by the window coherent gain (`sum(window)`,
  with 2× scaling for non-DC/Nyquist bins), then averaged exponentially in
  linear amplitude for `AVG` frames; encoded values reflect the average.
- Magnitudes floor at `-120 dBFS` (`code = 0`).
- A valid datagram must satisfy:
  `len(data) == 32 + payload_bytes`,
  `payload_bytes == 16 + 4 * bin_count`,
  `frames == total_bins`, `bin_count` in `1..256`,
  `bin_start + bin_count <= total_bins`, and a valid header CRC/shape.
- The host reassembles chunks per `frame_seq`; an incomplete frame (missing
  chunk, invalid CRC/length) is discarded and counted as a lost frame.

## Host tools

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
python -m stm32daq.gui.spectrum_app --board 192.168.1.60 --data-port 5002
```

`udp_receiver.py` validates raw v7 framing/CRC/rates for CH0/CH1 and can write
CSV; if the board reports proto=8 it sends `STOP` + `FORMAT RAW` first.
`spectrum_check.py` requires a raw spectrum board (`proto=7`, `FORMAT RAW`),
configures a PA4 5 kHz common tone unless `--no-setup`, validates the v7 stream
and estimates CH0/CH1 fractional sample lag by normalized cross-correlation. It
exits non-zero on invalid packets, sequence loss, low correlation or
|skew| > `--limit-us`.

`stm32daq.gui.spectrum_app` (or `daq spectrum`) uses the standard-library
`stm32daq.spectrum_client.SpectrumClient` to configure `FORMAT SPECTRUM`,
reassemble v8 chunks and display the dual-channel spectrum. Control-only CLI
commands are `daq info`, `daq status`, `daq config [--format --rate --fft
--window --avg --fps]`, `daq rate --hz` and `daq sig ...`; `daq spectrum` is
the only command that imports Qt.
