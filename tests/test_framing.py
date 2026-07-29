"""
tests/test_framing.py — Round-trip and corruption tests for the framing module.

DoD: round-trip identity for payloads 1–160 bytes; corrupted input → ok=False, never throws.
"""

import pytest
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.framing import frame, unframe, MAX_PAYLOAD_SIZE, MSG_TYPE_TEXT, MSG_TYPE_GPS, MSG_TYPE_EMERGENCY


class TestFramingRoundTrip:
    """Test that frame → unframe recovers the original payload."""

    def test_single_byte_payload(self):
        payload = b'\x42'
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == payload
        assert msg_type == MSG_TYPE_TEXT

    def test_max_payload(self):
        payload = bytes(range(256)) * (MAX_PAYLOAD_SIZE // 256) + bytes(range(MAX_PAYLOAD_SIZE % 256))
        payload = payload[:MAX_PAYLOAD_SIZE]
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == payload

    @pytest.mark.parametrize("length", [1, 2, 10, 50, 100, 140, 160])
    def test_various_payload_lengths(self, length):
        payload = bytes([i % 256 for i in range(length)])
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == payload

    def test_all_zeros_payload(self):
        payload = b'\x00' * 100
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == payload

    def test_all_ones_payload(self):
        payload = b'\xFF' * 100
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == payload

    def test_utf8_text_payload(self):
        payload = "safe, at shelter B".encode('utf-8')
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered.decode('utf-8') == "safe, at shelter B"

    def test_msg_type_gps(self):
        payload = b'23.8103,90.4125'
        framed = frame(payload, msg_type=MSG_TYPE_GPS)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert msg_type == MSG_TYPE_GPS
        assert recovered == payload

    def test_msg_type_emergency(self):
        payload = b'\x01'  # emergency code
        framed = frame(payload, msg_type=MSG_TYPE_EMERGENCY)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert msg_type == MSG_TYPE_EMERGENCY


class TestFramingCorruption:
    """Test that corrupted frames return ok=False, never throw."""

    def test_corrupted_payload_byte(self):
        payload = b'hello world'
        framed = bytearray(frame(payload))
        # Flip a bit in the payload area
        framed[6] ^= 0xFF
        recovered, msg_type, ok = unframe(bytes(framed))
        assert ok is False

    def test_corrupted_crc(self):
        payload = b'test data'
        framed = bytearray(frame(payload))
        # Corrupt the CRC (last 2 bytes)
        framed[-1] ^= 0xFF
        recovered, msg_type, ok = unframe(bytes(framed))
        assert ok is False

    def test_corrupted_sync(self):
        payload = b'test'
        framed = bytearray(frame(payload))
        framed[0] = 0x00
        recovered, msg_type, ok = unframe(bytes(framed))
        assert ok is False

    def test_truncated_frame(self):
        payload = b'test data'
        framed = frame(payload)
        # Truncate
        recovered, msg_type, ok = unframe(framed[:5])
        assert ok is False

    def test_empty_input(self):
        recovered, msg_type, ok = unframe(b'')
        assert ok is False

    def test_random_garbage(self):
        import random
        random.seed(42)
        for _ in range(20):
            garbage = bytes(random.randint(0, 255) for _ in range(random.randint(1, 50)))
            recovered, msg_type, ok = unframe(garbage)
            assert ok is False  # Should never claim success on garbage

    def test_corrupted_length_field(self):
        payload = b'hello'
        framed = bytearray(frame(payload))
        # Corrupt length to claim much larger payload
        framed[2] = 0xFF
        framed[3] = 0xFF
        recovered, msg_type, ok = unframe(bytes(framed))
        assert ok is False


class TestFramingEdgeCases:
    """Edge cases and error handling."""

    def test_payload_too_long_raises(self):
        with pytest.raises(ValueError, match="Payload too long"):
            frame(b'\x00' * (MAX_PAYLOAD_SIZE + 1))

    def test_empty_payload(self):
        payload = b''
        framed = frame(payload)
        recovered, msg_type, ok = unframe(framed)
        assert ok is True
        assert recovered == b''


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
