/**
 * @file    spectrum.c
 * @brief   Dual-channel simultaneous ADC spectrum acquisition.
 *
 * Hardware path:
 *   CH0 = A0 = PA3 -> ADC1_IN3   (master)
 *   CH1 = A1 = PC0 -> ADC2_IN10  (slave)
 *   ADC1+ADC2 regular simultaneous mode, DMA access mode 2 (ADC->CDR)
 *   TIM2 update TRGO -> ADC1 external trigger (rising), 100 kSPS
 *   DMA2 Stream 0 circular, 32-bit words, 2 x 256 words (two halves)
 *
 * The CubeMX baseline owns ADC1 for DAQ mode. Spectrum mode reconfigures
 * ADC1/ADC2/DMA2 Stream 0 at mode-switch time; acq.c snapshots and restores
 * the generated DAQ configuration when returning to DAQ mode.
 */
#include "spectrum.h"

#include <string.h>

#include "main.h"

extern ADC_HandleTypeDef hadc1;
extern TIM_HandleTypeDef htim2;

#define SPEC_ADC_CLOCK_MAX_HZ   36000000u
#define SPEC_SAMPLE_NORMAL      15u
#define SPEC_SAMPLE_FAST        3u

_Static_assert(sizeof(((SpecBlock *)0)->samples) == SPEC_BLOCK_SAMPLES * sizeof(uint16_t),
               "SpecBlock payload must match the paired block size");
_Static_assert(SPEC_BLOCK_FRAMES * 2u * sizeof(uint16_t) == 1024u,
               "spectrum payload must be 1024 bytes");

static ADC_HandleTypeDef s_hadc2;

static const SpectrumChannelDesc s_channel_desc[SPEC_CHANNELS] = {
    { "CH0", "V", 811u }, /* A0 = PA3 = ADC1_IN3  */
    { "CH1", "V", 811u }, /* A1 = PC0 = ADC2_IN10 */
};

/* DMA target: two halves, each 256 32-bit CDR words = one 1024-byte block. */
static uint32_t s_dma_buffer[2][SPEC_BLOCK_FRAMES] __attribute__((aligned(32)));

/* Bounded drop-newest SPSC ring between DMA callbacks and the main loop. */
static SpecBlock s_ring[SPEC_RING_BLOCKS];
static volatile uint32_t s_head;
static volatile uint32_t s_tail;
static volatile uint32_t s_produced;
static volatile uint32_t s_consumed;
static volatile uint32_t s_dropped;
static volatile uint32_t s_dma_errors;
static volatile uint32_t s_frame_tick;

static uint32_t s_base_produced;
static uint32_t s_base_consumed;
static uint32_t s_base_dropped;
static uint32_t s_base_errors;

static bool s_running;
static bool s_fault;
static const char *volatile s_fault_reason;
static uint32_t s_rate_hz = SPEC_TRIGGER_HZ;
static uint32_t s_sample_cycles = SPEC_SAMPLE_NORMAL;

static const uint32_t s_rate_presets[] = { 100000u, 200000u, 500000u, 1000000u };

static uint32_t spec_sample_cycles_for_rate(uint32_t rate_hz)
{
    return (rate_hz >= 1000000u) ? SPEC_SAMPLE_FAST : SPEC_SAMPLE_NORMAL;
}

static uint32_t spec_sample_enum(uint32_t cycles)
{
    return (cycles == SPEC_SAMPLE_FAST) ? ADC_SAMPLETIME_3CYCLES
                                        : ADC_SAMPLETIME_15CYCLES;
}

/* Pick the fastest ADC prescaler that keeps the ADC clock <= 36 MHz. */
static uint32_t spec_adc_prescaler(uint32_t *divider_out)
{
    const uint32_t pclk2 = HAL_RCC_GetPCLK2Freq();
    static const uint32_t dividers[] = { 2u, 4u, 6u, 8u };
    static const uint32_t prescalers[] = {
        ADC_CLOCK_SYNC_PCLK_DIV2, ADC_CLOCK_SYNC_PCLK_DIV4,
        ADC_CLOCK_SYNC_PCLK_DIV6, ADC_CLOCK_SYNC_PCLK_DIV8
    };

    for (uint32_t i = 0u; i < 4u; i++)
    {
        if ((pclk2 / dividers[i]) <= SPEC_ADC_CLOCK_MAX_HZ)
        {
            *divider_out = dividers[i];
            return prescalers[i];
        }
    }
    *divider_out = 8u;
    return ADC_CLOCK_SYNC_PCLK_DIV8;
}

static bool spec_rate_supported(uint32_t hz)
{
    for (uint32_t i = 0u; i < (sizeof(s_rate_presets) / sizeof(s_rate_presets[0])); i++)
    {
        if (s_rate_presets[i] == hz)
        {
            return true;
        }
    }
    return false;
}

