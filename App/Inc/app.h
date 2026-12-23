/**
 * @file    app.h
 * @brief   Application entry points for STM32-Spectrum.
 */
#ifndef APP_H
#define APP_H

#include <stdbool.h>
#include <stdint.h>

#include "stm32f7xx_hal.h"
#include "spectrum.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Initialise spectrum acquisition, networking and the status UI. */
void App_Init(UART_HandleTypeDef *huart);

/** Run one non-blocking iteration. Call from the main loop. */
void App_Loop(void);

/** Most recent spectrum block, or NULL before the first block arrives. */
const SpecBlock *App_GetLastSpectrumBlock(void);

uint32_t App_GetRate(void);
bool App_SetRate(uint32_t hz);
uint32_t App_GetChannels(void);
const SpectrumChannelDesc *App_GetChannelDescriptors(void);
bool App_IsRunning(void);
bool App_HasFault(void);
const char *App_GetFaultReason(void);
void App_ResetStats(void);
void App_TestFault(const char *reason);

/** Test hook: stop draining spectrum blocks for the given duration. */
void App_TestStall(uint32_t ms);

/** Test hook: true while the acquisition drain is deliberately stalled. */
bool App_TestStalled(void);

#ifdef SPECTRUM_TRIAL_LIMITS
bool App_TrialSetMode(uint32_t mode);
uint32_t App_TrialGetMode(void);
const char *App_TrialModeName(void);
const char *App_TrialModeNameFor(uint32_t mode);
bool App_TrialSetResolution(uint16_t bits);
uint16_t App_TrialGetResolution(void);
bool App_TrialSetClockMhz(uint32_t mhz);
uint32_t App_TrialGetClockMhz(void);
void App_TrialGetInfo(SpectrumTrialInfo *out);
#endif

#ifdef __cplusplus
}
#endif

#endif /* APP_H */
