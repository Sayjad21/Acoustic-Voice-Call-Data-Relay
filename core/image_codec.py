"""
core/image_codec.py — Optional lossy downsample codec for images that don't
fit the acoustic relay's tiny per-chunk budget.

core/file_transfer.py sends arbitrary bytes unmodified — a real photo is
usually far too big (each 160-byte chunk costs ~33s at 50 baud). This module
is an opt-in preprocessing step: shrink an image down to a 1-bit thumbnail
that fits a byte budget, tag it with a magic header, and reconstruct a
(blocky, lossy) viewable PNG on the other end.

This is real information loss — nearest-neighbor upsampling recreates pixel
dimensions for viewing, it does not recover lost detail. Only used when the
plain file doesn't fit the requested time budget (or the caller asks for it
explicitly).
"""

import io
import struct
from typing import Optional, Tuple

import numpy as np

MAGIC = b'ICD1'
_HEADER_FMT = '>4sHHB'
_HEADER_SIZE = struct.calcsize(_HEADER_FMT)  # 9 bytes


def looks_like_image(data: bytes) -> bool:
    """Quick sniff for common image formats."""
    return (
        data.startswith(b'\x89PNG\r\n\x1a\n')
        or data.startswith(b'\xff\xd8\xff')
        or data.startswith(b'BM')
        or data.startswith(b'GIF87a')
        or data.startswith(b'GIF89a')
    )


def is_downsampled_format(data: bytes) -> bool:
    """Whether this byte blob is our tagged compact-thumbnail format."""
    return data[:4] == MAGIC


def _load_grayscale(data: bytes) -> Optional[np.ndarray]:
    try:
        import matplotlib.pyplot as plt
        arr = plt.imread(io.BytesIO(data))
    except Exception:
        return None
    if arr.ndim == 3:
        arr = arr[..., :3].mean(axis=2)
    return arr


def encode_downsampled(data: bytes, max_bytes: int) -> Optional[bytes]:
    """
    Shrink an image to fit max_bytes (header included) as a 1-bit thumbnail,
    preserving aspect ratio.

    Returns the compact tagged blob (not a real image file — feed it to
    core.file_transfer.encode_file_to_waveform() like any other file), or
    None if data isn't a loadable image or max_bytes is too small for even
    a 1x1 thumbnail.
    """
    gray = _load_grayscale(data)
    if gray is None:
        return None

    budget_bits = (max_bytes - _HEADER_SIZE) * 8
    if budget_bits < 1:
        return None

    h, w = gray.shape
    aspect = w / h

    height = max(1, int(round((budget_bits / aspect) ** 0.5)))
    width = max(1, int(round(height * aspect)))
    while width * height > budget_bits and height > 1:
        height -= 1
        width = max(1, int(round(height * aspect)))
    while width * height > budget_bits and width > 1:
        width -= 1
    if width * height > budget_bits:
        return None

    ys = (np.arange(height) * h / height).astype(int).clip(0, h - 1)
    xs = (np.arange(width) * w / width).astype(int).clip(0, w - 1)
    small = gray[ys][:, xs]
    bw = (small > small.mean()).astype(np.uint8)

    packed = np.packbits(bw.flatten()).tobytes()
    header = struct.pack(_HEADER_FMT, MAGIC, width, height, 0)
    result = header + packed
    assert len(result) <= max_bytes
    return result


def decode_downsampled(data: bytes, upscale_target: int = 320) -> Optional[Tuple[bytes, int, int]]:
    """
    Reconstruct a viewable (upsampled, still 1-bit-blocky) PNG from a compact
    downsampled blob.

    Returns (png_bytes, thumbnail_width, thumbnail_height), or None if data
    isn't tagged with our magic header.
    """
    if not is_downsampled_format(data):
        return None

    _magic, width, height, _mode = struct.unpack(_HEADER_FMT, data[:_HEADER_SIZE])
    bits = np.unpackbits(np.frombuffer(data[_HEADER_SIZE:], dtype=np.uint8))
    bits = bits[:width * height]
    bitmap = bits.reshape(height, width)

    scale = max(1, upscale_target // max(width, height))
    upscaled = np.kron(bitmap, np.ones((scale, scale), dtype=np.uint8))

    import matplotlib.pyplot as plt
    buf = io.BytesIO()
    plt.imsave(buf, upscaled, cmap='gray')
    return buf.getvalue(), width, height
