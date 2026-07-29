"""
core/freq_hopping.py — Frequency hopping for anti-blocking hardening (Phase 5.1)

Implements a pseudo-random frequency hopping sequence so that FSK tones
jump between channels across bit-intervals, making the signal harder to
detect/block via simple tone-frequency filtering.

Design:
- The hopping sequence is derived from a shared seed (pre-agreed or embedded
  in a header) so both sender and receiver hop in lockstep.
- Each hop selects a (mark, space) frequency pair from a predefined channel table.
- The channel table stays within the 300–3400 Hz telephone passband.
- A non-hopped preamble/sync header is still used for initial synchronisation;
  hopping begins only for the data portion.
"""

import numpy as np
from typing import List, Tuple, Optional

from core.modem import (
    modulate as _modulate_fixed,
    _goertzel_mag_vectorized,
    PREAMBLE_BITS, SYNC_WORD,
    DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE,
    DEFAULT_FREQ_MARK, DEFAULT_FREQ_SPACE,
    bytes_to_bits, bits_to_bytes,
)


# ── Channel table ──────────────────────────────────────────────────
# Each entry is (mark_freq, space_freq).  All within 400–3200 Hz
# with ≥200 Hz separation between mark and space within a channel
# and reasonable inter-channel spacing.

CHANNEL_TABLE: List[Tuple[float, float]] = [
    (500,  1000),    # Ch 0
    (600,  1200),    # Ch 1 (default / non-hopped)
    (700,  1400),    # Ch 2
    (800,  1600),    # Ch 3
    (900,  1800),    # Ch 4
    (1000, 2000),    # Ch 5
    (1100, 2200),    # Ch 6
    (1200, 2400),    # Ch 7
]

NUM_CHANNELS = len(CHANNEL_TABLE)

# Hopping flag byte prepended to data bits (after sync word) so the
# receiver knows whether hopping is active and which seed to use.
# Format: [HOP_FLAG (1 bit)] [SEED (7 bits)]
# hop_flag=0 → no hopping (legacy), hop_flag=1 → hopping with given seed

HOP_HEADER_BITS = 8  # 1 flag + 7-bit seed


# ── Hopping sequence generator ────────────────────────────────────

def _generate_hop_sequence(seed: int, length: int) -> List[int]:
    """
    Generate a pseudo-random channel-index sequence.

    Uses a simple LCG (linear congruential generator) seeded from `seed`
    for reproducibility.  Both sender and receiver call this with the
    same seed to stay in lockstep.
    """
    rng = np.random.RandomState(seed & 0x7F)
    return [int(rng.randint(0, NUM_CHANNELS)) for _ in range(length)]


def _encode_hop_header(seed: int) -> List[int]:
    """Encode the 8-bit hopping header: [1 (hop flag)] + [7-bit seed]."""
    seed_7 = seed & 0x7F
    bits = [1]  # hop enabled flag
    for i in range(6, -1, -1):
        bits.append((seed_7 >> i) & 1)
    return bits


def _decode_hop_header(bits: List[int]) -> Tuple[bool, int]:
    """Decode the 8-bit hopping header. Returns (hopping_enabled, seed)."""
    if len(bits) < HOP_HEADER_BITS:
        return False, 0
    hop_flag = bits[0]
    if hop_flag == 0:
        return False, 0
    seed = 0
    for i in range(7):
        seed = (seed << 1) | bits[1 + i]
    return True, seed


# ── Frequency-hopped modulator ────────────────────────────────────

