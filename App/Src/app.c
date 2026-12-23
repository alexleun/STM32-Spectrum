/**
 * @file    app.c
 * @brief   Application orchestration for STM32-Spectrum.
 *
 * main.c (CubeMX) initialises clocks, GPIO, USART3 and LwIP. This file starts
 * the dual-channel spectrum acquisition, UDP service and status UI, then runs
 * the cooperative main loop.
 */
#include "app.h"

#include "lwip.h"
#include "main.h"
#include "net_udp.h"
#include "sig_gen.h"
#include "spectrum_analysis.h"
#include "ui.h"

#include <stdio.h>

#ifdef SPECTRUM_TRIAL_LIMITS
#define APP_DRAIN_MAX 64u
#else
#define APP_DRAIN_MAX 16u
#endif

static UART_HandleTypeDef *s_uart;
static SpecBlock s_last_spec;
static bool s_have_spec;
static uint32_t s_test_stall_until;

/* newlib retarget: printf() -> _write() -> __io_putchar() */
int __io_putchar(int ch)
{
    if (s_uart == NULL)
    {
        return ch;
    }

    uint8_t byte = (uint8_t)ch;
    (void)HAL_UART_Transmit(s_uart, &byte, 1u, 20u);
    return ch;
}

void App_Init(UART_HandleTypeDef *huart)
{
    s_uart = huart;

    /* Unbuffered stdout so log lines appear immediately on the VCP. */
    (void)setvbuf(stdout, NULL, _IONBF, 0);

    Spectrum_Init();
    SpectrumAnalysis_Init();
    const bool acq_ok = Spectrum_Start();

    const bool net_ok = Net_Init();

    UI_Init(huart);

    /* UI_Init() clears the external-fault slot, so report a network-init
       failure after it. */
    if (!net_ok)
    {
        UI_SetFault("NET init");
    }

    if (!SigGen_Init())
    {
        printf("SIG init failed\r\n");
    }

    if (!acq_ok || App_HasFault())
    {
        printf("ACQ FAULT: %s\r\n",
               (App_GetFaultReason() != NULL) ? App_GetFaultReason() : "unknown");
    }
}

void App_Loop(void)
{
    /* Poll LwIP: receive control packets, run timers, check the PHY link. */
    MX_LWIP_Process();

    /* Drain up to 16 blocks per pass. Raw mode streams each block as v7;
       spectrum mode feeds both channels into the on-board analyzer and sends
       completed spectrum frames as chunked v9 packets. */
    if (!App_TestStalled())
    {
        const bool spectrum_fmt =
            (SpectrumAnalysis_Format() == SA_FORMAT_SPECTRUM);
        for (uint32_t n = 0u; n < APP_DRAIN_MAX; n++)
        {
            if (!Spectrum_PopBlock(&s_last_spec))
            {
                break;
            }
            if (spectrum_fmt)
            {
                if (Net_IsStreaming())
                {
                    SpectrumAnalysis_FeedBlock(&s_last_spec);
                }
            }
            else
            {
                s_have_spec = true;
                Net_SendBlock(&s_last_spec);
            }
        }
        if (spectrum_fmt)
        {
            if (Net_IsStreaming())
            {
                /* Advance the incremental analyzer one bounded slice per pass,
                   then emit a completed spectrum frame (all v8 chunks). */
                SpectrumAnalysis_Service();
                const SpectrumFrame *frame = SpectrumAnalysis_GetFrame();
                if (frame != NULL)
                {
                    Net_SendSpectrumFrame(frame);
                    SpectrumAnalysis_ClearFrame();
                }
            }
            else
            {
                SpectrumAnalysis_ResetStream();
            }
        }
    }

    if (App_HasFault())
    {
        SigGen_Stop();
    }

    UI_Loop();
}

const SpecBlock *App_GetLastSpectrumBlock(void)
{
    return s_have_spec ? &s_last_spec : NULL;
}

uint32_t App_GetRate(void)
{
    return Spectrum_GetRate();
}

bool App_SetRate(uint32_t hz)
{
    const bool ok = Spectrum_SetRate(hz);
    if (ok)
    {
        SpectrumAnalysis_ResetStream();
    }
    return ok;
}

uint32_t App_GetChannels(void)
{
    return Spectrum_GetChannels();
}

const SpectrumChannelDesc *App_GetChannelDescriptors(void)
{
    return Spectrum_ChannelDescriptors();
}

bool App_IsRunning(void)
{
    return Spectrum_IsRunning();
}

bool App_HasFault(void)
{
    return Spectrum_HasFault();
}

const char *App_GetFaultReason(void)
{
    return Spectrum_GetFaultReason();
}

void App_ResetStats(void)
{
    Spectrum_ResetStats();
}

void App_TestFault(const char *reason)
{
    Spectrum_TestFault(reason);
}

void App_TestStall(uint32_t ms)
{
    s_test_stall_until = HAL_GetTick() + ms;
}

bool App_TestStalled(void)
{
    return (int32_t)(HAL_GetTick() - s_test_stall_until) < 0;
}

#ifdef SPECTRUM_TRIAL_LIMITS
static bool app_trial_idle(void)
{
    return !Net_IsStreaming();
}

bool App_TrialSetMode(uint32_t mode)
{
    if (!app_trial_idle())
    {
        return false;
    }
    const bool ok = Spectrum_TrialSetMode(mode);
    if (ok)
    {
        (void)SpectrumAnalysis_SetFormat(SA_FORMAT_RAW);
        SpectrumAnalysis_ResetStream();
    }
    return ok;
}

uint32_t App_TrialGetMode(void)
{
    return Spectrum_TrialGetMode();
}

const char *App_TrialModeName(void)
{
    return Spectrum_TrialModeName();
}

const char *App_TrialModeNameFor(uint32_t mode)
{
    return Spectrum_TrialModeNameFor(mode);
}

bool App_TrialSetResolution(uint16_t bits)
{
    if (!app_trial_idle())
    {
        return false;
    }
    const bool ok = Spectrum_TrialSetResolution(bits);
    if (ok)
    {
        SpectrumAnalysis_ResetStream();
    }
    return ok;
}

uint16_t App_TrialGetResolution(void)
{
    return Spectrum_TrialGetResolution();
}

bool App_TrialSetClockMhz(uint32_t mhz)
{
    if (!app_trial_idle())
    {
        return false;
    }
    const bool sig_was_running = SigGen_IsRunning();
    SigGen_Stop();
    const bool ok = Spectrum_TrialSetClockMhz(mhz);
    if (ok)
    {
        SpectrumAnalysis_ResetStream();
        if (sig_was_running)
        {
            (void)SigGen_Start();
        }
    }
    return ok;
}

uint32_t App_TrialGetClockMhz(void)
{
    return Spectrum_TrialGetClockMhz();
}

void App_TrialGetInfo(SpectrumTrialInfo *out)
{
    Spectrum_TrialGetInfo(out);
}
#endif
