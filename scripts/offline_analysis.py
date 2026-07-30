#!/usr/bin/env python3
"""
scripts/offline_analysis.py — Offline analysis of real-call WAV recordings (Phase 3.3)

Analyses a WAV file recorded from a real 2G voice call to:
1. Measure SNR of received signal
2. Plot waveform and spectrogram
3. Attempt demodulation and report BER
4. Compare spectral characteristics vs the channel simulator
5. Suggest parameter re-tuning based on findings

Usage:
    python scripts/offline_analysis.py path/to/recording.wav
    python scripts/offline_analysis.py path/to/recording.wav --baud 50 --mark 600 --space 1200
    python scripts/offline_analysis.py path/to/recording.wav --save-plots analysis_output/
"""

import sys
import os
import argparse
import struct

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Windows consoles default to a legacy codepage (cp1252) that can't encode
# the box-drawing/emoji characters below — force UTF-8 stdout regardless of
# the terminal's active codepage.
if sys.stdout.encoding is not None and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
from core.modem import (
    demodulate, modulate, bytes_to_bits, bits_to_bytes,
    _goertzel_mag_vectorized,
    DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE,
    DEFAULT_FREQ_MARK, DEFAULT_FREQ_SPACE,
    PREAMBLE_BITS, SYNC_WORD,
)
from core.fec import fec_decode
from core.framing import unframe
from audio.calibration import strip_calibration_and_normalize


def read_wav_file(filepath: str) -> tuple:
    """
    Read a WAV file and return (samples_float32, sample_rate).
    Handles 16-bit and 32-bit float PCM.
    """
    with open(filepath, 'rb') as f:
        riff = f.read(4)
        if riff != b'RIFF':
            raise ValueError(f"Not a WAV file: {filepath}")
        f.read(4)  # file size
        wave = f.read(4)
        if wave != b'WAVE':
            raise ValueError(f"Not a WAV file: {filepath}")

        sample_rate = 44100
        bits_per_sample = 16
        num_channels = 1
        audio_format = 1

        while True:
            chunk_id = f.read(4)
            if len(chunk_id) < 4:
                raise ValueError("Unexpected end of WAV file")
            chunk_size = struct.unpack('<I', f.read(4))[0]

            if chunk_id == b'fmt ':
                fmt_data = f.read(chunk_size)
                audio_format = struct.unpack('<H', fmt_data[0:2])[0]
                num_channels = struct.unpack('<H', fmt_data[2:4])[0]
                sample_rate = struct.unpack('<I', fmt_data[4:8])[0]
                bits_per_sample = struct.unpack('<H', fmt_data[14:16])[0]
            elif chunk_id == b'data':
                raw = f.read(chunk_size)
                break
            else:
                f.read(chunk_size)

    if audio_format == 3:  # Float
        samples = np.frombuffer(raw, dtype=np.float32)
    elif bits_per_sample == 16:
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
    elif bits_per_sample == 24:
        # 24-bit: read as bytes, convert manually
        n_samples = len(raw) // 3
        samples = np.zeros(n_samples, dtype=np.float32)
        for i in range(n_samples):
            b = raw[i * 3:(i + 1) * 3]
            val = int.from_bytes(b, byteorder='little', signed=True)
            samples[i] = val / 8388607.0
    else:
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0

    # Convert to mono if stereo
    if num_channels > 1:
        samples = samples.reshape(-1, num_channels)[:, 0]

    return samples, sample_rate


def estimate_snr(samples, sample_rate, mark_freq, space_freq, baud_rate):
    """
    Estimate SNR by comparing FSK tone energy to noise floor energy.
    """
    samples_per_bit = int(sample_rate / baud_rate)
    num_bits = len(samples) // samples_per_bit

    signal_powers = []
    noise_powers = []

    for i in range(min(num_bits, 200)):  # Sample up to 200 bit-intervals
        start = i * samples_per_bit
        end = start + samples_per_bit
        chunk = samples[start:end]

        mag_mark = _goertzel_mag_vectorized(chunk, mark_freq, sample_rate)
        mag_space = _goertzel_mag_vectorized(chunk, space_freq, sample_rate)

        signal_power = max(mag_mark, mag_space) ** 2
        signal_powers.append(signal_power)

        # Estimate noise at an off-frequency
        noise_freq = 2800.0  # Away from both mark and space
        mag_noise = _goertzel_mag_vectorized(chunk, noise_freq, sample_rate)
        noise_powers.append(mag_noise ** 2)

    avg_signal = np.mean(signal_powers) if signal_powers else 0
    avg_noise = np.mean(noise_powers) if noise_powers else 1e-10

    if avg_noise < 1e-10:
        return float('inf')

    snr_db = 10 * np.log10(avg_signal / avg_noise)
    return snr_db


def spectral_analysis(samples, sample_rate):
    """Return the power spectrum for analysis."""
    n = len(samples)
    fft = np.abs(np.fft.rfft(samples))
    freqs = np.fft.rfftfreq(n, 1.0 / sample_rate)
    power = fft ** 2
    return freqs, power


