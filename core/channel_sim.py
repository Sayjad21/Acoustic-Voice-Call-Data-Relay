"""
core/channel_sim.py — Simulated telephone channel for offline testing

Applies the following impairments to approximate what survives a GSM AMR pipeline:
1. Bandpass filter to 300-3400 Hz (telephone passband)
2. Resample to 8 kHz (narrowband GSM rate) and back
3. Additive white Gaussian noise at configurable SNR
4. Optional: real AMR codec pass via ffmpeg (strongest proxy short of a live call)

All functions are deterministic given a seed, producing audibly/measurably
degraded but structurally similar output.
"""

import numpy as np
from scipy import signal
import subprocess
import tempfile
import os
import struct
from typing import Optional


def bandpass_filter(
    samples: np.ndarray,
    sample_rate: int,
    low_freq: float = 300.0,
    high_freq: float = 3400.0,
    order: int = 5,
) -> np.ndarray:
    """
    Apply a Butterworth bandpass filter simulating the telephone passband.

    Args:
        samples: Input audio samples.
        sample_rate: Sample rate in Hz.
        low_freq: Lower cutoff frequency (default 300 Hz).
        high_freq: Upper cutoff frequency (default 3400 Hz).
        order: Filter order.

    Returns:
        Bandpass-filtered samples.
    """
    nyquist = sample_rate / 2.0
    low = low_freq / nyquist
    high = high_freq / nyquist

    # Clamp to valid range
    low = max(low, 0.001)
    high = min(high, 0.999)

    if low >= high:
        return samples

    sos = signal.butter(order, [low, high], btype='band', output='sos')
    filtered = signal.sosfilt(sos, samples)
    return filtered.astype(np.float32)


def add_noise(
    samples: np.ndarray,
    snr_db: float = 20.0,
    seed: Optional[int] = None,
) -> np.ndarray:
    """
    Add white Gaussian noise at a specified SNR level.

    Args:
        samples: Input audio samples.
        snr_db: Signal-to-noise ratio in dB (lower = noisier).
        seed: Random seed for reproducibility.

    Returns:
        Noisy samples.
    """
    rng = np.random.default_rng(seed)
    signal_power = np.mean(samples ** 2)

    if signal_power == 0:
        return samples

    noise_power = signal_power / (10 ** (snr_db / 10))
    noise = rng.normal(0, np.sqrt(noise_power), len(samples))
    noisy = samples + noise.astype(np.float32)
    return noisy.astype(np.float32)


def resample_to_narrowband(
    samples: np.ndarray,
    original_rate: int,
    narrowband_rate: int = 8000,
) -> np.ndarray:
    """
    Resample to narrowband (8 kHz) and back to original rate,
    simulating the bandwidth reduction of GSM narrowband speech.

    This destroys frequency content above 4 kHz (which is fine,
    since our tones are within the 300-3400 Hz passband).

    Args:
        samples: Input audio at original_rate.
        original_rate: Original sample rate.
        narrowband_rate: GSM narrowband rate (default 8000 Hz).

    Returns:
        Samples resampled to narrowband and back to original rate.
    """
    if original_rate == narrowband_rate:
        return samples

    # Downsample to narrowband
    num_narrowband = int(len(samples) * narrowband_rate / original_rate)
    downsampled = signal.resample(samples, num_narrowband)

    # Upsample back to original rate
    num_original = int(len(downsampled) * original_rate / narrowband_rate)
    upsampled = signal.resample(downsampled, num_original)

    return upsampled.astype(np.float32)


