/**
 * @file    spectrum_analysis.h
 * @brief   On-board FFT spectrum analysis for the dual-channel acquisition.
 *
 * Raw mode streams the 256-frame paired blocks as protocol v7. Spectrum mode
 * accumulates simultaneous CH0/CH1 windows, applies a selectable window
 * (Hann / Blackman-Harris / flat-top), removes DC, runs a radix-2 float FFT,
 * normalizes to dBFS, applies exponential linear-amplitude averaging, computes
 * instantaneous CH1-CH0 phase and publishes a SpectrumFrame for chunked
 * protocol v9 transmission.
 */
#ifndef SPECTRUM_ANALYSIS_H
#define SPECTRUM_ANALYSIS_H

#include <stdbool.h>
#include <stdint.h>

#include "spectrum.h"

#define SA_FFT_MAX       4096u
#define SA_BINS_MAX      (SA_FFT_MAX / 2u + 1u)
#define SA_CHUNK_BINS    256u
#define SA_PHASE_CHUNK_BINS 192u

typedef enum
{
    SA_FORMAT_RAW = 0,
    SA_FORMAT_SPECTRUM = 1,
} SaFormat;

typedef enum
{
    SA_WINDOW_HANN = 0,
    SA_WINDOW_BLACKMAN_HARRIS = 1,
    SA_WINDOW_FLAT_TOP = 2,
} SaWindow;

typedef struct
{
    uint32_t frame_seq;
    uint32_t timestamp_ms;
    uint32_t sync_tick;
    uint32_t rate_hz;
    uint16_t fft_size;
    uint16_t bins;
    uint8_t  window;
    uint8_t  avg;
    uint16_t reserved;
    uint16_t mag[SPEC_CHANNELS][SA_BINS_MAX]; /* (dBFS + 120) * 256 */
    int16_t  phase[SA_BINS_MAX];              /* CH1-CH0 phase, 0.01 deg */
} SpectrumFrame;

void SpectrumAnalysis_Init(void);
void SpectrumAnalysis_ResetStream(void);

SaFormat SpectrumAnalysis_Format(void);
const char *SpectrumAnalysis_FormatName(SaFormat fmt);
bool SpectrumAnalysis_SetFormat(SaFormat fmt);

uint16_t SpectrumAnalysis_FftSize(void);
bool SpectrumAnalysis_SetFftSize(uint16_t size);
uint16_t SpectrumAnalysis_Bins(void);

SaWindow SpectrumAnalysis_Window(void);
const char *SpectrumAnalysis_WindowName(SaWindow window);
bool SpectrumAnalysis_SetWindow(SaWindow window);

uint16_t SpectrumAnalysis_Avg(void);
bool SpectrumAnalysis_SetAvg(uint16_t avg);
uint16_t SpectrumAnalysis_Fps(void);
bool SpectrumAnalysis_SetFps(uint16_t fps);

void SpectrumAnalysis_FeedBlock(const SpecBlock *block);
void SpectrumAnalysis_Service(void);
bool SpectrumAnalysis_FrameReady(void);
const SpectrumFrame *SpectrumAnalysis_GetFrame(void);
void SpectrumAnalysis_ClearFrame(void);

#endif /* SPECTRUM_ANALYSIS_H */
