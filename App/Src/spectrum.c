/**
 * @file    spectrum.c
 * @brief   Dual-channel simultaneous ADC spectrum acquisition.
 *
 * Hardware path:
 *   CH0 = A0 = PA3 -> ADC1_IN3   (master)
 *   CH1 = A1 = PC0 -> ADC2_IN10  (slave)
 *   ADC1+ADC2 regular simultaneous mode, DMA access mode 2 (ADC->CDR)
 *   TIM2 update TRGO -> ADC1 external trigger (rising), 100 kSPS..1 MSPS
 *   DMA2 Stream 0 circular, 32-bit words, 2 x 256 words (two halves)
 *
 * Spectrum_Start() owns the runtime ADC/DMA/TIM2 configuration; the CubeMX
 * baseline still carries the inherited DAQ peripheral setup.
 *
 * When compiled with SPECTRUM_TRIAL_LIMITS=1, opt-in trial modes are enabled:
 * extended rates, 144/216 MHz clock profiles, 10/8-bit resolution and
 * ADC1+ADC2 / ADC1+ADC2+ADC3 interleaved or triple-simultaneous modes.
 */
#include "spectrum.h"

#include <string.h>

#include "main.h"

extern ADC_HandleTypeDef hadc1;
extern TIM_HandleTypeDef htim2;

#ifdef SPECTRUM_TRIAL_LIMITS
/* Implemented in Core/Src/main.c: switch SYSCLK/APB2 and re-time USART3. */
extern bool SystemClock_SetProfile(uint32_t mhz);
#endif

#define SPEC_ADC_CLOCK_MAX_HZ   36000000u
#define SPEC_SAMPLE_NORMAL      15u
#define SPEC_SAMPLE_FAST        3u
#define SPEC_TRIAL_DEFAULT_RATE 100000u

#ifndef SPECTRUM_TRIAL_LIMITS
#endif

_Static_assert(sizeof(((SpecBlock *)0)->samples) == SPEC_BLOCK_SAMPLES * sizeof(uint16_t),
               "SpecBlock payload must match the paired block size");
_Static_assert(SPEC_BLOCK_FRAMES * 2u * sizeof(uint16_t) == 1024u,
               "duplicate raw block must be 1024 bytes");

static ADC_HandleTypeDef s_hadc2;
#ifdef SPECTRUM_TRIAL_LIMITS
static ADC_HandleTypeDef s_hadc3;
#endif

