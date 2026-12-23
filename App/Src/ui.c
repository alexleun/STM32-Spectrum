/**
 * @file    ui.c
 * @brief   LED state machine, serial dashboard, and line-based CLI for
 *          STM32-Spectrum.
 */
#include "ui.h"

#include "app.h"
#include "main.h"
#include "net_udp.h"
#include "num_parse.h"
#include "sig_gen.h"
#include "spectrum_analysis.h"
#include "lan8742.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

/* PHY object owned by LWIP/Target/ethernetif.c (CubeMX-generated). */
extern lan8742_Object_t LAN8742;

static const char *ui_phy_link(void)
{
    switch (LAN8742_GetLinkState(&LAN8742))
    {
    case LAN8742_STATUS_100MBITS_FULLDUPLEX: return "100F";
    case LAN8742_STATUS_100MBITS_HALFDUPLEX: return "100H";
    case LAN8742_STATUS_10MBITS_FULLDUPLEX:  return "10F";
    case LAN8742_STATUS_10MBITS_HALFDUPLEX:  return "10H";
    case LAN8742_STATUS_LINK_DOWN:           return "DOWN";
    default:                                 return "?";
    }
}

#define RX_RING_SIZE        128u
#define CMD_MAX             64u
#define STATUS_MS           2000u
#define HEARTBEAT_MS        500u
#define ACQ_LED_MS          250u
#define LINK_LED_MS         500u
#define FAULT_LED_MS        100u
#define FAULT_REPORT_MS     1000u
#define BUTTON_SAMPLE_MS    5u
#define BUTTON_DEBOUNCE_MS  30u
#define LONG_PRESS_MS       2000u
#define SHORT_PRESS_MAX_MS  1000u
#define DEBUG_MAX_MS        3600000u

/* B1 is on PC13 (SB173 ON / SB180 OFF), active-high with external pull-down. */
#define UI_BTN_PC13_PORT    GPIOC
#define UI_BTN_PC13_PIN     GPIO_PIN_13

static UART_HandleTypeDef *s_uart;
static uint8_t s_rx_byte;
static volatile uint8_t s_rx_ring[RX_RING_SIZE];
static volatile uint16_t s_rx_head;
static volatile uint16_t s_rx_tail;

static char s_cmd[CMD_MAX];
static uint16_t s_cmd_len;

static bool s_dashboard;
static const char *s_external_fault;

static uint32_t s_last_status_ms;
static uint32_t s_last_fault_ms;
static uint32_t s_last_produced;
static uint32_t s_led1_ms;
static uint32_t s_led2_ms;
static uint32_t s_led3_ms;
static uint32_t s_fault_led_ms;

static uint32_t s_btn_sample_ms;
static uint32_t s_btn_change_ms;
static uint32_t s_btn_press_ms;
static bool s_btn_raw;
static bool s_btn_stable;
static bool s_btn_long_fired;
static uint32_t s_btn_press_count;

static void ui_leds_off(void)
{
    HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_RESET);
}

static bool ui_button_down(void)
{
    return (HAL_GPIO_ReadPin(UI_BTN_PC13_PORT, UI_BTN_PC13_PIN) == GPIO_PIN_SET);
}

static const char *ui_fault_reason(void)
{
    if (App_HasFault())
    {
        return App_GetFaultReason();
    }
    return s_external_fault;
}

static void ui_print_help(void)
{
    printf("\r\nCommands:\r\n");
    printf("  help                      this list\r\n");
    printf("  status                    detailed snapshot\r\n");
    printf("  stream start [ip] [port]  start UDP stream (default %s:%u)\r\n",
           NET_DEFAULT_IP, (unsigned)NET_DATA_PORT);
    printf("  stream stop               stop UDP stream\r\n");
    printf("  ui compact|dashboard      select display mode\r\n");
    printf("  rate [<hz>]               report or set rate (100000/200000/500000/1000000)\r\n");
    printf("  format [raw|spectrum]     report or set data format (v7 raw / v9 spectrum)\r\n");
    printf("  fft [1024|2048|4096]      report or set on-board FFT size\r\n");
    printf("  window [hann|blackmanharris|flattop]  report or set FFT window\r\n");
    printf("  avg [1-64]                report or set exponential averaging\r\n");
    printf("  fps [1-50]                report or set target spectrum update rate\r\n");
#ifdef SPECTRUM_TRIAL_LIMITS
    printf("  adcmode [dual|dual_interl|triple_interl|triple_simul]  trial ADC mode (idle)\r\n");
    printf("  clock [144|216]           trial SYSCLK profile MHz (idle)\r\n");
    printf("  res [12|10|8]             trial ADC resolution bits (idle)\r\n");
#endif
    printf("  reset                     reset visible counters\r\n");
    printf("  debug fault               inject acquisition fault (reset to recover)\r\n");
    printf("  debug stall <ms>          pause acquisition drain (ring overflow test)\r\n");
    printf("  debug txskip <ms>         simulate UDP TX backpressure\r\n");
    printf("  debug linkdown            simulate link down (control path stays up)\r\n");
    printf("  debug linkup              restore simulated link state\r\n");
    printf("  debug sig on|off          PA4 122.07 Hz triangle skew preset\r\n");
    printf("  sig [status]              signal generator state\r\n");
    printf("  sig on|off                enable or disable the PA4 output\r\n");
    printf("  sig wave <name>           sine, triangle, ramp, square, saw or dc\r\n");
    printf("  sig freq <hz>             frequency 1.000-31250.000 Hz\r\n");
    printf("  sig amp <counts>          peak amplitude 0-2047\r\n");
    printf("  sig offset <counts>       offset 0-4095\r\n");
    printf("  sig reset                 sine 1 kHz, output off\r\n");
}

