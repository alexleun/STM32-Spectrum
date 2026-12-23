/**
 * @file    spectrum.h
 * @brief   Dual-channel simultaneous-sampling acquisition for spectrum use.
 *
 * Spectrum acquisition uses ADC1 (master) + ADC2 (slave) in regular
 * simultaneous mode on A0 = PA3 (ADC_IN3, CH0) and A1 = PC0 (ADC_IN10, CH1),
 * triggered by TIM2 TRGO update (100 kSPS..1 MSPS). Circular DMA on ADC->CDR
 * fills a double-half buffer; each 32-bit CDR word is one frame pair (CH0 low
 * half, CH1 high half) which is little-endian interleaved (CH0, CH1) u16 in
 * memory. Blocks are 256 frames and are published through a bounded 64-block
 * SPSC ring (about 16 ms margin at 1 MSPS, 164 ms at 100 kSPS).
 */
#ifndef SPECTRUM_H
#define SPECTRUM_H

#include <stdbool.h>
#include <stdint.h>

#define SPEC_CHANNELS        2u
#define SPEC_BLOCK_FRAMES    256u
#define SPEC_BLOCK_SAMPLES   (SPEC_BLOCK_FRAMES * SPEC_CHANNELS)
#define SPEC_RING_BLOCKS     64u
#define SPEC_TRIGGER_HZ      100000u

/** Static description of one spectrum channel for host discovery. */
typedef struct
{
    const char *name;      /* "CH0", "CH1" */
    const char *unit;      /* "V" */
    uint16_t scale_uv;     /* nominal microvolts per count */
} SpectrumChannelDesc;

typedef struct
{
    uint16_t samples[SPEC_BLOCK_SAMPLES]; /* frame-major: CH0, CH1, ... */
    uint32_t timestamp_ms;
    uint32_t sequence;
    uint32_t sync_tick;                   /* last frame index of the block */
} SpecBlock;

typedef struct
{
    uint32_t produced;    /* accepted blocks since reset */
    uint32_t consumed;    /* blocks popped since reset */
    uint32_t dropped;     /* blocks discarded because the ring was full */
    uint32_t dma_errors;  /* ADC/DMA error callbacks since reset */
    uint32_t ring_used;   /* current queued blocks */
    uint32_t sequence;    /* next accepted block sequence */
} SpecStats;

/** Initialise spectrum state only; hardware is configured on start. */
void Spectrum_Init(void);

/** Configure ADC1+ADC2 dual simultaneous mode, TIM2 TRGO and circular DMA,
    then start the trigger. Returns false and records a fault on failure. */
bool Spectrum_Start(void);

/** Stop the trigger and dual DMA, leaving the shared ADC peripherals idle. */
void Spectrum_Stop(void);

bool Spectrum_PopBlock(SpecBlock *out);
void Spectrum_GetStats(SpecStats *out);
void Spectrum_ResetStats(void);

uint32_t Spectrum_GetRate(void);
bool Spectrum_SetRate(uint32_t hz);
const SpectrumChannelDesc *Spectrum_ChannelDescriptors(void);
uint32_t Spectrum_GetFrameTick(void);

/* Active acquisition shape (production: 2 channels, 256 frames/block). */
uint16_t Spectrum_GetChannels(void);
uint16_t Spectrum_GetBlockFrames(void);
uint16_t Spectrum_GetBlockPayloadBytes(void);
uint32_t Spectrum_GetAggregateRate(void);
uint32_t Spectrum_GetAdcClockHz(void);

#ifdef SPECTRUM_TRIAL_LIMITS
/* Opt-in trial firmware only (SPECTRUM_TRIAL_LIMITS=1). */
typedef enum
{
    SPEC_TRIAL_MODE_DUAL_SIMULT = 0,   /* 2 channels, ADC1+ADC2 simultaneous */
    SPEC_TRIAL_MODE_DUAL_INTERL,       /* 1 channel, ADC1+ADC2 interleaved */
    SPEC_TRIAL_MODE_TRIPLE_INTERL,     /* 1 channel, ADC1+2+3 interleaved */
    SPEC_TRIAL_MODE_TRIPLE_SIMULT,     /* 3 channels, ADC1+2+3 simultaneous */
} SpecTrialMode;

typedef struct
{
    uint32_t trigger_hz;       /* TIM2 trigger rate */
    uint32_t sample_rate_hz;   /* reported per-channel or mono aggregate rate */
    uint32_t aggregate_hz;     /* total samples/s across active channels */
    uint32_t adc_clock_hz;
    uint32_t sysclk_mhz;       /* 216 -> ADC 27 MHz, 144 -> ADC 36 MHz */
    uint16_t channels;
    uint16_t frames_per_block; /* header frames field */
    uint16_t payload_bytes;
    uint8_t  resolution_bits;  /* 12, 10 or 8 */
} SpectrumTrialInfo;

bool Spectrum_TrialSetMode(uint32_t mode);
uint32_t Spectrum_TrialGetMode(void);
const char *Spectrum_TrialModeName(void);
const char *Spectrum_TrialModeNameFor(uint32_t mode);

bool Spectrum_TrialSetResolution(uint16_t bits);
uint16_t Spectrum_TrialGetResolution(void);

bool Spectrum_TrialSetClockMhz(uint32_t mhz);
uint32_t Spectrum_TrialGetClockMhz(void);

void Spectrum_TrialGetInfo(SpectrumTrialInfo *out);
#endif

bool Spectrum_IsRunning(void);
bool Spectrum_HasFault(void);
const char *Spectrum_GetFaultReason(void);
void Spectrum_TestFault(const char *reason);

#endif /* SPECTRUM_H */
