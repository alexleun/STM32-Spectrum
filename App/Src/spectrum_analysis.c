/**
 * @file    spectrum_analysis.c
 * @brief   On-board windowed FFT analysis and dBFS encoding.
 *
 * The FFT, magnitude conversion and dB encoding are advanced incrementally by
 * SpectrumAnalysis_Service() from App_Loop(). Each call does a bounded slice
 * (one radix-2 FFT stage for one channel, or a small block of magnitude bins)
 * so the 1 MSPS 64-block ring keeps draining while the analyzer is busy.
 */
#include "spectrum_analysis.h"

#include <math.h>
#include <string.h>

#include "main.h"

#define SA_PI 3.14159265358979323846f
#define SA_DB_FLOOR (-120.0f)
#define SA_DB_SCALE 256.0f
#define SA_FULL_SCALE_COUNTS 2048.0f
#define SA_MAG_CHUNK 128u

typedef enum
{
    SA_JOB_IDLE = 0,
    SA_JOB_PREP,
    SA_JOB_FFT,
    SA_JOB_MAG,
    SA_JOB_FINISH,
} SaJobState;

/* Twiddle table for a 4096-point complex transform (indices 0..2047). */
static float s_tw_re[SA_FFT_MAX / 2u];
static float s_tw_im[SA_FFT_MAX / 2u];
static float s_window[SA_FFT_MAX];
static float s_window_sum;

/* Input capture (u16 raw samples) for the current analysis window. */
static uint16_t s_in[SPEC_CHANNELS][SA_FFT_MAX];
static float s_sum[SPEC_CHANNELS];

/* FFT working arrays (complex, in-place), reused per channel. */
static float s_fft_re[SA_FFT_MAX];
static float s_fft_im[SA_FFT_MAX];

/* CH0 complex spectrum retained for cross-phase during CH1 conversion. */
static float s_ch0_re[SA_BINS_MAX];
static float s_ch0_im[SA_BINS_MAX];

/* Exponential average of linear amplitude per bin per channel. */
static float s_avg[SPEC_CHANNELS][SA_BINS_MAX];
static bool s_avg_valid;

static SpectrumFrame s_frame;
static bool s_frame_ready;
static uint32_t s_frame_seq;

static SaFormat s_format = SA_FORMAT_RAW;
static uint16_t s_fft_size = SA_FFT_MAX;
static SaWindow s_window_type = SA_WINDOW_HANN;
static uint16_t s_avg_count = 4u;
static uint16_t s_fps = 15u;

static uint32_t s_index;
static uint32_t s_skip_remaining;
static uint32_t s_last_tick;

/* Incremental analysis job. */
static SaJobState s_job_state = SA_JOB_IDLE;
static uint32_t s_job_bin;
static uint32_t s_job_stage_len;
static uint8_t s_job_ch;
static uint16_t s_job_n;
static uint16_t s_job_bins;
static bool s_job_avg_init;
static bool s_job_mono;
static float s_job_sum[SPEC_CHANNELS];
static uint32_t s_job_tick;
static uint32_t s_job_timestamp;

static bool sa_valid_fft_size(uint16_t size)
{
    return (size == 1024u) || (size == 2048u) || (size == 4096u);
}

static void sa_build_twiddles(void)
{
    for (uint32_t k = 0u; k < (SA_FFT_MAX / 2u); k++)
    {
        float angle = -2.0f * SA_PI * (float)k / (float)SA_FFT_MAX;
        s_tw_re[k] = cosf(angle);
        s_tw_im[k] = sinf(angle);
    }
}

static void sa_build_window(void)
{
    const uint32_t n = s_fft_size;
    const float denom = (n > 1u) ? (float)(n - 1u) : 1.0f;
    float sum = 0.0f;

    for (uint32_t i = 0u; i < n; i++)
    {
        const float phase = 2.0f * SA_PI * (float)i / denom;
        float value;

        switch (s_window_type)
        {
        case SA_WINDOW_BLACKMAN_HARRIS:
            value = 0.35875f
                    - 0.48829f * cosf(phase)
                    + 0.14128f * cosf(2.0f * phase)
                    - 0.01168f * cosf(3.0f * phase);
            break;
        case SA_WINDOW_FLAT_TOP:
            value = 0.21557895f
                    - 0.41663158f * cosf(phase)
                    + 0.277263158f * cosf(2.0f * phase)
                    - 0.083578947f * cosf(3.0f * phase)
                    + 0.006947368f * cosf(4.0f * phase);
            break;
        case SA_WINDOW_HANN:
        default:
            value = 0.5f - 0.5f * cosf(phase);
            break;
        }
        s_window[i] = value;
        sum += value;
    }
    s_window_sum = (sum > 1e-6f) ? sum : 1.0f;
}