static void spec_reset_ring(void)
{
    s_head = 0u;
    s_tail = 0u;
    s_produced = 0u;
    s_consumed = 0u;
    s_dropped = 0u;
    s_dma_errors = 0u;
    s_frame_tick = 0u;
    s_base_produced = 0u;
    s_base_consumed = 0u;
    s_base_dropped = 0u;
    s_base_errors = 0u;
}

static uint32_t spec_tim2_clock(void)
{
    const uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
    return ((RCC->CFGR & RCC_CFGR_PPRE1) == RCC_CFGR_PPRE1_DIV1) ? pclk1
                                                                  : (pclk1 * 2u);
}

static bool spec_validate_rate(uint32_t rate_hz, uint32_t *period_out)
{
    const uint32_t tim2_clock = spec_tim2_clock();
    const uint32_t ticks = (rate_hz != 0u) ? (tim2_clock / rate_hz) : 0u;
    uint32_t divider = 2u;

    if ((!spec_rate_supported(rate_hz)) || (ticks < 2u))
    {
        return false;
    }

    (void)spec_adc_prescaler(&divider);
    const uint32_t adc_clock = HAL_RCC_GetPCLK2Freq() / divider;
    if (adc_clock > SPEC_ADC_CLOCK_MAX_HZ)
    {
        return false;
    }

    /* Conversion time must fit inside the trigger period at the ADC clock. */
    const uint32_t conv_cycles = 12u + spec_sample_cycles_for_rate(rate_hz);
    const uint64_t conv_ns = ((uint64_t)conv_cycles * 1000000000ull) / adc_clock;
    const uint64_t period_ns = ((uint64_t)ticks * 1000000000ull) / tim2_clock;
    if (conv_ns >= period_ns)
    {
        return false;
    }

    *period_out = ticks - 1u;
    return true;
}

static bool spec_validate_clock(uint32_t *period_out)
{
    return spec_validate_rate(s_rate_hz, period_out);
}

static void spec_cleanup_hw(void)
{
    (void)HAL_TIM_Base_Stop(&htim2);
    __HAL_TIM_DISABLE_IT(&htim2, TIM_IT_UPDATE);
    (void)HAL_ADCEx_MultiModeStop_DMA(&hadc1);
    __HAL_ADC_DISABLE(&s_hadc2);
    s_hadc2.State = HAL_ADC_STATE_RESET;
    ADC->CCR &= ~(ADC_CCR_MULTI | ADC_CCR_DMA | ADC_CCR_DDS);
    __HAL_RCC_ADC2_CLK_DISABLE();
}

static bool spec_fail(const char *reason)
{
    s_fault = true;
    s_fault_reason = reason;
    s_running = false;
    return false;
}

void Spectrum_Init(void)
{
    s_hadc2.Instance = ADC2;
    s_hadc2.State = HAL_ADC_STATE_RESET;
    s_running = false;
    s_fault = false;
    s_fault_reason = NULL;
    s_rate_hz = SPEC_TRIGGER_HZ;
    spec_reset_ring();
}