def analyse_recording(filepath, baud_rate, mark_freq, space_freq, use_calibration, save_dir):
    """Run the full offline analysis pipeline."""
    print("=" * 60)
    print("  Acoustic Relay — Offline Recording Analysis (Phase 3.3)")
    print("=" * 60)
    print(f"  File: {filepath}")
    print()

    # Read WAV
    samples, sample_rate = read_wav_file(filepath)
    duration = len(samples) / sample_rate
    print(f"  Sample rate:  {sample_rate} Hz")
    print(f"  Duration:     {duration:.2f} s")
    print(f"  Samples:      {len(samples)}")
    print(f"  Peak level:   {np.max(np.abs(samples)):.4f}")
    print(f"  RMS level:    {np.sqrt(np.mean(samples**2)):.4f}")
    print()

    # Optional calibration stripping
    if use_calibration:
        print("  Stripping calibration tone...")
        samples = strip_calibration_and_normalize(samples, sample_rate)
        print(f"  Post-cal samples: {len(samples)}")
        print()

    # Resample if needed
    if sample_rate != DEFAULT_SAMPLE_RATE:
        from scipy.signal import resample
        target_len = int(len(samples) * DEFAULT_SAMPLE_RATE / sample_rate)
        samples = resample(samples, target_len).astype(np.float32)
        print(f"  Resampled to {DEFAULT_SAMPLE_RATE} Hz ({len(samples)} samples)")
        sample_rate = DEFAULT_SAMPLE_RATE

    # SNR estimation
    print("  ── SNR Estimation ──")
    snr = estimate_snr(samples, sample_rate, mark_freq, space_freq, baud_rate)
    print(f"  Estimated SNR: {snr:.1f} dB")
    if snr > 25:
        print(f"  Assessment:    ✅ Good — should decode reliably")
    elif snr > 15:
        print(f"  Assessment:    ⚠️ Moderate — FEC should handle errors")
    else:
        print(f"  Assessment:    ❌ Low — may need parameter adjustments")
    print()

    # Spectral analysis
    print("  ── Spectral Analysis ──")
    freqs, power = spectral_analysis(samples, sample_rate)

    # Find energy in FSK bands
    mark_band = (freqs > mark_freq - 50) & (freqs < mark_freq + 50)
    space_band = (freqs > space_freq - 50) & (freqs < space_freq + 50)
    passband = (freqs > 300) & (freqs < 3400)
    out_of_band = (freqs > 3400) & (freqs < sample_rate / 2)

    mark_energy = np.sum(power[mark_band]) if np.any(mark_band) else 0
    space_energy = np.sum(power[space_band]) if np.any(space_band) else 0
    passband_energy = np.sum(power[passband]) if np.any(passband) else 0
    oob_energy = np.sum(power[out_of_band]) if np.any(out_of_band) else 0

    print(f"  Mark ({mark_freq} Hz) energy:   {mark_energy:.2f}")
    print(f"  Space ({space_freq} Hz) energy:  {space_energy:.2f}")
    print(f"  In-band (300-3400 Hz):    {passband_energy:.2f}")
    print(f"  Out-of-band (>3400 Hz):   {oob_energy:.2f}")
    if passband_energy > 0:
        oob_ratio = oob_energy / passband_energy * 100
        print(f"  OOB ratio:                {oob_ratio:.1f}%")
    print()

    # Demodulation attempt
    print("  ── Demodulation Attempt ──")
    recovered_bits = demodulate(
        samples, sample_rate=sample_rate,
        baud_rate=baud_rate, freq_mark=mark_freq, freq_space=space_freq,
    )

    if recovered_bits is None:
        print(f"  ❌ Sync pattern NOT found.")
        print(f"  Possible causes:")
        print(f"    - Signal too weak or noisy")
        print(f"    - Wrong baud rate or frequency parameters")
        print(f"    - Recording doesn't contain an acoustic relay signal")
        print()
        _suggest_retuning(snr, mark_freq, space_freq, baud_rate)
        return

    print(f"  ✅ Sync found! Recovered {len(recovered_bits)} data bits")

    # Try FEC decode
    recovered_bytes = bits_to_bytes(recovered_bits)
    decoded = fec_decode(recovered_bytes)

    if decoded is None:
        print(f"  ❌ FEC decode FAILED — too many errors for Reed-Solomon to correct")
        print()
        _suggest_retuning(snr, mark_freq, space_freq, baud_rate)
        return

    # Unframe
    payload, msg_type, ok = unframe(decoded)

    if not ok:
        print(f"  ❌ Frame validation FAILED (CRC mismatch)")
        print()
        _suggest_retuning(snr, mark_freq, space_freq, baud_rate)
        return

    msg_type_names = {0x01: 'text', 0x02: 'gps', 0x03: 'emergency'}
    type_name = msg_type_names.get(msg_type, f'unknown (0x{msg_type:02x})')

    print(f"  ✅ DECODE SUCCESS!")
    print(f"  Type:    {type_name}")
    print(f"  Payload: \"{payload.decode('utf-8', errors='replace')}\"")
    print(f"  Length:  {len(payload)} bytes")
    print()

    # Save plots if requested
    if save_dir:
        _save_plots(samples, sample_rate, freqs, power, mark_freq, space_freq, save_dir)