def amr_codec_pass(
    samples: np.ndarray,
    sample_rate: int,
    amr_bitrate: int = 12200,
) -> Optional[np.ndarray]:
    """
    Pass audio through a real AMR-NB codec via ffmpeg.

    This is the closest offline proxy to what happens in a real GSM call.
    Requires ffmpeg compiled with libopencore_amrnb support.

    Args:
        samples: Input audio samples.
        sample_rate: Sample rate (will be resampled to 8 kHz for AMR).
        amr_bitrate: AMR bitrate in bps (default 12200 = AMR 12.2k mode).

    Returns:
        AMR-encoded-then-decoded samples at original rate, or None if
        ffmpeg/AMR codec is not available.
    """
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_in = os.path.join(tmpdir, 'input.wav')
            amr_out = os.path.join(tmpdir, 'encoded.amr')
            wav_out = os.path.join(tmpdir, 'decoded.wav')

            # Write input WAV (16-bit PCM, mono)
            _write_wav(wav_in, samples, sample_rate)

            # Encode to AMR
            result = subprocess.run(
                [
                    'ffmpeg', '-y', '-i', wav_in,
                    '-ar', '8000', '-ac', '1',
                    '-c:a', 'libopencore_amrnb',
                    '-b:a', str(amr_bitrate),
                    amr_out,
                ],
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                return None

            # Decode back to WAV
            result = subprocess.run(
                [
                    'ffmpeg', '-y', '-i', amr_out,
                    '-ar', str(sample_rate), '-ac', '1',
                    '-c:a', 'pcm_f32le',
                    wav_out,
                ],
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                return None

            # Read output WAV
            decoded = _read_wav(wav_out)
            return decoded

    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        return None


def simulate_channel(
    samples: np.ndarray,
    sample_rate: int,
    snr_db: float = 20.0,
    seed: Optional[int] = None,
    use_amr: bool = False,
    amr_bitrate: int = 12200,
) -> np.ndarray:
    """
    Full simulated telephone channel: bandpass → resample → noise → (optional AMR).

    This is the primary offline testing function. Deterministic given a seed
    (except for the AMR pass, which depends on the codec implementation).

    Args:
        samples: Clean FSK-modulated audio.
        sample_rate: Sample rate in Hz.
        snr_db: Signal-to-noise ratio in dB.
        seed: Random seed for noise.
        use_amr: Whether to include AMR codec pass (requires ffmpeg).
        amr_bitrate: AMR bitrate if use_amr is True.

    Returns:
        Impaired audio samples.
    """
    # Step 1: Bandpass filter to telephone band
    filtered = bandpass_filter(samples, sample_rate)

    # Step 2: Resample through narrowband
    resampled = resample_to_narrowband(filtered, sample_rate, narrowband_rate=8000)

    # Trim or pad to match original length
    if len(resampled) < len(samples):
        resampled = np.pad(resampled, (0, len(samples) - len(resampled)))
    else:
        resampled = resampled[:len(samples)]

    # Step 3: Add noise
    noisy = add_noise(resampled, snr_db=snr_db, seed=seed)

    # Step 4: Optional AMR codec pass
    if use_amr:
        amr_result = amr_codec_pass(noisy, sample_rate, amr_bitrate)
        if amr_result is not None:
            # Trim/pad to match
            if len(amr_result) < len(samples):
                amr_result = np.pad(amr_result, (0, len(samples) - len(amr_result)))
            else:
                amr_result = amr_result[:len(samples)]
            return amr_result.astype(np.float32)

    return noisy.astype(np.float32)


# =============================================================================
# WAV I/O helpers (minimal, no external dependency)
# =============================================================================

def _write_wav(filepath: str, samples: np.ndarray, sample_rate: int):
    """Write a simple 16-bit mono WAV file."""
    # Normalize to int16 range
    peak = np.max(np.abs(samples))
    if peak > 0:
        normalized = samples / peak * 32767
    else:
        normalized = samples
    int_samples = normalized.astype(np.int16)

    num_samples = len(int_samples)
    data_size = num_samples * 2  # 16-bit = 2 bytes per sample

    with open(filepath, 'wb') as f:
        # RIFF header
        f.write(b'RIFF')
        f.write(struct.pack('<I', 36 + data_size))
        f.write(b'WAVE')
        # fmt chunk
        f.write(b'fmt ')
        f.write(struct.pack('<I', 16))           # chunk size
        f.write(struct.pack('<H', 1))            # PCM format
        f.write(struct.pack('<H', 1))            # mono
        f.write(struct.pack('<I', sample_rate))   # sample rate
        f.write(struct.pack('<I', sample_rate * 2))  # byte rate
        f.write(struct.pack('<H', 2))            # block align
        f.write(struct.pack('<H', 16))           # bits per sample
        # data chunk
        f.write(b'data')
        f.write(struct.pack('<I', data_size))
        f.write(int_samples.tobytes())


def _read_wav(filepath: str) -> np.ndarray:
    """Read a WAV file and return float32 samples."""
    with open(filepath, 'rb') as f:
        riff = f.read(4)
        if riff != b'RIFF':
            raise ValueError("Not a WAV file")
        f.read(4)  # file size
        wave = f.read(4)
        if wave != b'WAVE':
            raise ValueError("Not a WAV file")

        # Find data chunk
        while True:
            chunk_id = f.read(4)
            if len(chunk_id) < 4:
                raise ValueError("No data chunk found")
            chunk_size = struct.unpack('<I', f.read(4))[0]

            if chunk_id == b'data':
                raw = f.read(chunk_size)
                int_samples = np.frombuffer(raw, dtype=np.int16)
                return int_samples.astype(np.float32) / 32767.0
            else:
                f.read(chunk_size)
