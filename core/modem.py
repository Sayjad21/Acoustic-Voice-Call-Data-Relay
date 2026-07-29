"""
core/modem.py — FSK modulator/demodulator for acoustic data relay

Binary FSK (2-FSK) with Goertzel-based demodulation.

Design decisions (per deep-dive §4.1):
- Low baud rate (50-100 baud) to survive AMR vocoder distortion
- Tone frequencies inside the 300-3400 Hz telephone passband, away from edges
- Default: mark=600 Hz, space=1200 Hz at 50 baud
- Preamble + sync word for reliable frame synchronization

The modulator converts a bit sequence to audio samples.
The demodulator converts audio samples back to a bit sequence.
Both are pure functions operating on numpy arrays — no I/O here.
"""

import numpy as np
from typing import Optional

# =============================================================================
# Default Parameters (tunable — Phase 1.6 will sweep these)
# =============================================================================

DEFAULT_SAMPLE_RATE = 44100     # Hz — standard audio sample rate
DEFAULT_BAUD_RATE = 50          # bits per second (intentionally low for robustness)
DEFAULT_FREQ_MARK = 600         # Hz — frequency for binary '1'
DEFAULT_FREQ_SPACE = 1200       # Hz — frequency for binary '0'

# Preamble: alternating 1/0 pattern for receiver clock sync
PREAMBLE_BITS = [1, 0] * 16    # 32 bits of alternating tones

# Sync word: unique pattern to mark start of data (Barker-like, good autocorrelation)
SYNC_WORD = [1, 1, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1, 0]  # 16-bit sync


# =============================================================================
# Modulator
# =============================================================================

def modulate(
    bits,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
    freq_mark: float = DEFAULT_FREQ_MARK,
    freq_space: float = DEFAULT_FREQ_SPACE,
    amplitude: float = 0.8,
    add_preamble: bool = True,
) -> np.ndarray:
    """
    FSK-modulate a sequence of bits into an audio waveform.

    Args:
        bits: Iterable of 0/1 integers.
        sample_rate: Audio sample rate in Hz.
        baud_rate: Symbol rate in bits/second.
        freq_mark: Frequency (Hz) for bit value 1.
        freq_space: Frequency (Hz) for bit value 0.
        amplitude: Peak amplitude (0.0–1.0).
        add_preamble: If True, prepend preamble + sync word.

    Returns:
        Float32 numpy array of audio samples.
    """
    bits = list(bits)

    if add_preamble:
        full_bits = PREAMBLE_BITS + SYNC_WORD + bits
    else:
        full_bits = bits

    samples_per_bit = int(sample_rate / baud_rate)
    total_samples = len(full_bits) * samples_per_bit
    waveform = np.zeros(total_samples, dtype=np.float32)

    # Maintain continuous phase across bit boundaries to avoid clicks
    phase = 0.0

    for i, bit in enumerate(full_bits):
        freq = freq_mark if bit == 1 else freq_space
        start = i * samples_per_bit
        end = start + samples_per_bit
        t = np.arange(samples_per_bit) / sample_rate
        # Generate tone with continuous phase
        waveform[start:end] = amplitude * np.sin(2 * np.pi * freq * t + phase)
        # Update phase for continuity
        phase += 2 * np.pi * freq * samples_per_bit / sample_rate
        phase %= (2 * np.pi)

    return waveform


# =============================================================================
# Goertzel Algorithm — efficient single-frequency energy detection
# =============================================================================

def _goertzel_mag(samples: np.ndarray, target_freq: float, sample_rate: int) -> float:
    """
    Compute the magnitude of a single frequency component using Goertzel algorithm.

    More efficient than FFT when only checking 1-2 frequencies.
    This is the classic tone-detection tool for FSK demodulation.
    """
    n = len(samples)
    if n == 0:
        return 0.0

    k = round(target_freq * n / sample_rate)
    w = 2 * np.pi * k / n
    coeff = 2 * np.cos(w)

    s0 = 0.0
    s1 = 0.0
    s2 = 0.0

    for sample in samples:
        s0 = sample + coeff * s1 - s2
        s2 = s1
        s1 = s0

    magnitude = np.sqrt(s1 * s1 + s2 * s2 - coeff * s1 * s2)
    return magnitude


def _goertzel_mag_vectorized(samples: np.ndarray, target_freq: float, sample_rate: int) -> float:
    """
    Vectorized Goertzel — faster for larger sample blocks.
    Uses the same algorithm but leverages numpy where possible.
    """
    n = len(samples)
    if n == 0:
        return 0.0

    k = round(target_freq * n / sample_rate)
    w = 2 * np.pi * k / n
    coeff = 2 * np.cos(w)

    # Process iteratively (Goertzel is inherently sequential)
    s1 = 0.0
    s2 = 0.0

    for sample in samples:
        s0 = float(sample) + coeff * s1 - s2
        s2 = s1
        s1 = s0

    magnitude = np.sqrt(s1 * s1 + s2 * s2 - coeff * s1 * s2)
    return magnitude


# =============================================================================
# Demodulator
# =============================================================================

def demodulate(
    samples: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
    freq_mark: float = DEFAULT_FREQ_MARK,
    freq_space: float = DEFAULT_FREQ_SPACE,
    expect_preamble: bool = True,
) -> Optional[list]:
    """
    FSK-demodulate audio samples back to a sequence of bits.

    Uses Goertzel algorithm for tone detection at each baud interval.

    Args:
        samples: Float32 numpy array of audio samples.
        sample_rate: Audio sample rate in Hz.
        baud_rate: Symbol rate in bits/second.
        freq_mark: Frequency (Hz) for bit value 1.
        freq_space: Frequency (Hz) for bit value 0.
        expect_preamble: If True, search for sync word and strip preamble.

    Returns:
        List of 0/1 integers (data bits only, preamble/sync stripped),
        or None if sync word not found.
    """
    samples_per_bit = int(sample_rate / baud_rate)
    total_bits = len(samples) // samples_per_bit

    if total_bits == 0:
        return None if expect_preamble else []

    # Decode all bits using Goertzel
    all_bits = []
    for i in range(total_bits):
        start = i * samples_per_bit
        end = start + samples_per_bit
        chunk = samples[start:end]

        mag_mark = _goertzel_mag_vectorized(chunk, freq_mark, sample_rate)
        mag_space = _goertzel_mag_vectorized(chunk, freq_space, sample_rate)

        all_bits.append(1 if mag_mark > mag_space else 0)

    if not expect_preamble:
        return all_bits

    # Search for sync word in the demodulated bits
    sync_len = len(SYNC_WORD)
    sync_found = False
    data_start = 0

    for i in range(len(all_bits) - sync_len + 1):
        if all_bits[i:i + sync_len] == SYNC_WORD:
            data_start = i + sync_len
            sync_found = True
            break

    if not sync_found:
        return None

    return all_bits[data_start:]


# =============================================================================
# Byte/bit conversion utilities
# =============================================================================

def bytes_to_bits(data: bytes) -> list:
    """Convert bytes to a list of bits (MSB first per byte)."""
    bits = []
    for byte in data:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    return bits


def bits_to_bytes(bits: list) -> bytes:
    """Convert a list of bits back to bytes (MSB first per byte)."""
    # Pad to multiple of 8
    while len(bits) % 8 != 0:
        bits.append(0)

    result = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for j in range(8):
            byte = (byte << 1) | bits[i + j]
        result.append(byte)
    return bytes(result)
