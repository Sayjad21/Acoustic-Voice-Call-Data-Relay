"""
tests/test_modem_roundtrip.py — Clean FSK modulate/demodulate round-trip tests.

DoD: demodulate(modulate(bits)) == bits for randomized bit sequences,
     100% pass over ≥50 trials, no channel impairment.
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
    DEFAULT_FREQ_MARK, DEFAULT_FREQ_SPACE,
)

import numpy as np


class TestModemCleanRoundTrip:
    """Test modulate → demodulate with no channel impairment."""

    def test_simple_bits(self):
        bits = [1, 0, 1, 1, 0, 0, 1, 0]
        waveform = modulate(bits)
        recovered = demodulate(waveform)
        assert recovered is not None
        assert recovered[:len(bits)] == bits

    def test_all_ones(self):
        bits = [1] * 16
        waveform = modulate(bits)
        recovered = demodulate(waveform)
        assert recovered is not None
        assert recovered[:len(bits)] == bits

    def test_all_zeros(self):
        bits = [0] * 16
        waveform = modulate(bits)
        recovered = demodulate(waveform)
        assert recovered is not None
        assert recovered[:len(bits)] == bits

    def test_alternating_bits(self):
        bits = [1, 0] * 20
        waveform = modulate(bits)
        recovered = demodulate(waveform)
        assert recovered is not None
        assert recovered[:len(bits)] == bits

    @pytest.mark.parametrize("trial", range(50))
    def test_random_bits_50_trials(self, trial):
        """
        DoD requirement: 100% pass over ≥50 trials with random bit sequences.
        """
        random.seed(trial)
        length = random.randint(8, 128)
        bits = [random.randint(0, 1) for _ in range(length)]

        waveform = modulate(bits)
        recovered = demodulate(waveform)

        assert recovered is not None, f"Trial {trial}: sync not found"
        assert recovered[:len(bits)] == bits, \
            f"Trial {trial}: bit mismatch at length {length}"

    def test_byte_roundtrip_text(self):
        """Round-trip a text string through bytes → bits → modulate → demodulate → bits → bytes."""
        text = "safe, at shelter B"
        data = text.encode('utf-8')
        bits = bytes_to_bits(data)

        waveform = modulate(bits)
        recovered_bits = demodulate(waveform)

        assert recovered_bits is not None
        recovered_bytes = bits_to_bytes(recovered_bits[:len(bits)])
        assert recovered_bytes == data

    def test_byte_roundtrip_binary(self):
        """Round-trip arbitrary binary data."""
        data = bytes(range(256))
        bits = bytes_to_bits(data)

        waveform = modulate(bits)
        recovered_bits = demodulate(waveform)

        assert recovered_bits is not None
        recovered_bytes = bits_to_bytes(recovered_bits[:len(bits)])
        assert recovered_bytes == data


class TestModemWaveformProperties:
    """Verify properties of the modulated waveform."""

    def test_output_is_float32(self):
        bits = [1, 0, 1, 0]
        waveform = modulate(bits)
        assert waveform.dtype == np.float32

    def test_amplitude_within_range(self):
        bits = [1, 0, 1, 1, 0, 0]
        waveform = modulate(bits, amplitude=0.8)
        assert np.max(np.abs(waveform)) <= 1.0

    def test_correct_sample_count(self):
        bits = [1, 0, 1, 0]
        waveform = modulate(bits, add_preamble=False)
        expected_samples = len(bits) * (DEFAULT_SAMPLE_RATE // DEFAULT_BAUD_RATE)
        assert len(waveform) == expected_samples

    def test_frequency_content_mark(self):
        """Verify mark tone (bit=1) has energy at freq_mark."""
        bits = [1] * 10
        waveform = modulate(bits, add_preamble=False)

        # FFT analysis
        fft = np.abs(np.fft.rfft(waveform))
        freqs = np.fft.rfftfreq(len(waveform), 1.0 / DEFAULT_SAMPLE_RATE)

        # Find peak frequency
        peak_idx = np.argmax(fft)
        peak_freq = freqs[peak_idx]

        # Should be close to freq_mark (600 Hz)
        assert abs(peak_freq - DEFAULT_FREQ_MARK) < 20, \
            f"Expected peak near {DEFAULT_FREQ_MARK} Hz, got {peak_freq} Hz"

    def test_frequency_content_space(self):
        """Verify space tone (bit=0) has energy at freq_space."""
        bits = [0] * 10
        waveform = modulate(bits, add_preamble=False)

        fft = np.abs(np.fft.rfft(waveform))
        freqs = np.fft.rfftfreq(len(waveform), 1.0 / DEFAULT_SAMPLE_RATE)

        peak_idx = np.argmax(fft)
        peak_freq = freqs[peak_idx]

        assert abs(peak_freq - DEFAULT_FREQ_SPACE) < 20, \
            f"Expected peak near {DEFAULT_FREQ_SPACE} Hz, got {peak_freq} Hz"


class TestModemNoPreamble:
    """Test modulate/demodulate without preamble for raw bit-level testing."""

    def test_no_preamble_roundtrip(self):
        bits = [1, 0, 1, 1, 0, 0, 1, 0]
        waveform = modulate(bits, add_preamble=False)
        recovered = demodulate(waveform, expect_preamble=False)
        assert recovered == bits


class TestBitByteConversion:
    """Test bytes_to_bits and bits_to_bytes utilities."""

    def test_roundtrip(self):
        data = b'\xAB\xCD\xEF'
        bits = bytes_to_bits(data)
        assert len(bits) == 24
        recovered = bits_to_bytes(bits)
        assert recovered == data

    def test_single_byte(self):
        data = b'\x00'
        bits = bytes_to_bits(data)
        assert bits == [0, 0, 0, 0, 0, 0, 0, 0]

    def test_all_ones_byte(self):
        data = b'\xFF'
        bits = bytes_to_bits(data)
        assert bits == [1, 1, 1, 1, 1, 1, 1, 1]


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