static void ui_print_banner(void)
{
    NetStats n;
    Net_GetStats(&n);

    printf("\r\n============================================================\r\n");
    printf(" STM32-Spectrum  NUCLEO-F746ZG  STM32F746ZGTx\r\n");
    printf(" Clock 216 MHz | UART 115200 | IP %u.%u.%u.%u\r\n",
           n.board_ip[0], n.board_ip[1], n.board_ip[2], n.board_ip[3]);
    printf("  ACQ %lu Hz x %u ch (CH0=A0/PA3, CH1=A1/PC0) | UDP %u/%u\r\n",
           (unsigned long)App_GetRate(), (unsigned)App_GetChannels(),
           (unsigned)NET_CONTROL_PORT, (unsigned)NET_DATA_PORT);
    printf(" Blocks %u frames x %u ch | raw=v7 spectrum=v9 | PA4 tone on SIG\r\n",
           (unsigned)Spectrum_GetBlockFrames(), (unsigned)Spectrum_GetChannels());
#ifdef SPECTRUM_TRIAL_LIMITS
    {
        SpectrumTrialInfo ti;
        Spectrum_TrialGetInfo(&ti);
        printf(" TRIAL mode=%s sysclk=%lu MHz adc=%lu MHz res=%u bit agg=%lu Hz\r\n",
               Spectrum_TrialModeName(), (unsigned long)ti.sysclk_mhz,
               (unsigned long)(ti.adc_clock_hz / 1000000u),
               (unsigned)ti.resolution_bits, (unsigned long)ti.aggregate_hz);
    }
#endif
    printf(" LEDs: LD1 life  LD2 acquisition  LD3 link/stream\r\n");
    printf(" Type 'help' for commands.\r\n");
    printf("============================================================\r\n");

    if (!App_IsRunning())
    {
        printf("ACQ: not running (%s)\r\n",
               (ui_fault_reason() != NULL) ? ui_fault_reason() : "unknown");
    }
}

