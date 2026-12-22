# NUCLEO-F746ZG pin usage (STM32-Spectrum)

## Analog inputs / spectrum channels

| Function | Pin | ADC channel | Notes |
|---|---|---|---|
| CH0 | PA3 (A0) | ADC1_IN3 / ADC2_IN3 | 15-cycle sample (3-cycle at 1 MSPS); ADC1 master |
| CH1 | PC0 (A1) | ADC1_IN10 / ADC2_IN10 | 15-cycle sample (3-cycle at 1 MSPS); ADC2 slave |
| PA4 test out | PA4 | DAC1_OUT1 | signal generator, off by default |

Other shared ADC1/ADC2 header pins (available for later re-assignment):
A2/PC3 (IN13), A6/PA5 (IN5), A7/PA6 (IN6), A8/PB1 (IN9), A9/PC2 (IN12).
Avoid PA7: it is `RMII_CRS_DV` and wiring it breaks Ethernet receive.

For common-tone simultaneous-sampling checks, jumper **PA4 to A0 and A1**
(short leads, common ground).

## On-board functions

| Function | Pin | Notes |
|---|---|---|
| LD1 green | PB0 | active high, 1 Hz heartbeat |
| LD2 blue | PB7 | active high, acquisition activity (~2 Hz) |
| LD3 red | PB14 | active high, link/stream indicator |
| B1 user button | PC13 | active-high, no internal pull (external pull-down) |
| ST-LINK VCP TX/RX | PD8/PD9 | USART3 115200 8N1 |
| SWDIO/SWCLK | PA13/PA14 | debug |
| HSE | PH0/PH1 | 8 MHz bypass from ST-LINK MCO |

## Ethernet (RMII, LAN8742A, PHY address 0)

| Signal | Pin |
|---|---|
| REF_CLK | PA1 |
| MDIO / MDC | PA2 / PC1 |
| CRS_DV | PA7 |
| RXD0 / RXD1 | PC4 / PC5 |
| TX_EN | PG11 |
| TXD0 / TXD1 | PG13 / PB13 |

## Clock tree

- **Clock tree:** HSE 8 MHz bypass -> PLL M=4, N=216, P=2, Q=9
- **SYSCLK** 216 MHz, AHB 216 MHz, APB1 54 MHz (timer 108 MHz), APB2 108 MHz
- **ADC clock** PCLK2/4 = 27 MHz; voltage scale 1, overdrive, flash 7 WS

## Unused inherited pin configuration

`DAQBoard.ioc` still configures GPIOE (`DIO0-DIO15`) as inputs with pull-down
and PA0/PF14 EXTI inputs from the inherited baseline. The spectrum firmware does
not use them and does not sample/control them.
