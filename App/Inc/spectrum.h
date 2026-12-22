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

bool Spectrum_IsRunning(void);
bool Spectrum_HasFault(void);
const char *Spectrum_GetFaultReason(void);
void Spectrum_TestFault(const char *reason);

#endif /* SPECTRUM_H */