static void ui_print_detailed(void)
{
    SpecStats a;
    NetStats n;
    const SpecBlock *sb = App_GetLastSpectrumBlock();
    const uint32_t now = HAL_GetTick();

    Spectrum_GetStats(&a);
    Net_GetStats(&n);

    printf("\r\nuptime : %lu.%03lu s\r\n",
           (unsigned long)(now / 1000u), (unsigned long)(now % 1000u));
    printf("acq    : %s  blocks=%lu consumed=%lu dropped=%lu ring=%lu errors=%lu\r\n",
           App_IsRunning() ? "running" : "stopped",
           (unsigned long)a.produced, (unsigned long)a.consumed,
           (unsigned long)a.dropped, (unsigned long)a.ring_used,
           (unsigned long)a.dma_errors);
    printf("rate   : %lu Hz (CH0=A0/PA3, CH1=A1/PC0, channels=%u frames=%u)\r\n",
           (unsigned long)App_GetRate(), (unsigned)App_GetChannels(),
           (unsigned)Spectrum_GetBlockFrames());
#ifdef SPECTRUM_TRIAL_LIMITS
    {
        SpectrumTrialInfo ti;
        Spectrum_TrialGetInfo(&ti);
        printf("trial  : mode=%s sysclk=%lu MHz adc_clk=%lu Hz res=%u bit "
               "trigger=%lu Hz aggregate=%lu Hz payload=%u B\r\n",
               Spectrum_TrialModeName(), (unsigned long)ti.sysclk_mhz,
               (unsigned long)ti.adc_clock_hz, (unsigned)ti.resolution_bits,
               (unsigned long)ti.trigger_hz, (unsigned long)ti.aggregate_hz,
               (unsigned)ti.payload_bytes);
    }
#endif
    printf("analysis: format=%s fft=%u window=%s avg=%u fps=%u bins=%u\r\n",
           SpectrumAnalysis_FormatName(SpectrumAnalysis_Format()),
           (unsigned)SpectrumAnalysis_FftSize(),
           SpectrumAnalysis_WindowName(SpectrumAnalysis_Window()),
           (unsigned)SpectrumAnalysis_Avg(),
           (unsigned)SpectrumAnalysis_Fps(),
           (unsigned)SpectrumAnalysis_Bins());
    printf("net    : link=%s stream=%s tx=%lu skip=%lu test_skip=%lu "
           "pbuf_alloc_fail=%lu udp_send_fail=%lu link_unavailable=%lu "
           "dst=%u.%u.%u.%u:%u\r\n",
           n.link_up ? "up" : "down", n.streaming ? "on" : "off",
           (unsigned long)n.tx_packets, (unsigned long)n.skipped,
           (unsigned long)n.test_skip, (unsigned long)n.pbuf_alloc_fail,
           (unsigned long)n.udp_send_fail, (unsigned long)n.link_unavailable,
           n.dest_ip[0], n.dest_ip[1], n.dest_ip[2], n.dest_ip[3],
           (unsigned)n.dest_port);
    printf("button : presses=%lu PC13=%d\r\n",
           (unsigned long)s_btn_press_count,
           (HAL_GPIO_ReadPin(UI_BTN_PC13_PORT, UI_BTN_PC13_PIN) == GPIO_PIN_SET) ? 1 : 0);
    {
        char sig[96];
        (void)SigGen_Status(sig, sizeof(sig));
        printf("sig    : %s\r\n", sig + 4);
    }
    if (sb != NULL)
    {
        printf("last   : seq=%lu t=%lu ms tick=%lu CH0=%u CH1=%u\r\n",
               (unsigned long)sb->sequence, (unsigned long)sb->timestamp_ms,
               (unsigned long)sb->sync_tick,
               sb->samples[0], sb->samples[1]);
    }
    if (ui_fault_reason() != NULL)
    {
        printf("fault  : %s\r\n", ui_fault_reason());
    }
}

static void ui_print_status(void)
{
    SpecStats a;
    NetStats n;
    const SpecBlock *sb = App_GetLastSpectrumBlock();
    const uint32_t now = HAL_GetTick();
    const uint32_t dt = now - s_last_status_ms;
    char sig[48];

    Spectrum_GetStats(&a);
    Net_GetStats(&n);
    (void)SigGen_StatusShort(sig, sizeof(sig));

    const uint32_t frames = (a.produced - s_last_produced) *
                            (uint32_t)Spectrum_GetBlockFrames();
    const uint32_t rate = (dt != 0u) ? ((frames * 1000u) / dt) : 0u;
    const unsigned ch0 = (sb != NULL) ? sb->samples[0] : 0u;
    const unsigned ch1 = (sb != NULL) ? sb->samples[1] : 0u;

    if (s_dashboard)
    {
        printf("\033[2J\033[H");
        printf("STM32-Spectrum  NUCLEO-F746ZG            uptime %lu.%03lu s\r\n",
               (unsigned long)(now / 1000u), (unsigned long)(now % 1000u));
        printf("------------------------------------------------------------\r\n");
        printf("SPEC  %6lu Hz   %u ch   blocks %lu   drops %lu   errors %lu\r\n",
               (unsigned long)rate, (unsigned)App_GetChannels(),
               (unsigned long)a.produced, (unsigned long)a.dropped,
               (unsigned long)a.dma_errors);
        printf("NET   %-4s      %u.%u.%u.%u   stream %-3s  tx %lu   skip %lu\r\n",
               n.link_up ? "UP" : "DOWN",
               n.board_ip[0], n.board_ip[1], n.board_ip[2], n.board_ip[3],
               n.streaming ? "ON" : "OFF",
               (unsigned long)n.tx_packets, (unsigned long)n.skipped);
        printf("LEDs  LD1 life   LD2 acquisition   LD3 link/stream\r\n");
        printf("      CH0 %u  CH1 %u   %s\r\n", ch0, ch1, sig);
        printf("> \r\n");
    }
    else
    {
        printf("[%5lu.%03lu] SPEC %6luHz blk=%lu drop=%lu err=%lu | "
               "NET %s stream=%s tx=%lu skip=%lu | CH0=%u CH1=%u phy=%s | %s\r\n",
               (unsigned long)(now / 1000u), (unsigned long)(now % 1000u),
               (unsigned long)rate, (unsigned long)a.produced,
               (unsigned long)a.dropped, (unsigned long)a.dma_errors,
               n.link_up ? "up" : "down", n.streaming ? "on" : "off",
               (unsigned long)n.tx_packets, (unsigned long)n.skipped,
               ch0, ch1, ui_phy_link(), sig);
    }

    s_last_status_ms = now;
    s_last_produced = a.produced;
}

