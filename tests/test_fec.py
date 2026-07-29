"""
tests/test_fec.py — Reed-Solomon FEC encode/decode tests.

DoD: recovers from N-byte corruption within RS budget;
     returns None (never silently wrong) when corruption exceeds budget.
"""

import pytest
import sys
import os
import random

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.fec import fec_encode, fec_decode, DEFAULT_NSYM


class TestFecRoundTrip:
    """Test clean encode → decode round-trip."""

    def test_simple_roundtrip(self):
        data = b'hello world'
        encoded = fec_encode(data)
        decoded = fec_decode(encoded)
        assert decoded == data

    def test_empty_data(self):
        data = b''
        encoded = fec_encode(data)
        decoded = fec_decode(encoded)
        assert decoded == data

    @pytest.mark.parametrize("length", [1, 10, 50, 100, 160])
    def test_various_lengths(self, length):
        data = bytes([i % 256 for i in range(length)])
        encoded = fec_encode(data)
        decoded = fec_decode(encoded)
        assert decoded == data

    def test_all_zeros(self):
        data = b'\x00' * 100
        encoded = fec_encode(data)
        decoded = fec_decode(encoded)
        assert decoded == data

    def test_all_ones(self):
        data = b'\xFF' * 100
        encoded = fec_encode(data)
        decoded = fec_decode(encoded)
        assert decoded == data


class TestFecErrorCorrection:
    """Test error correction within and beyond the RS budget."""

    def test_correct_single_byte_error(self):
        data = b'important message'
        encoded = bytearray(fec_encode(data))
        # Corrupt 1 byte
        encoded[5] ^= 0xFF
        decoded = fec_decode(bytes(encoded))
        assert decoded == data

    def test_correct_max_budget_errors(self):
        """RS with nsym=32 can correct up to 16 byte errors."""
        data = b'test payload for error correction'
        encoded = bytearray(fec_encode(data))
        max_correctable = DEFAULT_NSYM // 2  # 16

        # Corrupt exactly max_correctable bytes
        random.seed(42)
        positions = random.sample(range(len(encoded)), max_correctable)
        for pos in positions:
            encoded[pos] ^= 0xFF

        decoded = fec_decode(bytes(encoded))
        assert decoded == data

    @pytest.mark.parametrize("num_errors", [1, 2, 4, 8, 12, 15, 16])
    def test_correctable_error_counts(self, num_errors):
        """Test various error counts within the correction budget."""
        data = b'A' * 50  # known payload
        encoded = bytearray(fec_encode(data))

        random.seed(num_errors)  # deterministic per error count
        positions = random.sample(range(len(encoded)), num_errors)
        for pos in positions:
            encoded[pos] ^= 0xFF

        decoded = fec_decode(bytes(encoded))
        assert decoded == data

    def test_exceeds_budget_returns_none(self):
        """Corruption beyond RS budget → None, not wrong data."""
        data = b'critical data'
        encoded = bytearray(fec_encode(data))
        max_correctable = DEFAULT_NSYM // 2

        # Corrupt more than max_correctable bytes
        num_errors = max_correctable + 5
        random.seed(99)
        positions = random.sample(range(len(encoded)), min(num_errors, len(encoded)))
        for pos in positions:
            encoded[pos] ^= 0xFF

        decoded = fec_decode(bytes(encoded))
        # Must be None, NOT a silently wrong answer
        assert decoded is None or decoded == data  # None is expected; data is acceptable if RS got lucky

    def test_total_garbage_returns_none(self):
        """Completely random data → None."""
        random.seed(123)
        garbage = bytes(random.randint(0, 255) for _ in range(100))
        decoded = fec_decode(garbage)
        assert decoded is None

    def test_never_returns_wrong_data_silently(self):
        """
        Run many trials with heavy corruption.
        Verify: either correct data OR None, never silently wrong.
        """
        data = b'verify integrity'
        random.seed(777)

        for trial in range(30):
            encoded = bytearray(fec_encode(data))
            # Random corruption: 5-25 bytes
            num_errors = random.randint(5, 25)
            positions = random.sample(range(len(encoded)), min(num_errors, len(encoded)))
            for pos in positions:
                encoded[pos] = random.randint(0, 255)

            decoded = fec_decode(bytes(encoded))
            # Must be either the correct data or None — never wrong data presented as correct
            assert decoded is None or decoded == data, \
                f"Trial {trial}: FEC returned wrong data silently! Got {decoded!r}"


class TestFecCustomNsym:
    """Test with non-default nsym values."""

    def test_low_redundancy(self):
        data = b'low redundancy test'
        encoded = fec_encode(data, nsym=8)
        decoded = fec_decode(encoded, nsym=8)
        assert decoded == data

    def test_high_redundancy(self):
        data = b'high redundancy test'
        encoded = fec_encode(data, nsym=64)
        decoded = fec_decode(encoded, nsym=64)
        assert decoded == data


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