static void sa_prepare_channel(uint32_t ch)
{
    const uint32_t n = s_job_n;
    const float mean = s_job_sum[ch] / (float)n;
    uint32_t j = 0u;

    for (uint32_t i = 0u; i < n; i++)
    {
        s_fft_re[i] = ((float)s_in[ch][i] - mean) * s_window[i];
        s_fft_im[i] = 0.0f;
    }

    /* In-place bit-reversal permutation. */
    for (uint32_t i = 1u; i < n; i++)
    {
        uint32_t bit = n >> 1u;
        while ((j & bit) != 0u)
        {
            j ^= bit;
            bit >>= 1u;
        }
        j ^= bit;
        if (i < j)
        {
            float tr = s_fft_re[i];
            float ti = s_fft_im[i];
            s_fft_re[i] = s_fft_re[j];
            s_fft_im[i] = s_fft_im[j];
            s_fft_re[j] = tr;
            s_fft_im[j] = ti;
        }
    }
}

static void sa_fft_stage(uint16_t n, uint32_t len)
{
    const uint32_t half = len >> 1u;
    const uint32_t tw_step = SA_FFT_MAX / len;

    for (uint32_t jj = 0u; jj < half; jj++)
    {
        const float wr = s_tw_re[jj * tw_step];
        const float wi = s_tw_im[jj * tw_step];
        for (uint32_t i = jj; i < (uint32_t)n; i += len)
        {
            const uint32_t k = i + half;
            const float tr = s_fft_re[k] * wr - s_fft_im[k] * wi;
            const float ti = s_fft_re[k] * wi + s_fft_im[k] * wr;
            s_fft_re[k] = s_fft_re[i] - tr;
            s_fft_im[k] = s_fft_im[i] - ti;
            s_fft_re[i] += tr;
            s_fft_im[i] += ti;
        }
    }
}

static uint32_t sa_decimation(void)
{
    const uint32_t rate = Spectrum_GetRate();
    const uint32_t denom = (uint32_t)s_fft_size * (uint32_t)s_fps;
    uint32_t decim;

    if ((rate == 0u) || (denom == 0u))
    {
        return 1u;
    }
    decim = (rate + denom - 1u) / denom;
    return (decim < 1u) ? 1u : decim;
}

static uint16_t sa_encode_db(float amplitude)
{
    float db = SA_DB_FLOOR;

    if (amplitude > 1e-6f)
    {
        db = 20.0f * log10f(amplitude / SA_FULL_SCALE_COUNTS);
    }
    if (db < SA_DB_FLOOR)
    {
        db = SA_DB_FLOOR;
    }
    float scaled = (db - SA_DB_FLOOR) * SA_DB_SCALE;
    if (scaled <= 0.0f)
    {
        return 0u;
    }
    if (scaled >= 65535.0f)
    {
        return 65535u;
    }
    return (uint16_t)(scaled + 0.5f);
}

static void sa_service_magnitude(void)
{
    const uint32_t n = s_job_n;
    const uint32_t bins = s_job_bins;
    const uint32_t ch = s_job_ch;
    const uint32_t start = s_job_bin;
    uint32_t end = start + SA_MAG_CHUNK;
    const float inv_avg = 1.0f / (float)s_avg_count;

    if (end > bins)
    {
        end = bins;
    }

    for (uint32_t k = start; k < end; k++)
    {
        const float re = s_fft_re[k];
        const float im = s_fft_im[k];
        const float mag = sqrtf(re * re + im * im);
        const float scale = ((k == 0u) || (k == (n / 2u)))
                                ? (1.0f / s_window_sum)
                                : (2.0f / s_window_sum);
        const float amp = mag * scale;

        if (s_job_avg_init || (s_avg_count <= 1u))
        {
            s_avg[ch][k] = amp;
        }
        else
        {
            s_avg[ch][k] += (amp - s_avg[ch][k]) * inv_avg;
        }
        s_frame.mag[ch][k] = sa_encode_db(s_avg[ch][k]);

        if (s_job_mono && (ch == 0u))
        {
            /* Single-channel trial modes compute one FFT and mirror it for
               the host v9 CH0/CH1 display with zero phase difference. */
            s_frame.mag[1][k] = s_frame.mag[0][k];
            s_frame.phase[k] = 0;
        }

        if (ch == 0u)
        {
            s_ch0_re[k] = re;
            s_ch0_im[k] = im;
        }
        else
        {
            /* CH1 * conj(CH0) -> phase difference in (-180, +180]. */
            const float cross_re = re * s_ch0_re[k] + im * s_ch0_im[k];
            const float cross_im = im * s_ch0_re[k] - re * s_ch0_im[k];
            const float deg = atan2f(cross_im, cross_re) * (180.0f / SA_PI);
            int32_t cdeg = (int32_t)(deg * 100.0f +
                                     ((deg >= 0.0f) ? 0.5f : -0.5f));
            if (cdeg < -18000)
            {
                cdeg = -18000;
            }
            else if (cdeg > 18000)
            {
                cdeg = 18000;
            }
            s_frame.phase[k] = (int16_t)cdeg;
        }
    }

    s_job_bin = end;
    if (s_job_bin < bins)
    {
        return;
    }

    if ((s_job_ch == 0u) && !s_job_mono)
    {
        s_job_ch = 1u;
        s_job_bin = 0u;
        s_job_state = SA_JOB_PREP;
    }
    else
    {
        s_job_state = SA_JOB_FINISH;
    }
}