static void ui_toggle_mode(void)
{
    s_dashboard = !s_dashboard;
    if (!s_dashboard)
    {
        printf("\r\n");
    }
    printf("UI mode: %s\r\n", s_dashboard ? "dashboard" : "compact");
}

static void ui_execute_command(void)
{
    s_cmd[s_cmd_len] = '\0';

    char *cmd = s_cmd;
    while ((*cmd == ' ') || (*cmd == '\t'))
    {
        cmd++;
    }

    if (cmd[0] == '\0')
    {
        return;
    }

    if (strcasecmp(cmd, "help") == 0)
    {
        ui_print_help();
    }
    else if (strcasecmp(cmd, "status") == 0)
    {
        ui_print_detailed();
    }
    else if (strcasecmp(cmd, "rate") == 0)
    {
        printf("OK rate %lu Hz\r\n", (unsigned long)App_GetRate());
    }
    else if (strncasecmp(cmd, "rate ", 5u) == 0)
    {
        char *save = NULL;
        char *arg = strtok_r(cmd + 5, " \t", &save);
        char *extra = strtok_r(NULL, " \t", &save);
        uint32_t hz = 0u;

        if (Net_IsStreaming())
        {
            printf("ERR rate busy (stop the stream first)\r\n");
        }
        else if ((arg == NULL) || (extra != NULL) || !Num_ParseU32(arg, &hz) ||
                 !App_SetRate(hz))
        {
#ifdef SPECTRUM_TRIAL_LIMITS
            printf("ERR rate not valid for active clock/mode/resolution\r\n");
#else
            printf("ERR rate expects 100000, 200000, 500000 or 1000000\r\n");
#endif
        }
        else
        {
            printf("OK rate %lu Hz\r\n", (unsigned long)App_GetRate());
        }
    }
    else if (strcasecmp(cmd, "reset") == 0)
    {
        App_ResetStats();
        Net_ResetStats();
        s_last_produced = 0u;
        s_last_status_ms = HAL_GetTick();
        printf("OK reset\r\n");
    }
    else if ((strcasecmp(cmd, "format") == 0) ||
             (strncasecmp(cmd, "format ", 7u) == 0))
    {
        const char *arg = (cmd[6] == '\0') ? NULL : (cmd + 7);
        while ((arg != NULL) && ((*arg == ' ') || (*arg == '\t')))
        {
            arg++;
        }

        if ((arg == NULL) || (*arg == '\0'))
        {
            printf("OK format %s\r\n",
                   SpectrumAnalysis_FormatName(SpectrumAnalysis_Format()));
        }
        else if (Net_IsStreaming())
        {
            printf("ERR format busy (stop the stream first)\r\n");
        }
        else if (strcasecmp(arg, "raw") == 0)
        {
            (void)SpectrumAnalysis_SetFormat(SA_FORMAT_RAW);
            printf("OK format raw\r\n");
        }
        else if (strcasecmp(arg, "spectrum") == 0)
        {
#ifdef SPECTRUM_TRIAL_LIMITS
            if (App_GetChannels() > 2u)
            {
                printf("ERR format spectrum is not available in triple_simul mode\r\n");
                return;
            }
#endif
            (void)SpectrumAnalysis_SetFormat(SA_FORMAT_SPECTRUM);
            printf("OK format spectrum\r\n");
        }
        else
        {
            printf("ERR format expects raw or spectrum\r\n");
        }
    }
    else if ((strcasecmp(cmd, "fft") == 0) ||
             (strncasecmp(cmd, "fft ", 4u) == 0))
    {
        const char *arg = (cmd[3] == '\0') ? NULL : (cmd + 4);
        while ((arg != NULL) && ((*arg == ' ') || (*arg == '\t')))
        {
            arg++;
        }
        uint32_t value = 0u;

        if ((arg == NULL) || (*arg == '\0'))
        {
            printf("OK fft %u\r\n", (unsigned)SpectrumAnalysis_FftSize());
        }
        else if (Net_IsStreaming())
        {
            printf("ERR fft busy (stop the stream first)\r\n");
        }
        else if (!Num_ParseU32(arg, &value) ||
                 ((value != 1024u) && (value != 2048u) && (value != 4096u)))
        {
            printf("ERR fft expects 1024, 2048 or 4096\r\n");
        }
        else
        {
            (void)SpectrumAnalysis_SetFftSize((uint16_t)value);
            printf("OK fft %u\r\n", (unsigned)value);
        }
    }
    else if ((strcasecmp(cmd, "window") == 0) ||
             (strncasecmp(cmd, "window ", 7u) == 0))
    {
        const char *arg = (cmd[6] == '\0') ? NULL : (cmd + 7);
        while ((arg != NULL) && ((*arg == ' ') || (*arg == '\t')))
        {
            arg++;
        }

        if ((arg == NULL) || (*arg == '\0'))
        {
            printf("OK window %s\r\n",
                   SpectrumAnalysis_WindowName(SpectrumAnalysis_Window()));
        }
        else if (Net_IsStreaming())
        {
            printf("ERR window busy (stop the stream first)\r\n");
        }
        else if ((strcasecmp(arg, "hann") == 0))
        {
            (void)SpectrumAnalysis_SetWindow(SA_WINDOW_HANN);
            printf("OK window hann\r\n");
        }
        else if ((strcasecmp(arg, "blackmanharris") == 0) ||
                 (strcasecmp(arg, "blackman-harris") == 0) ||
                 (strcasecmp(arg, "bh") == 0))
        {
            (void)SpectrumAnalysis_SetWindow(SA_WINDOW_BLACKMAN_HARRIS);
            printf("OK window blackmanharris\r\n");
        }
        else if ((strcasecmp(arg, "flattop") == 0) ||
                 (strcasecmp(arg, "flat-top") == 0))
        {
            (void)SpectrumAnalysis_SetWindow(SA_WINDOW_FLAT_TOP);
            printf("OK window flattop\r\n");
        }
        else
        {
            printf("ERR window expects hann, blackmanharris or flattop\r\n");
        }
    }
    else if ((strcasecmp(cmd, "avg") == 0) ||
             (strncasecmp(cmd, "avg ", 4u) == 0))
    {
        const char *arg = (cmd[3] == '\0') ? NULL : (cmd + 4);
        while ((arg != NULL) && ((*arg == ' ') || (*arg == '\t')))
        {
            arg++;
        }
        uint32_t value = 0u;

        if ((arg == NULL) || (*arg == '\0'))
        {
            printf("OK avg %u\r\n", (unsigned)SpectrumAnalysis_Avg());
        }
        else if (Net_IsStreaming())
        {
            printf("ERR avg busy (stop the stream first)\r\n");
        }
        else if (!Num_ParseU32(arg, &value) || (value < 1u) || (value > 64u))
        {
            printf("ERR avg expects 1-64\r\n");
        }
        else
        {
            (void)SpectrumAnalysis_SetAvg((uint16_t)value);
            printf("OK avg %u\r\n", (unsigned)value);
        }
    }
    else if ((strcasecmp(cmd, "fps") == 0) ||
             (strncasecmp(cmd, "fps ", 4u) == 0))
    {
        const char *arg = (cmd[3] == '\0') ? NULL : (cmd + 4);
        while ((arg != NULL) && ((*arg == ' ') || (*arg == '\t')))
        {
            arg++;
        }
        uint32_t value = 0u;

        if ((arg == NULL) || (*arg == '\0'))
        {
            printf("OK fps %u\r\n", (unsigned)SpectrumAnalysis_Fps());
        }
        else if (Net_IsStreaming())
        {
            printf("ERR fps busy (stop the stream first)\r\n");
        }
        else if (!Num_ParseU32(arg, &value) || (value < 1u) || (value > 50u))
        {
            printf("ERR fps expects 1-50\r\n");
        }
        else
        {
            (void)SpectrumAnalysis_SetFps((uint16_t)value);
            printf("OK fps %u\r\n", (unsigned)value);
        }
    }
    else if (strncasecmp(cmd, "ui ", 3u) == 0)
    {
        const char *mode = cmd + 3;
        if (strcasecmp(mode, "compact") == 0)
        {
            s_dashboard = false;
            printf("OK ui compact\r\n");
        }
        else if (strcasecmp(mode, "dashboard") == 0)
        {
            s_dashboard = true;
            printf("OK ui dashboard\r\n");
        }
        else
        {
            printf("ERR ui expects compact or dashboard\r\n");
        }
    }
#ifdef SPECTRUM_TRIAL_LIMITS
    else if ((strcasecmp(cmd, "adcmode") == 0) ||
             (strncasecmp(cmd, "adcmode ", 8u) == 0))
    {
        if (strcasecmp(cmd, "adcmode") == 0)
        {
            printf("OK adcmode %s\r\n", App_TrialModeName());
        }
        else
        {
            const char *arg = cmd + 8;
            while ((*arg == ' ') || (*arg == '\t')) arg++;
            uint32_t mode = 0xFFFFFFFFu;
            if (strcasecmp(arg, "dual") == 0) mode = SPEC_TRIAL_MODE_DUAL_SIMULT;
            else if (strcasecmp(arg, "dual_interl") == 0) mode = SPEC_TRIAL_MODE_DUAL_INTERL;
            else if (strcasecmp(arg, "triple_interl") == 0) mode = SPEC_TRIAL_MODE_TRIPLE_INTERL;
            else if (strcasecmp(arg, "triple_simul") == 0) mode = SPEC_TRIAL_MODE_TRIPLE_SIMULT;

            if (mode == 0xFFFFFFFFu)
            {
                printf("ERR adcmode expects dual, dual_interl, triple_interl or triple_simul\r\n");
            }
            else if (Net_IsStreaming())
            {
                printf("ERR adcmode busy (stop the stream first)\r\n");
            }
            else if (!App_TrialSetMode(mode))
            {
                printf("ERR adcmode apply failed\r\n");
            }
            else
            {
                printf("OK adcmode %s\r\n", App_TrialModeName());
            }
        }
    }
    else if ((strcasecmp(cmd, "clock") == 0) ||
             (strncasecmp(cmd, "clock ", 6u) == 0))
    {
        if (strcasecmp(cmd, "clock") == 0)
        {
            printf("OK clock %lu\r\n", (unsigned long)App_TrialGetClockMhz());
        }
        else
        {
            const char *arg = cmd + 6;
            while ((*arg == ' ') || (*arg == '\t')) arg++;
            uint32_t mhz = 0u;
            if (!Num_ParseU32(arg, &mhz) || ((mhz != 144u) && (mhz != 216u)))
            {
                printf("ERR clock expects 144 or 216\r\n");
            }
            else if (Net_IsStreaming())
            {
                printf("ERR clock busy (stop the stream first)\r\n");
            }
            else if (!App_TrialSetClockMhz(mhz))
            {
                printf("ERR clock apply failed\r\n");
            }
            else
            {
                printf("OK clock %lu\r\n", (unsigned long)App_TrialGetClockMhz());
            }
        }
    }
    else if ((strcasecmp(cmd, "res") == 0) ||
             (strncasecmp(cmd, "res ", 4u) == 0))
    {
        if (strcasecmp(cmd, "res") == 0)
        {
            printf("OK res %u\r\n", (unsigned)App_TrialGetResolution());
        }
        else
        {
            const char *arg = cmd + 4;
            while ((*arg == ' ') || (*arg == '\t')) arg++;
            uint32_t bits = 0u;
            if (!Num_ParseU32(arg, &bits) ||
                ((bits != 12u) && (bits != 10u) && (bits != 8u)))
            {
                printf("ERR res expects 12, 10 or 8\r\n");
            }
            else if (Net_IsStreaming())
            {
                printf("ERR res busy (stop the stream first)\r\n");
            }
            else if (!App_TrialSetResolution((uint16_t)bits))
            {
                printf("ERR res apply failed\r\n");
            }
            else
            {
                printf("OK res %u\r\n", (unsigned)App_TrialGetResolution());
            }
        }
    }
#endif
    else if (strncasecmp(cmd, "stream ", 7u) == 0)
    {
        char *save = NULL;
        char *sub = strtok_r(cmd + 7, " \t", &save);
        if ((sub != NULL) && (strcasecmp(sub, "start") == 0))
        {
            char *ip = strtok_r(NULL, " \t", &save);
            char *port = strtok_r(NULL, " \t", &save);
            char *extra = strtok_r(NULL, " \t", &save);
            uint32_t port_value = NET_DATA_PORT;
            bool port_ok = (extra == NULL);

            if (port_ok && (port != NULL) &&
                (!Num_ParseU32(port, &port_value) ||
                 (port_value < 1024u) || (port_value > 65535u)))
            {
                port_ok = false;
            }

            if (!port_ok)
            {
                printf("ERR stream start port 1024-65535\r\n");
            }
            else if (Net_Start(ip, (uint16_t)port_value))
            {
                printf("OK stream -> %s:%u\r\n",
                       (ip != NULL) ? ip : NET_DEFAULT_IP, (unsigned)port_value);
            }
            else
            {
                printf("ERR stream start failed (link down or bad IP)\r\n");
            }
        }
        else if ((sub != NULL) && (strcasecmp(sub, "stop") == 0))
        {
            Net_Stop();
            printf("OK stream stopped\r\n");
        }
        else
        {
            printf("ERR stream expects start or stop\r\n");
        }
    }
    else if ((strcasecmp(cmd, "sig") == 0) ||
             (strncasecmp(cmd, "sig ", 4u) == 0))
    {
        char reply[160];
        (void)SigGen_Execute((cmd[3] == '\0') ? "" : (cmd + 4),
                             reply, sizeof(reply));
        printf("%s\r\n", reply);
    }
    else if (strncasecmp(cmd, "debug ", 6u) == 0)
    {
        char *save = NULL;
        char *sub = strtok_r(cmd + 6, " \t", &save);

        if ((sub != NULL) && (strcasecmp(sub, "fault") == 0))
        {
            App_TestFault("TEST fault");
            printf("OK debug fault injected; reset the board to recover\r\n");
        }
        else if ((sub != NULL) &&
                 ((strcasecmp(sub, "stall") == 0) || (strcasecmp(sub, "txskip") == 0)))
        {
            char *arg = strtok_r(NULL, " \t", &save);
            char *extra = strtok_r(NULL, " \t", &save);
            uint32_t ms = 1000u;
            bool valid = (extra == NULL);

            if (valid && (arg != NULL) &&
                (!Num_ParseU32(arg, &ms) || (ms > DEBUG_MAX_MS)))
            {
                valid = false;
            }

            if (!valid)
            {
                printf("ERR debug stall/txskip expects 0-%lu ms\r\n",
                       (unsigned long)DEBUG_MAX_MS);
            }
            else if (strcasecmp(sub, "stall") == 0)
            {
                App_TestStall(ms);
                printf("OK debug stall %lu ms\r\n", (unsigned long)ms);
            }
            else
            {
                Net_TestSkip(ms);
                printf("OK debug txskip %lu ms\r\n", (unsigned long)ms);
            }
        }
        else if ((sub != NULL) && (strcasecmp(sub, "linkdown") == 0))
        {
            Net_TestLinkDown(true);
            printf("OK debug linkdown (simulated)\r\n");
        }
        else if ((sub != NULL) && (strcasecmp(sub, "linkup") == 0))
        {
            Net_TestLinkDown(false);
            printf("OK debug linkup\r\n");
        }
        else if ((sub != NULL) && (strcasecmp(sub, "sig") == 0))
        {
            char *arg = strtok_r(NULL, " \t", &save);

            if ((arg != NULL) && (strcasecmp(arg, "on") == 0))
            {
                SigGen_SkewPreset();
                if (SigGen_Start())
                {
                    printf("OK sig on (triangle 122.07 Hz, 1 count/us)\r\n");
                }
                else
                {
                    printf("ERR sig start failed\r\n");
                }
            }
            else if ((arg != NULL) && (strcasecmp(arg, "off") == 0))
            {
                SigGen_Stop();
                printf("OK sig off\r\n");
            }
            else
            {
                printf("ERR debug sig expects on or off\r\n");
            }
        }
        else
        {
            printf("ERR debug expects fault, stall <ms>, txskip <ms>, linkdown, "
                   "linkup, or sig on|off\r\n");
        }
    }
    else
    {
        printf("ERR unknown command. Type 'help'.\r\n");
    }
}

