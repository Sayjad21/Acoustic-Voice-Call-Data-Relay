"""
io/calibration.py — Auto-gain calibration for acoustic coupling.

Sends a short calibration tone before the payload so the receiver can
normalize levels automatically instead of requiring manual volume tuning.

Protocol:
1. Sender transmits a 0.5s reference tone at a known frequency (900 Hz)
2. Receiver measures the received amplitude of that tone
3. Receiver normalizes all subsequent audio by that gain factor
"""

import numpy as np
from core.modem import _goertzel_mag_vectorized

# Calibration parameters
CALIBRATION_FREQ = 900.0    # Hz — midband, well away from FSK tones
CALIBRATION_DURATION = 0.5  # seconds
CALIBRATION_AMPLITUDE = 0.8 # reference amplitude
GAP_DURATION = 0.2          # silence gap between calibration and data


def generate_calibration_tone(
    sample_rate: int = 44100,
    duration: float = CALIBRATION_DURATION,
    frequency: float = CALIBRATION_FREQ,
    amplitude: float = CALIBRATION_AMPLITUDE,
) -> np.ndarray:
    """
    Generate the calibration reference tone.

    Returns:
        Float32 numpy array of the calibration tone.
    """
    t = np.arange(int(duration * sample_rate)) / sample_rate
    tone = amplitude * np.sin(2 * np.pi * frequency * t)
    return tone.astype(np.float32)


def generate_gap(sample_rate: int = 44100, duration: float = GAP_DURATION) -> np.ndarray:
    """Generate a silence gap between calibration and data."""
    return np.zeros(int(duration * sample_rate), dtype=np.float32)


def prepend_calibration(
    data_samples: np.ndarray,
    sample_rate: int = 44100,
) -> np.ndarray:
    """
    Prepend calibration tone + gap to the data signal.

    Args:
        data_samples: The FSK-modulated data waveform.
        sample_rate: Sample rate.

    Returns:
        Combined waveform: [calibration_tone] + [gap] + [data_samples]
    """
    cal_tone = generate_calibration_tone(sample_rate)
    gap = generate_gap(sample_rate)
    return np.concatenate([cal_tone, gap, data_samples])


def estimate_gain(
    received_samples: np.ndarray,
    sample_rate: int = 44100,
    calibration_duration: float = CALIBRATION_DURATION,
) -> float:
    """
    Estimate the channel gain from the received calibration tone.

    Args:
        received_samples: Full received audio (calibration + gap + data).
        sample_rate: Sample rate.
        calibration_duration: Duration of calibration tone in seconds.

    Returns:
        Gain normalization factor (multiply received data by this to normalize).
    """
    cal_samples = int(calibration_duration * sample_rate)
    cal_region = received_samples[:cal_samples]

    # Measure received amplitude of calibration tone
    received_amplitude = np.sqrt(2 * np.mean(cal_region ** 2))  # RMS to peak

    if received_amplitude < 1e-6:
        # No signal detected — return unity gain
        return 1.0

    # Target amplitude matches what the sender transmitted
    gain = CALIBRATION_AMPLITUDE / received_amplitude
    return gain


def strip_calibration_and_normalize(
    received_samples: np.ndarray,
    sample_rate: int = 44100,
    calibration_duration: float = CALIBRATION_DURATION,
    gap_duration: float = GAP_DURATION,
) -> np.ndarray:
    """
    Remove calibration tone + gap from received audio and normalize gain.

    Args:
        received_samples: Full received audio.
        sample_rate: Sample rate.

    Returns:
        Gain-normalized data-only portion of the received audio.
    """
    gain = estimate_gain(received_samples, sample_rate, calibration_duration)

    # Strip calibration + gap
    skip_samples = int((calibration_duration + gap_duration) * sample_rate)
    data_region = received_samples[skip_samples:]

    # Apply gain normalization
    normalized = data_region * gain

    # Clip to prevent distortion
    normalized = np.clip(normalized, -1.0, 1.0)

    return normalized.astype(np.float32)