bool Spectrum_Start(void)
{
    uint32_t period = 0u;

    s_running = false;
    s_fault = false;
    s_fault_reason = NULL;
    spec_reset_ring();

    if (!spec_validate_clock(&period))
    {
        (void)spec_fail("SPEC clock");
        return false;
    }

    s_sample_cycles = spec_sample_cycles_for_rate(s_rate_hz);
    const uint32_t sample_time = spec_sample_enum(s_sample_cycles);

    __HAL_RCC_ADC2_CLK_ENABLE();

    uint32_t adc_divider = 2u;
    const uint32_t adc_prescaler = spec_adc_prescaler(&adc_divider);
    (void)adc_divider;

    ADC_InitTypeDef adc_init = {0};
    adc_init.ClockPrescaler = adc_prescaler;
    adc_init.Resolution = ADC_RESOLUTION_12B;
    adc_init.ScanConvMode = ADC_SCAN_DISABLE;
    adc_init.ContinuousConvMode = DISABLE;
    adc_init.DiscontinuousConvMode = DISABLE;
    adc_init.NbrOfDiscConversion = 0u;
    adc_init.ExternalTrigConv = ADC_SOFTWARE_START;
    adc_init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
    adc_init.DataAlign = ADC_DATAALIGN_RIGHT;
    adc_init.NbrOfConversion = 1u;
    adc_init.DMAContinuousRequests = DISABLE;
    adc_init.EOCSelection = ADC_EOC_SEQ_CONV;

    ADC_ChannelConfTypeDef ch = {0};

    /* ADC2 slave: one rank on PC0 / IN10, software trigger in multimode. */
    s_hadc2.Init = adc_init;
    s_hadc2.Instance = ADC2;
    if (HAL_ADC_Init(&s_hadc2) != HAL_OK)
    {
        (void)spec_fail("ADC2 init");
        spec_cleanup_hw();
        return false;
    }
    ch.Channel = ADC_CHANNEL_10;
    ch.Rank = ADC_REGULAR_RANK_1;
    ch.SamplingTime = sample_time;
    if (HAL_ADC_ConfigChannel(&s_hadc2, &ch) != HAL_OK)
    {
        (void)spec_fail("ADC2 channel");
        spec_cleanup_hw();
        return false;
    }

    /* ADC1 master: one rank on PA3 / IN3, TIM2 TRGO rising trigger. */
    adc_init.ExternalTrigConv = ADC_EXTERNALTRIGCONV_T2_TRGO;
    adc_init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_RISING;
    adc_init.DMAContinuousRequests = ENABLE;
    hadc1.Init = adc_init;
    if (HAL_ADC_Init(&hadc1) != HAL_OK)
    {
        (void)spec_fail("ADC1 init");
        spec_cleanup_hw();
        return false;
    }
    ch.Channel = ADC_CHANNEL_3;
    ch.Rank = ADC_REGULAR_RANK_1;
    ch.SamplingTime = sample_time;
    if (HAL_ADC_ConfigChannel(&hadc1, &ch) != HAL_OK)
    {
        (void)spec_fail("ADC1 channel");
        spec_cleanup_hw();
        return false;
    }

    ADC_MultiModeTypeDef multi = {0};
    multi.Mode = ADC_DUALMODE_REGSIMULT;
    multi.DMAAccessMode = ADC_DMAACCESSMODE_2;
    multi.TwoSamplingDelay = ADC_TWOSAMPLINGDELAY_5CYCLES;
    if (HAL_ADCEx_MultiModeConfigChannel(&hadc1, &multi) != HAL_OK)
    {
        (void)spec_fail("ADC multimode");
        spec_cleanup_hw();
        return false;
    }

    DMA_HandleTypeDef *hdma = hadc1.DMA_Handle;
    if (hdma == NULL)
    {
        (void)spec_fail("ADC DMA");
        spec_cleanup_hw();
        return false;
    }
    hdma->Instance = DMA2_Stream0;
    hdma->Init.Channel = DMA_CHANNEL_0;
    hdma->Init.Direction = DMA_PERIPH_TO_MEMORY;
    hdma->Init.PeriphInc = DMA_PINC_DISABLE;
    hdma->Init.MemInc = DMA_MINC_ENABLE;
    hdma->Init.PeriphDataAlignment = DMA_PDATAALIGN_WORD;
    hdma->Init.MemDataAlignment = DMA_MDATAALIGN_WORD;
    hdma->Init.Mode = DMA_CIRCULAR;
    hdma->Init.Priority = DMA_PRIORITY_HIGH;
    hdma->Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    if (HAL_DMA_Init(hdma) != HAL_OK)
    {
        (void)spec_fail("ADC DMA init");
        spec_cleanup_hw();
        return false;
    }
    hadc1.DMA_Handle = hdma;
    hdma->Parent = &hadc1;

    /* Enable the slave first; in multimode HAL does not SWSTART ADC2. */
    if (HAL_ADC_Start(&s_hadc2) != HAL_OK)
    {
        (void)spec_fail("ADC2 start");
        spec_cleanup_hw();
        return false;
    }

    if (HAL_ADCEx_MultiModeStart_DMA(&hadc1, (uint32_t *)(void *)s_dma_buffer,
                                     2u * SPEC_BLOCK_FRAMES) != HAL_OK)
    {
        (void)spec_fail("ADC multimode DMA start");
        spec_cleanup_hw();
        return false;
    }

    /* Configure TIM2 as a plain 100 kHz TRGO source, no update interrupt. */
    (void)HAL_TIM_Base_Stop_IT(&htim2);
    htim2.Init.Prescaler = 0u;
    htim2.Init.Period = period;
    __HAL_TIM_SET_PRESCALER(&htim2, 0u);
    __HAL_TIM_SET_AUTORELOAD(&htim2, period);
    __HAL_TIM_SET_COUNTER(&htim2, 0u);

    TIM_MasterConfigTypeDef master = {0};
    master.MasterOutputTrigger = TIM_TRGO_UPDATE;
    master.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
    if (HAL_TIMEx_MasterConfigSynchronization(&htim2, &master) != HAL_OK)
    {
        (void)spec_fail("TIM2 TRGO");
        spec_cleanup_hw();
        return false;
    }
    __HAL_TIM_CLEAR_FLAG(&htim2, TIM_FLAG_UPDATE);

    s_running = true;
    if (HAL_TIM_Base_Start(&htim2) != HAL_OK)
    {
        (void)spec_fail("TIM2 start");
        spec_cleanup_hw();
        return false;
    }

    return true;
}