static const SpectrumChannelDesc s_channel_desc[3] = {
    { "CH0", "V", 811u }, /* A0 = PA3 = ADC123_IN3  */
    { "CH1", "V", 811u }, /* A1 = PC0 = ADC123_IN10 */
    { "CH2", "V", 811u }, /* A9 = PC2 = ADC123_IN12 (trial 3-channel mode) */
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
static uint32_t s_rate_hz = SPEC_TRIGGER_HZ;      /* reported effective rate */
static uint32_t s_trigger_hz = SPEC_TRIGGER_HZ;   /* TIM2 trigger rate */
static uint32_t s_period_ticks = 0u;
static uint32_t s_sample_cycles = SPEC_SAMPLE_NORMAL;
static uint32_t s_adc_clock_hz = 27000000u;
static uint16_t s_active_channels = SPEC_CHANNELS;
static uint16_t s_block_frames = SPEC_BLOCK_FRAMES;
static uint16_t s_block_samples = SPEC_BLOCK_SAMPLES;
static uint32_t s_sync_step = SPEC_BLOCK_FRAMES;

#ifdef SPECTRUM_TRIAL_LIMITS
static uint32_t s_trial_mode = SPEC_TRIAL_MODE_DUAL_SIMULT;
static uint32_t s_trial_clock_mhz = 216u;
static uint16_t s_trial_resolution = 12u;

static uint32_t spec_trial_multiplier(void)
{
    switch (s_trial_mode)
    {
    case SPEC_TRIAL_MODE_DUAL_INTERL:   return 2u;
    case SPEC_TRIAL_MODE_TRIPLE_INTERL: return 3u;
    default:                            return 1u;
    }
}

static void spec_update_shape(void)
{
    switch (s_trial_mode)
    {
    case SPEC_TRIAL_MODE_DUAL_INTERL:
    case SPEC_TRIAL_MODE_TRIPLE_INTERL:
        s_active_channels = 1u;
        s_block_frames = 512u;
        break;
    case SPEC_TRIAL_MODE_TRIPLE_SIMULT:
        s_active_channels = 3u;
        s_block_frames = 168u; /* 3 channels x 168 frames = 504 samples */
        break;
    case SPEC_TRIAL_MODE_DUAL_SIMULT:
    default:
        s_active_channels = 2u;
        s_block_frames = SPEC_BLOCK_FRAMES;
        break;
    }
    s_block_samples = (uint16_t)(s_active_channels * s_block_frames);
    s_sync_step = (s_active_channels == 1u) ? (uint32_t)s_block_samples
                                             : (uint32_t)s_block_frames;
}
#endif

static const uint32_t s_rate_presets[] = { 100000u, 200000u, 500000u, 1000000u };
#ifndef SPECTRUM_TRIAL_LIMITS
#define SPEC_USE_PRESET_TABLE 1
#endif

static uint32_t spec_sample_cycles_for_rate(uint32_t rate_hz)
{
    return (rate_hz >= 1000000u) ? SPEC_SAMPLE_FAST : SPEC_SAMPLE_NORMAL;
}

static uint32_t spec_sample_enum(uint32_t cycles)
{
    return (cycles == SPEC_SAMPLE_FAST) ? ADC_SAMPLETIME_3CYCLES
                                        : ADC_SAMPLETIME_15CYCLES;
}

static uint32_t spec_resolution_cycles(void)
{
#ifdef SPECTRUM_TRIAL_LIMITS
    switch (s_trial_resolution)
    {
    case 10u: return 10u;
    case 8u:  return 8u;
    default:  return 12u;
    }
#else
    return 12u;
#endif
}

static uint32_t spec_resolution_enum(void)
{
#ifdef SPECTRUM_TRIAL_LIMITS
    switch (s_trial_resolution)
    {
    case 10u: return ADC_RESOLUTION_10B;
    case 8u:  return ADC_RESOLUTION_8B;
    default:  return ADC_RESOLUTION_12B;
    }
#else
    return ADC_RESOLUTION_12B;
#endif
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

#ifdef SPECTRUM_TRIAL_LIMITS
static uint32_t spec_adc_clock_hz(void)
{
    uint32_t divider = 2u;
    (void)spec_adc_prescaler(&divider);
    return HAL_RCC_GetPCLK2Freq() / divider;
}
#endif

static bool spec_rate_supported(uint32_t hz)
{
#ifndef SPEC_USE_PRESET_TABLE
    (void)s_rate_presets;
#endif
#ifdef SPECTRUM_TRIAL_LIMITS
    return (hz >= 10000u) && (hz <= 10000000u);
#else
    for (uint32_t i = 0u; i < (sizeof(s_rate_presets) / sizeof(s_rate_presets[0])); i++)
    {
        if (s_rate_presets[i] == hz)
        {
            return true;
        }
    }
    return false;
#endif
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

static bool spec_validate_rate(uint32_t rate_hz, uint32_t *period_out,
                               uint32_t *actual_rate_out, uint32_t *trigger_out)
{
    const uint32_t tim2_clock = spec_tim2_clock();
    uint32_t divider = 2u;
    uint32_t multiplier = 1u;
    uint32_t ticks;
    uint32_t actual_trigger;
    uint32_t actual_rate;

#ifdef SPECTRUM_TRIAL_LIMITS
    multiplier = spec_trial_multiplier();
#else
    (void)multiplier;
#endif

    if (!spec_rate_supported(rate_hz))
    {
        return false;
    }

#ifdef SPECTRUM_TRIAL_LIMITS
    {
        const uint32_t requested_trigger = rate_hz / multiplier;
        if (requested_trigger == 0u)
        {
            return false;
        }
        ticks = (tim2_clock + (requested_trigger / 2u)) / requested_trigger;
        if (ticks < 2u)
        {
            return false;
        }
        actual_trigger = tim2_clock / ticks;
        actual_rate = actual_trigger * multiplier;
    }
#else
    {
        const uint32_t ticks_floor = (rate_hz != 0u) ? (tim2_clock / rate_hz) : 0u;
        if (ticks_floor < 2u)
        {
            return false;
        }
        ticks = ticks_floor;
        actual_trigger = rate_hz;
        actual_rate = rate_hz;
    }
#endif

    (void)spec_adc_prescaler(&divider);
    const uint32_t adc_clock = HAL_RCC_GetPCLK2Freq() / divider;
    if (adc_clock > SPEC_ADC_CLOCK_MAX_HZ)
    {
        return false;
    }

    /* Conversion time must fit inside the trigger period at the ADC clock. */
    const uint32_t conv_cycles = spec_resolution_cycles() +
                                 spec_sample_cycles_for_rate(actual_rate);
    if ((uint64_t)conv_cycles * (uint64_t)actual_trigger > (uint64_t)adc_clock)
    {
        return false;
    }

    if (period_out != NULL)
    {
        *period_out = ticks - 1u;
    }
    if (actual_rate_out != NULL)
    {
        *actual_rate_out = actual_rate;
    }
    if (trigger_out != NULL)
    {
        *trigger_out = actual_trigger;
    }
    return true;
}

static bool spec_validate_clock(uint32_t *period_out)
{
    return spec_validate_rate(s_rate_hz, period_out, &s_rate_hz, &s_trigger_hz);
}

static void spec_cleanup_hw(void)
{
    (void)HAL_TIM_Base_Stop(&htim2);
    __HAL_TIM_DISABLE_IT(&htim2, TIM_IT_UPDATE);
    (void)HAL_ADCEx_MultiModeStop_DMA(&hadc1);
    __HAL_ADC_DISABLE(&s_hadc2);
    s_hadc2.State = HAL_ADC_STATE_RESET;
#ifdef SPECTRUM_TRIAL_LIMITS
    __HAL_ADC_DISABLE(&s_hadc3);
    s_hadc3.State = HAL_ADC_STATE_RESET;
    __HAL_RCC_ADC3_CLK_DISABLE();
#endif
    __HAL_RCC_ADC2_CLK_DISABLE();
    ADC->CCR &= ~(ADC_CCR_MULTI | ADC_CCR_DMA | ADC_CCR_DDS);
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
#ifdef SPECTRUM_TRIAL_LIMITS
    s_hadc3.Instance = ADC3;
    s_hadc3.State = HAL_ADC_STATE_RESET;
#ifdef SPECTRUM_HF_SINGLE
    s_trial_mode = SPEC_TRIAL_MODE_TRIPLE_INTERL;
    s_trial_clock_mhz = 216u;
    s_trial_resolution = 12u;
    spec_update_shape();
    s_adc_clock_hz = 27000000u;
    s_rate_hz = 5400000u;
    s_trigger_hz = 1800000u;
#else
    s_trial_mode = SPEC_TRIAL_MODE_DUAL_SIMULT;
    s_trial_clock_mhz = 216u;
    s_trial_resolution = 12u;
    spec_update_shape();
    s_adc_clock_hz = 27000000u;
    s_rate_hz = SPEC_TRIGGER_HZ;
    s_trigger_hz = SPEC_TRIGGER_HZ;
#endif
#endif
    s_running = false;
    s_fault = false;
    s_fault_reason = NULL;
#ifndef SPECTRUM_HF_SINGLE
    s_rate_hz = SPEC_TRIGGER_HZ;
    s_trigger_hz = SPEC_TRIGGER_HZ;
    s_active_channels = SPEC_CHANNELS;
    s_block_frames = SPEC_BLOCK_FRAMES;
    s_block_samples = SPEC_BLOCK_SAMPLES;
    s_sync_step = SPEC_BLOCK_FRAMES;
#endif
    spec_reset_ring();
}

static bool spec_config_adc(ADC_InitTypeDef *adc_init, ADC_ChannelConfTypeDef *ch,
                            ADC_HandleTypeDef *handle, ADC_TypeDef *adc_instance,
                            uint32_t channel, uint32_t sample_time,
                            bool master)
{
    handle->Instance = adc_instance;
    handle->Init = *adc_init;
    if (master)
    {
        handle->Init.ExternalTrigConv = ADC_EXTERNALTRIGCONV_T2_TRGO;
        handle->Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_RISING;
        handle->Init.DMAContinuousRequests = ENABLE;
    }
    else
    {
        handle->Init.ExternalTrigConv = ADC_SOFTWARE_START;
        handle->Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
        handle->Init.DMAContinuousRequests = DISABLE;
    }
    if (HAL_ADC_Init(handle) != HAL_OK)
    {
        return false;
    }
    ch->Channel = channel;
    ch->Rank = ADC_REGULAR_RANK_1;
    ch->SamplingTime = sample_time;
    return HAL_ADC_ConfigChannel(handle, ch) == HAL_OK;
}

bool Spectrum_Start(void)
{
    uint32_t period = 0u;

    s_running = false;
    s_fault = false;
    s_fault_reason = NULL;
    spec_reset_ring();

#ifdef SPECTRUM_TRIAL_LIMITS
    spec_update_shape();
#endif

    if (!spec_validate_clock(&period))
    {
        (void)spec_fail("SPEC clock");
        return false;
    }
    s_period_ticks = period;
    s_sample_cycles = spec_sample_cycles_for_rate(s_rate_hz);
    const uint32_t sample_time = spec_sample_enum(s_sample_cycles);

    __HAL_RCC_ADC2_CLK_ENABLE();
#ifdef SPECTRUM_TRIAL_LIMITS
    if ((s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_INTERL) ||
        (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_SIMULT))
    {
        __HAL_RCC_ADC3_CLK_ENABLE();
    }
    s_adc_clock_hz = spec_adc_clock_hz();
#endif

    uint32_t adc_divider = 2u;
    const uint32_t adc_prescaler = spec_adc_prescaler(&adc_divider);
    (void)adc_divider;

    ADC_InitTypeDef adc_init = {0};
    adc_init.ClockPrescaler = adc_prescaler;
    adc_init.Resolution = spec_resolution_enum();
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

    /* ADC1 master: CH0 = PA3 / IN3, TIM2 TRGO rising trigger. */
    if (!spec_config_adc(&adc_init, &ch, &hadc1, ADC1, ADC_CHANNEL_3,
                         sample_time, true))
    {
        (void)spec_fail("ADC1 init");
        spec_cleanup_hw();
        return false;
    }

    /* Slave ADC2 and optional ADC3 channel/mode configuration. */
#ifdef SPECTRUM_TRIAL_LIMITS
    uint32_t adc2_channel = ADC_CHANNEL_10; /* CH1 = PC0 / IN10 */
    uint32_t adc3_channel = ADC_CHANNEL_12; /* CH2 = PC2 / IN12 */
    if ((s_trial_mode == SPEC_TRIAL_MODE_DUAL_INTERL) ||
        (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_INTERL))
    {
        adc2_channel = ADC_CHANNEL_3; /* both ADCs sample PA3 / IN3 */
        adc3_channel = ADC_CHANNEL_3;
    }
    s_hadc2.Instance = ADC2;
    if (!spec_config_adc(&adc_init, &ch, &s_hadc2, ADC2, adc2_channel,
                         sample_time, false))
    {
        (void)spec_fail("ADC2 init");
        spec_cleanup_hw();
        return false;
    }
    if ((s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_INTERL) ||
        (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_SIMULT))
    {
        s_hadc3.Instance = ADC3;
        if (!spec_config_adc(&adc_init, &ch, &s_hadc3, ADC3, adc3_channel,
                             sample_time, false))
        {
            (void)spec_fail("ADC3 init");
            spec_cleanup_hw();
            return false;
        }
    }
#else
    s_hadc2.Instance = ADC2;
    if (!spec_config_adc(&adc_init, &ch, &s_hadc2, ADC2, ADC_CHANNEL_10,
                         sample_time, false))
    {
        (void)spec_fail("ADC2 init");
        spec_cleanup_hw();
        return false;
    }
#endif

    ADC_MultiModeTypeDef multi = {0};
#ifdef SPECTRUM_TRIAL_LIMITS
    switch (s_trial_mode)
    {
    case SPEC_TRIAL_MODE_DUAL_INTERL:
        multi.Mode = ADC_DUALMODE_INTERL;
        multi.DMAAccessMode = ADC_DMAACCESSMODE_2;
        break;
    case SPEC_TRIAL_MODE_TRIPLE_INTERL:
        multi.Mode = ADC_TRIPLEMODE_INTERL;
        multi.DMAAccessMode = ADC_DMAACCESSMODE_2;
        break;
    case SPEC_TRIAL_MODE_TRIPLE_SIMULT:
        multi.Mode = ADC_TRIPLEMODE_REGSIMULT;
        multi.DMAAccessMode = ADC_DMAACCESSMODE_1;
        break;
    case SPEC_TRIAL_MODE_DUAL_SIMULT:
    default:
        multi.Mode = ADC_DUALMODE_REGSIMULT;
        multi.DMAAccessMode = ADC_DMAACCESSMODE_2;
        break;
    }
#else
    multi.Mode = ADC_DUALMODE_REGSIMULT;
    multi.DMAAccessMode = ADC_DMAACCESSMODE_2;
#endif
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
    hdma->Init.Mode = DMA_CIRCULAR;
    hdma->Init.Priority = DMA_PRIORITY_HIGH;
    hdma->Init.FIFOMode = DMA_FIFOMODE_DISABLE;
#ifdef SPECTRUM_TRIAL_LIMITS
    if (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_SIMULT)
    {
        /* Triple regular simultaneous uses DMA mode 1: half-word one by one. */
        hdma->Init.PeriphDataAlignment = DMA_PDATAALIGN_HALFWORD;
        hdma->Init.MemDataAlignment = DMA_MDATAALIGN_HALFWORD;
    }
    else
#endif
    {
        hdma->Init.PeriphDataAlignment = DMA_PDATAALIGN_WORD;
        hdma->Init.MemDataAlignment = DMA_MDATAALIGN_WORD;
    }
    if (HAL_DMA_Init(hdma) != HAL_OK)
    {
        (void)spec_fail("ADC DMA init");
        spec_cleanup_hw();
        return false;
    }
    hadc1.DMA_Handle = hdma;
    hdma->Parent = &hadc1;

    /* Enable the slave(s) first; in multimode HAL does not SWSTART slaves. */
    if (HAL_ADC_Start(&s_hadc2) != HAL_OK)
    {
        (void)spec_fail("ADC2 start");
        spec_cleanup_hw();
        return false;
    }
#ifdef SPECTRUM_TRIAL_LIMITS
    if ((s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_INTERL) ||
        (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_SIMULT))
    {
        if (HAL_ADC_Start(&s_hadc3) != HAL_OK)
        {
            (void)spec_fail("ADC3 start");
            spec_cleanup_hw();
            return false;
        }
    }
#endif

    uint32_t dma_length;
#ifdef SPECTRUM_TRIAL_LIMITS
    if (s_trial_mode == SPEC_TRIAL_MODE_TRIPLE_SIMULT)
    {
        dma_length = 2u * (uint32_t)s_block_samples;
    }
    else
    {
        dma_length = 2u * SPEC_BLOCK_FRAMES;
    }
#else
    dma_length = 2u * SPEC_BLOCK_FRAMES;
#endif
    if (HAL_ADCEx_MultiModeStart_DMA(&hadc1, (uint32_t *)(void *)s_dma_buffer,
                                     dma_length) != HAL_OK)
    {
        (void)spec_fail("ADC multimode DMA start");
        spec_cleanup_hw();
        return false;
    }

    /* Configure TIM2 as a plain TRGO source, no update interrupt. */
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
    const uint32_t tick = s_frame_tick + (uint32_t)s_sync_step - 1u;

    const uint32_t head = s_head;
    const uint32_t next = (head + 1u) % SPEC_RING_BLOCKS;
    if (next == s_tail)
    {
        s_dropped++;
        return;
    }

    SpecBlock *block = &s_ring[head];
    memcpy(block->samples, src, (size_t)s_block_samples * sizeof(uint16_t));
    block->timestamp_ms = HAL_GetTick();
    block->sequence = s_produced;
    block->sync_tick = tick;

    __DMB();
    s_head = next;
    s_produced++;
    s_frame_tick += s_sync_step;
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
    if ((hadc->Instance == ADC1) || (hadc->Instance == ADC2) ||
        (hadc->Instance == ADC3))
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
    uint32_t actual_rate = hz;
    uint32_t actual_trigger = hz;

    if (!spec_validate_rate(hz, &period, &actual_rate, &actual_trigger))
    {
        return false;
    }

    if (s_sample_cycles != spec_sample_cycles_for_rate(actual_rate))
    {
        /* 1 MSPS uses 3-cycle sampling; reconfigure cleanly while idle. */
        Spectrum_Stop();
        s_rate_hz = actual_rate;
        s_trigger_hz = actual_trigger;
        s_period_ticks = period;
        return Spectrum_Start();
    }

    s_rate_hz = actual_rate;
    s_trigger_hz = actual_trigger;
    s_period_ticks = period;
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

uint16_t Spectrum_GetChannels(void)
{
    return s_active_channels;
}

uint16_t Spectrum_GetBlockFrames(void)
{
    return s_block_frames;
}

uint16_t Spectrum_GetBlockPayloadBytes(void)
{
    return (uint16_t)(s_block_samples * sizeof(uint16_t));
}

uint32_t Spectrum_GetAggregateRate(void)
{
    return s_rate_hz * (uint32_t)s_active_channels;
}

uint32_t Spectrum_GetAdcClockHz(void)
{
    return s_adc_clock_hz;
}

#ifdef SPECTRUM_TRIAL_LIMITS
static const char *spec_trial_mode_names[] = {
    "dual", "dual_interl", "triple_interl", "triple_simul"
};

const char *Spectrum_TrialModeNameFor(uint32_t mode)
{
    if (mode < (sizeof(spec_trial_mode_names) / sizeof(spec_trial_mode_names[0])))
    {
        return spec_trial_mode_names[mode];
    }
    return "?";
}

const char *Spectrum_TrialModeName(void)
{
    return Spectrum_TrialModeNameFor(s_trial_mode);
}

uint32_t Spectrum_TrialGetMode(void)
{
    return s_trial_mode;
}

static void spec_restore_default_if_needed(void)
{
    uint32_t p = 0u;
    uint32_t actual = s_rate_hz;
    uint32_t trig = s_trigger_hz;
    if (!spec_validate_rate(s_rate_hz, &p, &actual, &trig))
    {
        s_rate_hz = SPEC_TRIAL_DEFAULT_RATE;
        (void)spec_validate_rate(s_rate_hz, &p, &actual, &trig);
    }
    s_rate_hz = actual;
    s_trigger_hz = trig;
    s_period_ticks = p;
}

bool Spectrum_TrialSetMode(uint32_t mode)
{
    if (mode > SPEC_TRIAL_MODE_TRIPLE_SIMULT)
    {
        return false;
    }
    Spectrum_Stop();
    s_trial_mode = mode;
    spec_update_shape();
    spec_restore_default_if_needed();
    return Spectrum_Start();
}

uint16_t Spectrum_TrialGetResolution(void)
{
    return s_trial_resolution;
}

bool Spectrum_TrialSetResolution(uint16_t bits)
{
    if ((bits != 12u) && (bits != 10u) && (bits != 8u))
    {
        return false;
    }
    Spectrum_Stop();
    s_trial_resolution = bits;
    spec_restore_default_if_needed();
    return Spectrum_Start();
}

uint32_t Spectrum_TrialGetClockMhz(void)
{
    return s_trial_clock_mhz;
}

bool Spectrum_TrialSetClockMhz(uint32_t mhz)
{
    if ((mhz != 216u) && (mhz != 144u))
    {
        return false;
    }
    if (mhz == s_trial_clock_mhz)
    {
        return true;
    }
    Spectrum_Stop();
    if (!SystemClock_SetProfile(mhz))
    {
        (void)Spectrum_Start();
        return false;
    }
    s_trial_clock_mhz = mhz;
    s_adc_clock_hz = spec_adc_clock_hz();
    spec_restore_default_if_needed();
    return Spectrum_Start();
}

void Spectrum_TrialGetInfo(SpectrumTrialInfo *out)
{
    if (out == NULL)
    {
        return;
    }
    out->trigger_hz = s_trigger_hz;
    out->sample_rate_hz = s_rate_hz;
    out->aggregate_hz = Spectrum_GetAggregateRate();
    out->adc_clock_hz = s_adc_clock_hz;
    out->sysclk_mhz = s_trial_clock_mhz;
    out->channels = s_active_channels;
    out->frames_per_block = s_block_frames;
    out->payload_bytes = Spectrum_GetBlockPayloadBytes();
    out->resolution_bits = (uint8_t)s_trial_resolution;
}
#endif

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
