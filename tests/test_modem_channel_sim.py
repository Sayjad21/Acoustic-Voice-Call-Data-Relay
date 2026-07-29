"""
tests/test_modem_channel_sim.py — FSK round-trip through simulated impaired channel.

Tests modulate → channel_sim → demodulate to verify the system works
under realistic telephone-channel conditions.
"""

import pytest
import sys
import os
import random

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.modem import (
    modulate, demodulate,
    bytes_to_bits, bits_to_bytes,
    DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE,
)
from core.channel_sim import simulate_channel, bandpass_filter, add_noise, resample_to_narrowband
from core.framing import frame, unframe
from core.fec import fec_encode, fec_decode

import numpy as np


def compute_ber(original_bits, recovered_bits):
    """Compute bit error rate between two bit sequences."""
    min_len = min(len(original_bits), len(recovered_bits))
    if min_len == 0:
        return 1.0
    errors = sum(a != b for a, b in zip(original_bits[:min_len], recovered_bits[:min_len]))
    return errors / min_len


class TestChannelSimComponents:
    """Test individual channel impairment components."""

    def test_bandpass_preserves_in_band(self):
        """Signal within 300-3400 Hz should survive bandpass filtering."""
        bits = [1, 0] * 20
        waveform = modulate(bits, add_preamble=False)
        filtered = bandpass_filter(waveform, DEFAULT_SAMPLE_RATE)
        # Energy should be mostly preserved (in-band signal)
        original_power = np.mean(waveform ** 2)
        filtered_power = np.mean(filtered ** 2)
        # Allow some loss at band edges, but most energy should survive
        assert filtered_power > original_power * 0.3

    def test_noise_at_high_snr(self):
        """High SNR (40 dB) should barely affect the signal."""
        bits = [1, 0, 1, 1, 0, 0, 1, 0] * 4
        waveform = modulate(bits, add_preamble=False)
        noisy = add_noise(waveform, snr_db=40.0, seed=42)
        # Signal should be nearly identical
        correlation = np.corrcoef(waveform, noisy[:len(waveform)])[0, 1]
        assert correlation > 0.99

    def test_resample_preserves_low_freq(self):
        """Narrowband resampling should preserve low-frequency content."""
        bits = [1, 0] * 10
        waveform = modulate(bits, add_preamble=False)
        resampled = resample_to_narrowband(waveform, DEFAULT_SAMPLE_RATE, 8000)
        # Should have roughly the same length after round-trip
        assert abs(len(resampled) - len(waveform)) < 100


class TestFullChannelRoundTrip:
    """Test complete modulate → channel → demodulate round-trip."""

    def test_clean_channel_high_snr(self):
        """High SNR (30 dB) channel should give 0% BER."""
        bits = [1, 0, 1, 1, 0, 0, 1, 0] * 8
        waveform = modulate(bits)
        impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=30.0, seed=42)
        recovered = demodulate(impaired)

        assert recovered is not None, "Sync not found through clean channel"
        ber = compute_ber(bits, recovered)
        assert ber == 0.0, f"BER={ber:.4f} on clean channel (expected 0.0)"

    @pytest.mark.parametrize("seed", range(10))
    def test_moderate_snr_multiple_seeds(self, seed):
        """Moderate SNR (25 dB) should still yield 0% BER with our robust parameters."""
        text = "SOS"
        data = text.encode('utf-8')
        bits = bytes_to_bits(data)

        waveform = modulate(bits)
        impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=25.0, seed=seed)
        recovered = demodulate(impaired)

        assert recovered is not None, f"Seed {seed}: sync not found"
        ber = compute_ber(bits, recovered)
        assert ber == 0.0, f"Seed {seed}: BER={ber:.4f}"

    def test_full_pipeline_with_fec(self):
        """Full pipeline: frame → FEC → modulate → channel → demodulate → FEC-decode → unframe."""
        text = "safe, at shelter B"
        payload = text.encode('utf-8')

        # Sender pipeline
        framed = frame(payload)
        fec_encoded = fec_encode(framed)
        bits = bytes_to_bits(fec_encoded)
        waveform = modulate(bits)

        # Channel
        impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=25.0, seed=42)

        # Receiver pipeline
        recovered_bits = demodulate(impaired)
        assert recovered_bits is not None, "Sync not found"

        recovered_bytes = bits_to_bytes(recovered_bits[:len(bits)])
        fec_decoded = fec_decode(recovered_bytes)
        assert fec_decoded is not None, "FEC decode failed"

        recovered_payload, msg_type, ok = unframe(fec_decoded)
        assert ok is True, "Frame validation failed"
        assert recovered_payload.decode('utf-8') == text


class TestBerMeasurement:
    """Measure BER across parameter combinations for tuning (Phase 1.6)."""

    def test_ber_table_snr_sweep(self):
        """Sweep SNR to find the operating margin."""
        text = "test payload"
        data = text.encode('utf-8')
        bits = bytes_to_bits(data)

        results = []
        for snr_db in [35, 30, 25, 20, 15, 10]:
            bers = []
            for seed in range(10):
                waveform = modulate(bits)
                impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=snr_db, seed=seed)
                recovered = demodulate(impaired)
                if recovered is None:
                    bers.append(1.0)
                else:
                    bers.append(compute_ber(bits, recovered))

            avg_ber = np.mean(bers)
            results.append((snr_db, avg_ber))
            print(f"SNR={snr_db:3d} dB → avg BER={avg_ber:.6f}")

        # At 25+ dB SNR, BER should be 0
        for snr_db, avg_ber in results:
            if snr_db >= 25:
                assert avg_ber == 0.0, f"SNR={snr_db} dB should give 0% BER, got {avg_ber:.6f}"


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])
