"""
core/fec.py — Forward Error Correction using Reed-Solomon

Wraps the `reedsolo` library to provide simple encode/decode with a
configurable error-correction budget. Default: 32 error-correction symbols,
which can correct up to 16 byte errors (nsym/2) per block.

The high redundancy is deliberate — GSM AMR vocoder distortion is severe,
and we'd rather have lower net throughput with reliable delivery than
higher throughput with silent corruption.
"""

from reedsolo import RSCodec, ReedSolomonError

# Default number of error-correction symbols
# 32 symbols → can correct up to 16 byte errors per RS block
# This is intentionally aggressive for robustness over a voice channel
DEFAULT_NSYM = 32


def make_codec(nsym: int = DEFAULT_NSYM) -> RSCodec:
    """Create a Reed-Solomon codec with the given number of ECC symbols."""
    return RSCodec(nsym)


# Module-level default codec
_default_codec = make_codec(DEFAULT_NSYM)


def fec_encode(data: bytes, nsym: int = DEFAULT_NSYM) -> bytes:
    """
    Encode data with Reed-Solomon forward error correction.

    Args:
        data: Raw data bytes to protect.
        nsym: Number of error-correction symbols (default 32).

    Returns:
        FEC-encoded bytes (data + ECC parity appended).
    """
    codec = _default_codec if nsym == DEFAULT_NSYM else make_codec(nsym)
    return bytes(codec.encode(data))


def fec_decode(data: bytes, nsym: int = DEFAULT_NSYM):
    """
    Decode FEC-protected data, correcting errors up to the RS budget.

    Args:
        data: FEC-encoded bytes.
        nsym: Number of error-correction symbols used during encoding.

    Returns:
        Corrected original data bytes, or None if corruption exceeds
        the error-correction budget. Never returns silently wrong data.
    """
    codec = _default_codec if nsym == DEFAULT_NSYM else make_codec(nsym)
    try:
        decoded = codec.decode(data)
        # reedsolo returns (data, remainder, errata_pos) or bytearray depending on version
        if isinstance(decoded, tuple):
            return bytes(decoded[0])
        return bytes(decoded)
    except ReedSolomonError:
        return None
    except Exception:
        return None