void SpectrumAnalysis_Init(void)
{
#ifdef SPECTRUM_HF_SINGLE
    s_format = SA_FORMAT_SPECTRUM;
    s_fft_size = 1024u;
#else
    s_format = SA_FORMAT_RAW;
    s_fft_size = SA_FFT_MAX;
#endif
    s_window_type = SA_WINDOW_HANN;
    s_avg_count = 4u;
    s_fps = 15u;
    s_frame_seq = 0u;
    s_last_tick = 0u;
    memset(&s_frame, 0, sizeof(s_frame));
    sa_build_twiddles();
    sa_build_window();
    SpectrumAnalysis_ResetStream();
}

void SpectrumAnalysis_ResetStream(void)
{
    s_index = 0u;
    s_skip_remaining = 0u;
    s_sum[0] = 0.0f;
    s_sum[1] = 0.0f;
    s_avg_valid = false;
    s_frame_ready = false;
    s_job_state = SA_JOB_IDLE;
    s_job_bin = 0u;
    s_job_stage_len = 0u;
    s_job_ch = 0u;
}

void SpectrumAnalysis_Service(void)
{
    switch (s_job_state)
    {
    case SA_JOB_IDLE:
    case SA_JOB_FINISH:
        break;

    case SA_JOB_PREP:
        sa_prepare_channel(s_job_ch);
        s_job_stage_len = 2u;
        s_job_state = SA_JOB_FFT;
        break;

    case SA_JOB_FFT:
        sa_fft_stage(s_job_n, s_job_stage_len);
        s_job_stage_len <<= 1u;
        if (s_job_stage_len > (uint32_t)s_job_n)
        {
            s_job_bin = 0u;
            s_job_state = SA_JOB_MAG;
        }
        break;

    case SA_JOB_MAG:
        sa_service_magnitude();
        break;
    }

    if (s_job_state == SA_JOB_FINISH)
    {
        s_frame.fft_size = s_job_n;
        s_frame.bins = s_job_bins;
        s_frame.window = (uint8_t)s_window_type;
        s_frame.avg = (uint8_t)s_avg_count;
        s_frame.rate_hz = Spectrum_GetRate();
        s_frame.sync_tick = s_job_tick;
        s_frame.timestamp_ms = s_job_timestamp;
        s_frame.frame_seq = s_frame_seq++;
        s_avg_valid = true;
        s_frame_ready = true;
        s_job_state = SA_JOB_IDLE;
    }
}

SaFormat SpectrumAnalysis_Format(void)
{
    return s_format;
}

const char *SpectrumAnalysis_FormatName(SaFormat fmt)
{
    return (fmt == SA_FORMAT_SPECTRUM) ? "spectrum" : "raw";
}

bool SpectrumAnalysis_SetFormat(SaFormat fmt)
{
    if ((fmt != SA_FORMAT_RAW) && (fmt != SA_FORMAT_SPECTRUM))
    {
        return false;
    }
    s_format = fmt;
    SpectrumAnalysis_ResetStream();
    return true;
}

uint16_t SpectrumAnalysis_FftSize(void)
{
    return s_fft_size;
}

bool SpectrumAnalysis_SetFftSize(uint16_t size)
{
    if (!sa_valid_fft_size(size))
    {
        return false;
    }
    s_fft_size = size;
    sa_build_window();
    SpectrumAnalysis_ResetStream();
    return true;
}