static void ui_process_rx(void)
{
    while (s_rx_tail != s_rx_head)
    {
        const uint8_t c = s_rx_ring[s_rx_tail];
        s_rx_tail = (uint16_t)((s_rx_tail + 1u) % RX_RING_SIZE);

        if ((c == '\r') || (c == '\n'))
        {
            printf("\r\n");
            ui_execute_command();
            s_cmd_len = 0u;
        }
        else if ((c == 8u) || (c == 127u))
        {
            if (s_cmd_len > 0u)
            {
                s_cmd_len--;
                printf("\b \b");
            }
        }
        else if (isprint((int)c) && (s_cmd_len < (CMD_MAX - 1u)))
        {
            s_cmd[s_cmd_len++] = (char)c;
            printf("%c", c);
        }
    }
}

static void ui_process_button(uint32_t now)
{
    if ((uint32_t)(now - s_btn_sample_ms) < BUTTON_SAMPLE_MS)
    {
        return;
    }
    s_btn_sample_ms = now;

    const bool raw = !ui_button_down();
    if (raw != s_btn_raw)
    {
        s_btn_raw = raw;
        s_btn_change_ms = now;
    }

    if (((uint32_t)(now - s_btn_change_ms) >= BUTTON_DEBOUNCE_MS) &&
        (s_btn_stable != s_btn_raw))
    {
        s_btn_stable = s_btn_raw;
        if (!s_btn_stable)
        {
            s_btn_press_ms = now;
            s_btn_long_fired = false;
            s_btn_press_count++;
        }
        else
        {
            const uint32_t held = now - s_btn_press_ms;
            if (!s_btn_long_fired && (held < SHORT_PRESS_MAX_MS))
            {
                ui_toggle_mode();
            }
            s_btn_long_fired = false;
        }
    }

    if (!s_btn_stable && !s_btn_long_fired &&
        ((uint32_t)(now - s_btn_press_ms) >= LONG_PRESS_MS))
    {
        s_btn_long_fired = true;
        ui_print_help();
    }
}