void Spectrum_Stop(void)
{
    s_running = false;
    spec_cleanup_hw();
}

static void spec_publish_half(uint32_t half)
{
    if (!s_running || s_fault)
    {
        return;
    }

    const uint16_t *src = (const uint16_t *)(const void *)s_dma_buffer[half & 1u];
    const uint32_t tick = s_frame_tick + SPEC_BLOCK_FRAMES - 1u;
    s_frame_tick += SPEC_BLOCK_FRAMES;

    const uint32_t head = s_head;
    const uint32_t next = (head + 1u) % SPEC_RING_BLOCKS;
    if (next == s_tail)
    {
        s_dropped++;
        return;
    }

    SpecBlock *block = &s_ring[head];
    memcpy(block->samples, src, sizeof(block->samples));
    block->timestamp_ms = HAL_GetTick();
    block->sequence = s_produced;
    block->sync_tick = tick;

    __DMB();
    s_head = next;
    s_produced++;
}

/* ---- HAL callbacks (DMA multi-mode uses the master ADC1 handle) --------- */

void HAL_ADC_ConvHalfCpltCallback(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1)
    {
        spec_publish_half(0u);
    }
}

void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1)
    {
        spec_publish_half(1u);
    }
}

void HAL_ADC_ErrorCallback(ADC_HandleTypeDef *hadc)
{
    if ((hadc->Instance == ADC1) || (hadc->Instance == ADC2))
    {
        if (s_running && !s_fault)
        {
            s_dma_errors++;
        }
    }
}

bool Spectrum_PopBlock(SpecBlock *out)
{
    if (out == NULL)
    {
        return false;
    }

    __DMB();
    const uint32_t tail = s_tail;
    if (tail == s_head)
    {
        return false;
    }

    memcpy(out, &s_ring[tail], sizeof(*out));
    __DMB();
    s_tail = (tail + 1u) % SPEC_RING_BLOCKS;
    s_consumed++;
    return true;
}

void Spectrum_GetStats(SpecStats *out)
{
    if (out == NULL)
    {
        return;
    }
    __DMB();
    out->produced = s_produced - s_base_produced;
    out->consumed = s_consumed - s_base_consumed;
    out->dropped = s_dropped - s_base_dropped;
    out->dma_errors = s_dma_errors - s_base_errors;
    out->ring_used = (s_head + SPEC_RING_BLOCKS - s_tail) % SPEC_RING_BLOCKS;
    out->sequence = s_produced;
}

void Spectrum_ResetStats(void)
{
    const uint32_t primask = __get_PRIMASK();
    __disable_irq();
    s_base_produced = s_produced;
    s_base_consumed = s_consumed;
    s_base_dropped = s_dropped;
    s_base_errors = s_dma_errors;
    if (primask == 0u)
    {
        __enable_irq();
    }
}

uint32_t Spectrum_GetRate(void)
{
    return s_rate_hz;
}

bool Spectrum_SetRate(uint32_t hz)
{
    uint32_t period = 0u;

    if (!spec_validate_rate(hz, &period))
    {
        return false;
    }

    if (s_sample_cycles != spec_sample_cycles_for_rate(hz))
    {
        /* 1 MSPS uses 3-cycle sampling; reconfigure cleanly while idle. */
        Spectrum_Stop();
        s_rate_hz = hz;
        return Spectrum_Start();
    }

    s_rate_hz = hz;
    if (s_running && !s_fault)
    {
        /* Apply immediately; reset the 32-bit counter so the new (shorter)
           period cannot wait for a wrap before the next trigger. */
        htim2.Init.Period = period;
        __HAL_TIM_SET_AUTORELOAD(&htim2, period);
        __HAL_TIM_SET_COUNTER(&htim2, 0u);
        __HAL_TIM_CLEAR_FLAG(&htim2, TIM_FLAG_UPDATE);
    }
    return true;
}

const SpectrumChannelDesc *Spectrum_ChannelDescriptors(void)
{
    return s_channel_desc;
}

uint32_t Spectrum_GetFrameTick(void)
{
    return s_frame_tick;
}

bool Spectrum_IsRunning(void)
{
    return s_running && !s_fault;
}

bool Spectrum_HasFault(void)
{
    return s_fault;
}

const char *Spectrum_GetFaultReason(void)
{
    return s_fault_reason;
}

void Spectrum_TestFault(const char *reason)
{
    s_fault = true;
    s_fault_reason = (reason != NULL) ? reason : "TEST fault";
    s_running = false;
    spec_cleanup_hw();
}