uint16_t SpectrumAnalysis_Bins(void)
{
    return (uint16_t)((s_fft_size / 2u) + 1u);
}

SaWindow SpectrumAnalysis_Window(void)
{
    return s_window_type;
}

const char *SpectrumAnalysis_WindowName(SaWindow window)
{
    switch (window)
    {
    case SA_WINDOW_BLACKMAN_HARRIS: return "blackmanharris";
    case SA_WINDOW_FLAT_TOP:        return "flattop";
    case SA_WINDOW_HANN:
    default:                        return "hann";
    }
}

bool SpectrumAnalysis_SetWindow(SaWindow window)
{
    if ((window != SA_WINDOW_HANN) &&
        (window != SA_WINDOW_BLACKMAN_HARRIS) &&
        (window != SA_WINDOW_FLAT_TOP))
    {
        return false;
    }
    s_window_type = window;
    sa_build_window();
    SpectrumAnalysis_ResetStream();
    return true;
}

uint16_t SpectrumAnalysis_Avg(void)
{
    return s_avg_count;
}

bool SpectrumAnalysis_SetAvg(uint16_t avg)
{
    if ((avg < 1u) || (avg > 64u))
    {
        return false;
    }
    s_avg_count = avg;
    SpectrumAnalysis_ResetStream();
    return true;
}

uint16_t SpectrumAnalysis_Fps(void)
{
    return s_fps;
}

bool SpectrumAnalysis_SetFps(uint16_t fps)
{
    if ((fps < 1u) || (fps > 50u))
    {
        return false;
    }
    s_fps = fps;
    SpectrumAnalysis_ResetStream();
    return true;
}

void SpectrumAnalysis_FeedBlock(const SpecBlock *block)
{
    if ((block == NULL) || (s_format != SA_FORMAT_SPECTRUM))
    {
        return;
    }

    const uint32_t channels = (uint32_t)Spectrum_GetChannels();
    const uint32_t frames = (uint32_t)Spectrum_GetBlockFrames();
    if (channels > 2u)
    {
        return;
    }

    uint32_t f = 0u;
    while (f < frames)
    {
        if (s_job_state != SA_JOB_IDLE)
        {
            /* Samples arriving during the FFT job are intentionally dropped;
               consume the whole block (or the remaining skip count) in O(1). */
            const uint32_t remaining = frames - f;
            if (s_skip_remaining >= remaining)
            {
                s_skip_remaining -= remaining;
            }
            else
            {
                s_skip_remaining = 0u;
            }
            return;
        }

        if (s_skip_remaining > 0u)
        {
            const uint32_t remaining = frames - f;
            if (s_skip_remaining >= remaining)
            {
                s_skip_remaining -= remaining;
                return;
            }
            f += s_skip_remaining;
            s_skip_remaining = 0u;
        }

        if (channels == 1u)
        {
            const uint16_t sample = block->samples[f];
            s_in[0][s_index] = sample;
            s_in[1][s_index] = sample;
        }
        else
        {
            s_in[0][s_index] = block->samples[f * SPEC_CHANNELS + 0u];
            s_in[1][s_index] = block->samples[f * SPEC_CHANNELS + 1u];
        }
        s_sum[0] += (float)s_in[0][s_index];
        s_sum[1] += (float)s_in[1][s_index];
        s_last_tick = block->sync_tick - (frames - 1u - f);
        s_index++;
        f++;

        if (s_index >= (uint32_t)s_fft_size)
        {
            s_job_n = s_fft_size;
            s_job_bins = (uint16_t)((s_fft_size / 2u) + 1u);
            s_job_sum[0] = s_sum[0];
            s_job_sum[1] = s_sum[1];
            s_job_avg_init = !s_avg_valid;
            s_job_mono = (channels == 1u);
            s_job_tick = s_last_tick;
            s_job_timestamp = HAL_GetTick();
            s_job_ch = 0u;
            s_job_bin = 0u;
            s_job_stage_len = 2u;
            s_job_state = SA_JOB_PREP;

            s_index = 0u;
            s_sum[0] = 0.0f;
            s_sum[1] = 0.0f;
            s_skip_remaining = (sa_decimation() - 1u) * (uint32_t)s_fft_size;
        }
    }
}

bool SpectrumAnalysis_FrameReady(void)
{
    return s_frame_ready;
}

const SpectrumFrame *SpectrumAnalysis_GetFrame(void)
{
    return s_frame_ready ? &s_frame : NULL;
}

void SpectrumAnalysis_ClearFrame(void)
{
    s_frame_ready = false;
}