def modulate_hopped(
    bits: list,
    seed: int = 42,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
    amplitude: float = 0.8,
) -> np.ndarray:
    """
    FSK-modulate with frequency hopping on the data portion.

    Structure: [preamble (fixed ch1)] [sync (fixed ch1)] [hop_header (fixed ch1)] [data (hopped)]

    Args:
        bits: Data bits to transmit.
        seed: 7-bit seed (0–127) for hopping sequence.
        sample_rate: Audio sample rate.
        baud_rate: Symbol rate.
        amplitude: Peak amplitude.

    Returns:
        Float32 numpy array of hopped FSK audio.
    """
    bits = list(bits)
    hop_header = _encode_hop_header(seed)

    # Fixed-frequency portions (preamble + sync + hop header)
    fixed_bits = PREAMBLE_BITS + SYNC_WORD + hop_header
    # Hopped portion (data)
    hop_seq = _generate_hop_sequence(seed, len(bits))

    samples_per_bit = int(sample_rate / baud_rate)

    all_bit_groups = []

    # Fixed portion: all on channel 1 (default 600/1200)
    mark_f, space_f = CHANNEL_TABLE[1]
    for bit in fixed_bits:
        all_bit_groups.append((bit, mark_f, space_f))

    # Hopped portion
    for bit, ch_idx in zip(bits, hop_seq):
        mark_f, space_f = CHANNEL_TABLE[ch_idx]
        all_bit_groups.append((bit, mark_f, space_f))

    # Generate waveform with continuous phase
    total_samples = len(all_bit_groups) * samples_per_bit
    waveform = np.zeros(total_samples, dtype=np.float32)
    phase = 0.0

    for i, (bit, mark_f, space_f) in enumerate(all_bit_groups):
        freq = mark_f if bit == 1 else space_f
        start = i * samples_per_bit
        end = start + samples_per_bit
        t = np.arange(samples_per_bit) / sample_rate
        waveform[start:end] = amplitude * np.sin(2 * np.pi * freq * t + phase)
        phase += 2 * np.pi * freq * samples_per_bit / sample_rate
        phase %= (2 * np.pi)

    return waveform


# ── Frequency-hopped demodulator ──────────────────────────────────

def demodulate_hopped(
    samples: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
) -> Optional[list]:
    """
    Demodulate a frequency-hopped FSK signal.

    1. Finds the sync word using the default (ch 1) frequencies.
    2. Reads the hop header to get the seed.
    3. Regenerates the hop sequence and demodulates each data bit
       using the correct channel frequencies.

    Returns:
        Data bits (excluding preamble/sync/hop-header), or None if
        sync not found.
    """
    samples_per_bit = int(sample_rate / baud_rate)
    total_bits = len(samples) // samples_per_bit

    if total_bits == 0:
        return None

    # Step 1: Demodulate all bits on default channel to find sync
    default_mark, default_space = CHANNEL_TABLE[1]
    all_bits_default = []
    for i in range(total_bits):
        start = i * samples_per_bit
        end = start + samples_per_bit
        chunk = samples[start:end]
        mag_mark = _goertzel_mag_vectorized(chunk, default_mark, sample_rate)
        mag_space = _goertzel_mag_vectorized(chunk, default_space, sample_rate)
        all_bits_default.append(1 if mag_mark > mag_space else 0)

    # Find sync word
    sync_len = len(SYNC_WORD)
    sync_found = False
    sync_end_idx = 0

    for i in range(len(all_bits_default) - sync_len + 1):
        if all_bits_default[i:i + sync_len] == SYNC_WORD:
            sync_end_idx = i + sync_len
            sync_found = True
            break

    if not sync_found:
        return None

    # Step 2: Read hop header (fixed-frequency, right after sync)
    header_bits = all_bits_default[sync_end_idx:sync_end_idx + HOP_HEADER_BITS]
    hopping_enabled, seed = _decode_hop_header(header_bits)

    data_bit_start_idx = sync_end_idx + HOP_HEADER_BITS

    if not hopping_enabled:
        # No hopping — return remaining bits decoded on default channel
        return all_bits_default[data_bit_start_idx:]

    # Step 3: Demodulate data bits using hopped frequencies
    remaining_bits_count = total_bits - data_bit_start_idx
    if remaining_bits_count <= 0:
        return []

    hop_seq = _generate_hop_sequence(seed, remaining_bits_count)
    data_bits = []

    for j in range(remaining_bits_count):
        bit_idx = data_bit_start_idx + j
        start = bit_idx * samples_per_bit
        end = start + samples_per_bit
        chunk = samples[start:end]

        ch_idx = hop_seq[j]
        mark_f, space_f = CHANNEL_TABLE[ch_idx]

        mag_mark = _goertzel_mag_vectorized(chunk, mark_f, sample_rate)
        mag_space = _goertzel_mag_vectorized(chunk, space_f, sample_rate)
        data_bits.append(1 if mag_mark > mag_space else 0)

    return data_bits
