"""
core/framing.py — Frame/unframe payloads with header + CRC16

Frame format:
  [SYNC (2 bytes)] [LENGTH (2 bytes, big-endian)] [MSG_TYPE (1 byte)] [PAYLOAD (N bytes)] [CRC16 (2 bytes)]

- SYNC: 0xAA 0x55 — helps receiver detect frame start
- LENGTH: payload length (0–65535, though practical max is ~160 bytes)
- MSG_TYPE: 0x01=text, 0x02=GPS, 0x03=emergency code, 0x04=file chunk (extensible)
- CRC16: CRC-CCITT over LENGTH + MSG_TYPE + PAYLOAD
"""

import struct

# Frame constants
SYNC_BYTES = b'\xAA\x55'
MSG_TYPE_TEXT = 0x01
MSG_TYPE_GPS = 0x02
MSG_TYPE_EMERGENCY = 0x03
MSG_TYPE_FILE = 0x04

# Maximum payload size (SMS-length parity)
MAX_PAYLOAD_SIZE = 160


def _crc16_ccitt(data: bytes, poly: int = 0x1021, init: int = 0xFFFF) -> int:
    """Compute CRC-CCITT (XModem) over data."""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ poly
            else:
                crc = crc << 1
            crc &= 0xFFFF
    return crc


def frame(payload: bytes, msg_type: int = MSG_TYPE_TEXT) -> bytes:
    """
    Frame a payload with sync, header, and CRC16.

    Args:
        payload: Raw payload bytes (max 160 bytes).
        msg_type: Message type byte (0x01=text, 0x02=GPS, 0x03=emergency).

    Returns:
        Complete frame bytes ready for FEC encoding and modulation.

    Raises:
        ValueError: If payload exceeds MAX_PAYLOAD_SIZE.
    """
    if len(payload) > MAX_PAYLOAD_SIZE:
        raise ValueError(
            f"Payload too long: {len(payload)} bytes (max {MAX_PAYLOAD_SIZE}). "
            f"This system is designed for short messages only."
        )

    length = len(payload)
    # Header: length (2 bytes big-endian) + msg_type (1 byte)
    header = struct.pack('>HB', length, msg_type)
    # CRC over header + payload
    crc_data = header + payload
    crc = _crc16_ccitt(crc_data)
    crc_bytes = struct.pack('>H', crc)

    return SYNC_BYTES + header + payload + crc_bytes


def unframe(data: bytes) -> tuple:
    """
    Unframe data: validate sync, extract payload, check CRC16.

    Args:
        data: Raw frame bytes.

    Returns:
        Tuple of (payload: bytes, msg_type: int, ok: bool).
        On any error, returns (b'', 0, False) — never throws.
    """
    try:
        # Minimum frame size: 2 (sync) + 2 (length) + 1 (msg_type) + 0 (payload) + 2 (crc) = 7
        if len(data) < 7:
            return (b'', 0, False)

        # Check sync
        if data[:2] != SYNC_BYTES:
            return (b'', 0, False)

        # Parse header
        length, msg_type = struct.unpack('>HB', data[2:5])

        # Check we have enough data
        expected_total = 2 + 2 + 1 + length + 2  # sync + length + msg_type + payload + crc
        if len(data) < expected_total:
            return (b'', 0, False)

        # Extract payload and CRC
        payload = data[5:5 + length]
        received_crc = struct.unpack('>H', data[5 + length:5 + length + 2])[0]

        # Verify CRC over header + payload
        header = data[2:5]
        computed_crc = _crc16_ccitt(header + payload)

        if received_crc != computed_crc:
            return (b'', 0, False)

        return (payload, msg_type, True)

    except Exception:
        # Never throw — any parse error returns failure
        return (b'', 0, False)