static void ui_process_leds(uint32_t now)
{
    const char *fault = ui_fault_reason();

    if (fault != NULL)
    {
        if ((uint32_t)(now - s_fault_led_ms) >= FAULT_LED_MS)
        {
            s_fault_led_ms = now;
            const GPIO_PinState state =
                (HAL_GPIO_ReadPin(LD1_GPIO_Port, LD1_Pin) == GPIO_PIN_SET)
                    ? GPIO_PIN_RESET : GPIO_PIN_SET;
            HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, state);
            HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, state);
            HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, state);
        }
        return;
    }

    if ((uint32_t)(now - s_led1_ms) >= HEARTBEAT_MS)
    {
        s_led1_ms = now;
        HAL_GPIO_TogglePin(LD1_GPIO_Port, LD1_Pin);
    }

    if (App_IsRunning())
    {
        if ((uint32_t)(now - s_led2_ms) >= ACQ_LED_MS)
        {
            s_led2_ms = now;
            HAL_GPIO_TogglePin(LD2_GPIO_Port, LD2_Pin);
        }
    }
    else
    {
        HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
    }

    if (!Net_IsLinkUp())
    {
        HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_RESET);
    }
    else if (Net_IsStreaming())
    {
        HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_SET);
    }
    else if ((uint32_t)(now - s_led3_ms) >= LINK_LED_MS)
    {
        s_led3_ms = now;
        HAL_GPIO_TogglePin(LD3_GPIO_Port, LD3_Pin);
    }
}

