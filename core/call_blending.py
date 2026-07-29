"""
core/call_blending.py — Call-pattern blending for anti-blocking hardening (Phase 5.2)

Hides the data-bearing tones inside speech-like temporal and amplitude
patterns so that network-side analysis (spectral monitors, silence detectors)
sees something resembling a normal voice call rather than a steady FSK signal.

Techniques implemented:
1. **Speech-cadence envelope** — modulates the FSK signal amplitude with
   a realistic speech on/off cadence (talk-bursts of 0.5–2 s separated
   by 0.2–0.6 s pauses), matching the VAD (Voice Activity Detection)
   patterns that GSM networks expect.
2. **Background comfort noise** — injects low-level broadband noise
   during "pauses" so that silence detectors don't flag the call
   as suspicious (GSM uses Comfort Noise Generation / DTX).
3. **Amplitude jitter** — adds slight random amplitude variation to
   each bit-interval, mimicking the dynamic range of natural speech.

All processing is applied as a post-processing stage on an already-modulated
FSK waveform, so it composes cleanly with the rest of the pipeline.
"""

import numpy as np
from typing import Optional


# ── Speech cadence parameters ─────────────────────────────────────

DEFAULT_BURST_RANGE = (0.5, 2.0)    # seconds — talk-burst duration
DEFAULT_PAUSE_RANGE = (0.2, 0.6)    # seconds — inter-burst silence
COMFORT_NOISE_LEVEL = 0.02          # amplitude of comfort noise during pauses
AMPLITUDE_JITTER_STD = 0.05         # std-dev of per-bit amplitude jitter


def generate_speech_envelope(
    num_samples: int,
    sample_rate: int = 44100,
    burst_range: tuple = DEFAULT_BURST_RANGE,
    pause_range: tuple = DEFAULT_PAUSE_RANGE,
    seed: Optional[int] = None,
) -> np.ndarray:
    """
    Generate a speech-like on/off envelope.

    The envelope alternates between "burst" (envelope ≈ 1.0) and
    "pause" (envelope ≈ 0.0) segments, with smooth fade-in/fade-out
    transitions (20 ms cosine ramps) to avoid click artefacts.

    Args:
        num_samples: Total number of audio samples.
        sample_rate: Audio sample rate.
        burst_range: (min, max) duration in seconds for talk bursts.
        pause_range: (min, max) duration in seconds for pauses.
        seed: Random seed for reproducibility.

    Returns:
        Float32 array of envelope values in [0, 1].
    """
    rng = np.random.default_rng(seed)
    envelope = np.zeros(num_samples, dtype=np.float32)
    fade_samples = int(0.020 * sample_rate)  # 20 ms fade

    pos = 0
    is_burst = True  # Start with a burst

    while pos < num_samples:
        if is_burst:
            dur = rng.uniform(*burst_range)
            seg_len = int(dur * sample_rate)
            seg_len = min(seg_len, num_samples - pos)
            envelope[pos:pos + seg_len] = 1.0
        else:
            dur = rng.uniform(*pause_range)
            seg_len = int(dur * sample_rate)
            seg_len = min(seg_len, num_samples - pos)
            # Leave as 0.0 (comfort noise added separately)

        pos += seg_len
        is_burst = not is_burst

    # Apply cosine fade-in/fade-out at transitions
    # Simple approach: convolve with a short smoothing kernel
    if fade_samples > 1:
        kernel = np.hanning(fade_samples * 2)
        kernel /= kernel.sum()
        envelope = np.convolve(envelope, kernel, mode='same').astype(np.float32)
        # Re-clamp
        envelope = np.clip(envelope, 0.0, 1.0)

    return envelope


def add_comfort_noise(
    samples: np.ndarray,
    envelope: np.ndarray,
    noise_level: float = COMFORT_NOISE_LEVEL,
    seed: Optional[int] = None,
) -> np.ndarray:
    """
    Add comfort noise during "pause" regions of the envelope.

    During pauses (envelope near 0), GSM networks expect to hear
    comfort noise (CN) rather than dead silence. This injects
    broadband noise at a low level to mimic the CN frames the
    AMR codec inserts during DTX.

    Args:
        samples: Audio samples (already envelope-shaped).
        envelope: The speech envelope array.
        noise_level: RMS amplitude of comfort noise.
        seed: Random seed.

    Returns:
        Samples with comfort noise added in pause regions.
    """
    rng = np.random.default_rng(seed)

    # Where envelope is low, inject noise
    pause_mask = (envelope < 0.3).astype(np.float32)
    noise = rng.normal(0, noise_level, len(samples)).astype(np.float32)

    return samples + noise * pause_mask


def add_amplitude_jitter(
    samples: np.ndarray,
    sample_rate: int = 44100,
    baud_rate: int = 50,
    jitter_std: float = AMPLITUDE_JITTER_STD,
    seed: Optional[int] = None,
) -> np.ndarray:
    """
    Apply slight random amplitude variation per-bit-interval.

    Natural speech has dynamic amplitude variation.  Applying a small
    per-bit gain jitter makes the FSK signal look less "machine-perfect"
    to spectral analysis.

    Args:
        samples: FSK audio samples.
        sample_rate: Audio sample rate.
        baud_rate: Baud rate (to determine interval boundaries).
        jitter_std: Standard deviation of the per-interval gain factor.
        seed: Random seed.

    Returns:
        Amplitude-jittered samples.
    """
    rng = np.random.default_rng(seed)
    samples_per_bit = int(sample_rate / baud_rate)
    num_bits = len(samples) // samples_per_bit + 1

    # Generate a gain factor per bit-interval
    gains = 1.0 + rng.normal(0, jitter_std, num_bits)
    gains = np.clip(gains, 0.5, 1.5)  # Prevent extreme values

    result = samples.copy()
    for i in range(num_bits):
        start = i * samples_per_bit
        end = min(start + samples_per_bit, len(samples))
        if start >= len(samples):
            break
        result[start:end] *= gains[i]

    return np.clip(result, -1.0, 1.0).astype(np.float32)


def blend_with_speech_pattern(
    samples: np.ndarray,
    sample_rate: int = 44100,
    baud_rate: int = 50,
    seed: Optional[int] = None,
    enable_envelope: bool = True,
    enable_comfort_noise: bool = True,
    enable_jitter: bool = True,
) -> np.ndarray:
    """
    Apply the full call-pattern blending pipeline to FSK audio.

    This is the top-level function that composes all three techniques:
    1. Speech-cadence envelope shaping
    2. Comfort noise injection during pauses
    3. Per-bit amplitude jitter

    The result is an FSK signal that appears to network monitors as
    a normal (if low-quality) voice call, making pattern-based blocking
    harder.

    Args:
        samples: Clean FSK-modulated audio.
        sample_rate: Audio sample rate.
        baud_rate: Baud rate for jitter interval sizing.
        seed: Master random seed.
        enable_envelope: Apply speech-cadence envelope.
        enable_comfort_noise: Add comfort noise in pauses.
        enable_jitter: Apply per-bit amplitude jitter.

    Returns:
        Blended FSK audio signal.
    """
    result = samples.copy()
    envelope = None

    if enable_envelope:
        envelope = generate_speech_envelope(
            len(result), sample_rate,
            seed=seed if seed is not None else 0,
        )
        result = result * envelope

    if enable_comfort_noise and envelope is not None:
        result = add_comfort_noise(
            result, envelope,
            seed=seed + 1 if seed is not None else 1,
        )

    if enable_jitter:
        result = add_amplitude_jitter(
            result, sample_rate, baud_rate,
            seed=seed + 2 if seed is not None else 2,
        )

    return result.astype(np.float32)