def _suggest_retuning(snr, mark_freq, space_freq, baud_rate):
    """Suggest parameter adjustments based on analysis (Phase 3.4)."""
    print("  ── Re-tuning Suggestions (Phase 3.4) ──")

    if snr < 15:
        print(f"  ▸ SNR is low ({snr:.1f} dB). Consider:")
        print(f"    - Reducing baud rate from {baud_rate} to {baud_rate // 2} bps")
        print(f"    - Increasing FEC from RS(32) to RS(48)")
        print(f"    - Moving devices closer together")

    if snr < 10:
        print(f"  ▸ SNR is critically low. Consider:")
        print(f"    - Using 25 baud rate")
        print(f"    - Using RS(64) FEC")
        print(f"    - Checking if recording volume is too low")

    if mark_freq < 500 or space_freq > 3000:
        print(f"  ▸ Tone frequencies may be at passband edges.")
        print(f"    Try mark=800 Hz, space=1600 Hz for better mid-band placement.")

    if baud_rate > 50:
        print(f"  ▸ Baud rate {baud_rate} is aggressive for voice-channel use.")
        print(f"    Consider reducing to 50 or 25 bps for better reliability.")

    print()
    print("  To re-tune, update the parameters in core/modem.py or")
    print("  pass --baud, --mark, --space flags to the CLI/analysis tools.")
    print()


def _save_plots(samples, sample_rate, freqs, power, mark_freq, space_freq, save_dir):
    """Save waveform and spectrogram plots."""
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not available — skipping plot generation)")
        return

    os.makedirs(save_dir, exist_ok=True)

    # Waveform
    fig, ax = plt.subplots(figsize=(12, 3))
    t = np.arange(len(samples)) / sample_rate
    ax.plot(t, samples, linewidth=0.3, color='#00D4FF')
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Amplitude')
    ax.set_title('Recorded Waveform')
    ax.set_ylim(-1.1, 1.1)
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, 'waveform.png'), dpi=150)
    plt.close(fig)
    print(f"  Saved: {save_dir}/waveform.png")

    # Spectrogram
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.specgram(samples, NFFT=1024, Fs=sample_rate, noverlap=512, cmap='inferno')
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Frequency (Hz)')
    ax.set_title('Spectrogram')
    ax.set_ylim(0, 4000)
    ax.axhline(y=mark_freq, color='#00FF88', linestyle='--', alpha=0.5, label=f'Mark ({mark_freq} Hz)')
    ax.axhline(y=space_freq, color='#FF6B6B', linestyle='--', alpha=0.5, label=f'Space ({space_freq} Hz)')
    ax.legend(loc='upper right', fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, 'spectrogram.png'), dpi=150)
    plt.close(fig)
    print(f"  Saved: {save_dir}/spectrogram.png")

    # Power spectrum
    fig, ax = plt.subplots(figsize=(12, 4))
    passband_mask = freqs < 5000
    ax.semilogy(freqs[passband_mask], power[passband_mask] + 1e-10, linewidth=0.5, color='#7B68EE')
    ax.axvline(x=mark_freq, color='#00FF88', linestyle='--', alpha=0.7, label=f'Mark ({mark_freq} Hz)')
    ax.axvline(x=space_freq, color='#FF6B6B', linestyle='--', alpha=0.7, label=f'Space ({space_freq} Hz)')
    ax.axvspan(300, 3400, alpha=0.1, color='yellow', label='Telephone passband')
    ax.set_xlabel('Frequency (Hz)')
    ax.set_ylabel('Power')
    ax.set_title('Power Spectrum')
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, 'power_spectrum.png'), dpi=150)
    plt.close(fig)
    print(f"  Saved: {save_dir}/power_spectrum.png")


def main():
    parser = argparse.ArgumentParser(description='Analyse real-call WAV recordings')
    parser.add_argument('wavfile', type=str, help='Path to the WAV recording')
    parser.add_argument('--baud', type=int, default=DEFAULT_BAUD_RATE,
                        help=f'Baud rate (default: {DEFAULT_BAUD_RATE})')
    parser.add_argument('--mark', type=float, default=DEFAULT_FREQ_MARK,
                        help=f'Mark frequency Hz (default: {DEFAULT_FREQ_MARK})')
    parser.add_argument('--space', type=float, default=DEFAULT_FREQ_SPACE,
                        help=f'Space frequency Hz (default: {DEFAULT_FREQ_SPACE})')
    parser.add_argument('--no-calibration', action='store_true',
                        help='Skip calibration tone stripping')
    parser.add_argument('--save-plots', type=str, default=None,
                        help='Directory to save analysis plots')

    args = parser.parse_args()

    if not os.path.exists(args.wavfile):
        print(f"Error: File not found: {args.wavfile}")
        sys.exit(1)

    analyse_recording(
        args.wavfile,
        baud_rate=args.baud,
        mark_freq=args.mark,
        space_freq=args.space,
        use_calibration=not args.no_calibration,
        save_dir=args.save_plots,
    )


if __name__ == '__main__':
    main()