void UI_Init(UART_HandleTypeDef *huart)
{
    GPIO_InitTypeDef gpio = {0};

    s_uart = huart;
    s_rx_head = 0u;
    s_rx_tail = 0u;
    s_cmd_len = 0u;
    s_dashboard = false;
    s_external_fault = NULL;

    ui_leds_off();

    /* B1 is active-high on PC13 with external pull-down; no internal pull. */
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_NOPULL;
    gpio.Pin = UI_BTN_PC13_PIN;
    HAL_GPIO_Init(UI_BTN_PC13_PORT, &gpio);

    s_btn_raw = !ui_button_down();
    s_btn_stable = s_btn_raw;

    const uint32_t now = HAL_GetTick();
    s_last_status_ms = now;
    s_last_produced = 0u;
    s_last_fault_ms = now;
    s_led1_ms = now;
    s_led2_ms = now;
    s_led3_ms = now;
    s_fault_led_ms = now;
    s_btn_sample_ms = now;
    s_btn_change_ms = now;
    s_btn_press_count = 0u;

    (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);

    HAL_NVIC_SetPriority(USART3_IRQn, 6u, 0u);
    HAL_NVIC_EnableIRQ(USART3_IRQn);

    ui_print_banner();
}

void UI_Loop(void)
{
    const uint32_t now = HAL_GetTick();

    ui_process_rx();
    ui_process_button(now);
    ui_process_leds(now);

    const char *fault = ui_fault_reason();
    if (fault != NULL)
    {
        if ((uint32_t)(now - s_last_fault_ms) >= FAULT_REPORT_MS)
        {
            s_last_fault_ms = now;
            printf("FAULT: %s\r\n", fault);
        }
        return;
    }

    if ((uint32_t)(now - s_last_status_ms) >= STATUS_MS)
    {
        ui_print_status();
    }
}

void UI_SetFault(const char *reason)
{
    s_external_fault = reason;
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart == s_uart)
    {
        const uint16_t next = (uint16_t)((s_rx_head + 1u) % RX_RING_SIZE);
        if (next != s_rx_tail)
        {
            s_rx_ring[s_rx_head] = s_rx_byte;
            s_rx_head = next;
        }
        (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);
    }
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
    if (huart == s_uart)
    {
        (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);
    }
}

/* CubeMX does not generate this handler because USART3 RX interrupt was not
   enabled in the .ioc; the UI owns the interrupt-driven console. */
void USART3_IRQHandler(void)
{
    if (s_uart != NULL)
    {
        HAL_UART_IRQHandler(s_uart);
    }
}
