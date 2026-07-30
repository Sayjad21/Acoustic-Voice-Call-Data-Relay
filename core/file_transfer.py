"""
core/file_transfer.py — Chunked transfer of arbitrary files over the frame/FEC/FSK
pipeline, plus auto-detecting decode (single message vs. chunked file).

A single frame caps out at MAX_PAYLOAD_SIZE (160 bytes). A real file is
usually bigger, so this splits it into fixed-size chunks (each one an
independent frame -> FEC -> FSK block) and reassembles them on decode.

Every chunk is padded to the same size, so decode can slice the recording
at fixed sample offsets instead of re-searching for each chunk's sync word.
This only holds for audio that hasn't been re-recorded acoustically (timing
would drift) — fine for the file-to-file / upload-and-decode demo path this
was built for.

Pure logic — operates on numpy sample arrays and bytes, no file I/O.
"""

import struct
import math
from typing import Callable, Optional, Tuple, List, Dict, Any

import numpy as np

from core.framing import (
    frame, unframe, MAX_PAYLOAD_SIZE,
    MSG_TYPE_TEXT, MSG_TYPE_GPS, MSG_TYPE_EMERGENCY, MSG_TYPE_FILE,
)
from core.fec import fec_encode, fec_decode
from core.modem import (
    modulate, demodulate, bytes_to_bits, bits_to_bytes,
    DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE, PREAMBLE_BITS, SYNC_WORD,
)

CHUNK_HEADER_FMT = '>HHH'                              # chunk_index, total_chunks, valid_bytes
CHUNK_HEADER_SIZE = struct.calcsize(CHUNK_HEADER_FMT)  # 6 bytes
CHUNK_DATA_SIZE = MAX_PAYLOAD_SIZE - CHUNK_HEADER_SIZE  # 154 bytes of real data/chunk
GAP_SECONDS = 0.05                                     # silence between chunks, avoids a phase-jump click

# Every chunk pads its payload to MAX_PAYLOAD_SIZE, so the FEC-encoded size
# (and therefore the transmitted bit count) is identical for every chunk.
_FRAMED_LEN = 2 + 3 + MAX_PAYLOAD_SIZE + 2   # sync + header + payload + crc
_FEC_LEN = _FRAMED_LEN + 32                  # + default RS nsym parity
CHUNK_DATA_BITS = _FEC_LEN * 8
CHUNK_BLOCK_BITS = len(PREAMBLE_BITS) + len(SYNC_WORD) + CHUNK_DATA_BITS

ProgressCallback = Optional[Callable[[int, int, str], None]]

_MSG_TYPE_NAMES = {
    MSG_TYPE_TEXT: 'text',
    MSG_TYPE_GPS: 'gps',
    MSG_TYPE_EMERGENCY: 'emergency',
    MSG_TYPE_FILE: 'file',
}


def chunks_needed(data_len: int) -> int:
    """Number of chunks a file of this size splits into."""
    return max(1, math.ceil(data_len / CHUNK_DATA_SIZE))


def estimate_seconds(total_chunks: int, baud_rate: int = DEFAULT_BAUD_RATE) -> float:
    """Estimated transmission time for a chunked file, in seconds."""
    per_chunk = CHUNK_BLOCK_BITS / baud_rate + GAP_SECONDS
    return total_chunks * per_chunk


def encode_file_to_waveform(
    data: bytes,
    baud_rate: int = DEFAULT_BAUD_RATE,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    progress_cb: ProgressCallback = None,
) -> np.ndarray:
    """
    Encode arbitrary bytes into a waveform, chunked as needed.

    progress_cb(chunk_index_1based, total_chunks, status_str), called once
    per chunk as it's modulated.

    Returns:
        Float32 numpy waveform (no calibration tone — caller adds if needed).
    """
    total_chunks = chunks_needed(len(data))
    gap = np.zeros(int(GAP_SECONDS * sample_rate), dtype=np.float32)
    parts = []

    for i in range(total_chunks):
        start = i * CHUNK_DATA_SIZE
        chunk_data = data[start:start + CHUNK_DATA_SIZE]
        valid_bytes = len(chunk_data)
        padded = chunk_data + b'\x00' * (CHUNK_DATA_SIZE - valid_bytes)

        header = struct.pack(CHUNK_HEADER_FMT, i, total_chunks, valid_bytes)
        payload = header + padded
        assert len(payload) == MAX_PAYLOAD_SIZE

        framed = frame(payload, msg_type=MSG_TYPE_FILE)
        fec_bytes = fec_encode(framed)
        bits = bytes_to_bits(fec_bytes)
        chunk_wave = modulate(bits, sample_rate=sample_rate, baud_rate=baud_rate)

        parts.append(chunk_wave)
        parts.append(gap)

        if progress_cb:
            progress_cb(i + 1, total_chunks, f"{valid_bytes} bytes")

    return np.concatenate(parts)


def decode_chunked_file(
    samples: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
    progress_cb: ProgressCallback = None,
) -> Tuple[Optional[bytes], List[Dict[str, Any]]]:
    """
    Reassemble a chunked file from a waveform, slicing at fixed offsets.

    Returns:
        (reassembled_bytes_or_None, list of per-slot status dicts).
        None if any chunk is missing/uncorrectable — never returns a
        partial/corrupted file silently.
    """
    samples_per_bit = int(sample_rate / baud_rate)
    chunk_block_samples = CHUNK_BLOCK_BITS * samples_per_bit
    gap_samples = int(GAP_SECONDS * sample_rate)

    chunks: Dict[int, bytes] = {}
    total_chunks = None
    statuses: List[Dict[str, Any]] = []
    offset = 0
    slot = 0

    while offset + chunk_block_samples <= len(samples):
        window = samples[offset:offset + chunk_block_samples]
        bits = demodulate(window, sample_rate=sample_rate, baud_rate=baud_rate)

        status = {'slot': slot, 'ok': False, 'reason': None}

        if bits is None:
            status['reason'] = 'sync not found'
        else:
            recovered_bytes = bits_to_bytes(bits[:CHUNK_DATA_BITS])
            decoded = fec_decode(recovered_bytes)
            if decoded is None:
                status['reason'] = 'FEC decode error'
            else:
                payload, msg_type, ok = unframe(decoded)
                if not ok:
                    status['reason'] = 'CRC mismatch'
                else:
                    idx, total, valid = struct.unpack(CHUNK_HEADER_FMT, payload[:CHUNK_HEADER_SIZE])
                    chunk_data = payload[CHUNK_HEADER_SIZE:CHUNK_HEADER_SIZE + valid]
                    chunks[idx] = chunk_data
                    total_chunks = total
                    status.update(ok=True, index=idx, total=total, valid_bytes=valid)

        statuses.append(status)
        if progress_cb:
            progress_cb(slot + 1, total_chunks or slot + 1, status.get('reason') or 'ok')

        offset += chunk_block_samples + gap_samples
        slot += 1
        if total_chunks is not None and slot >= total_chunks:
            break

    if total_chunks is None:
        return None, statuses

    missing = [idx for idx in range(total_chunks) if idx not in chunks]
    if missing:
        return None, statuses

    return b''.join(chunks[idx] for idx in range(total_chunks)), statuses


def decode_single_frame(
    samples: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
) -> Tuple[bytes, int, bool]:
    """Decode assuming the whole buffer is exactly one frame (text/gps/emergency)."""
    bits = demodulate(samples, sample_rate=sample_rate, baud_rate=baud_rate)
    if bits is None:
        return (b'', 0, False)
    recovered_bytes = bits_to_bytes(bits)
    decoded = fec_decode(recovered_bytes)
    if decoded is None:
        return (b'', 0, False)
    return unframe(decoded)


def detect_and_decode(
    samples: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    baud_rate: int = DEFAULT_BAUD_RATE,
    progress_cb: ProgressCallback = None,
) -> Dict[str, Any]:
    """
    Auto-detect and decode whatever's in the recording: a chunked file, or a
    single text/GPS/emergency frame.

    Peeks at the first chunk-sized window; if it looks like a MSG_TYPE_FILE
    frame, does full multi-chunk reassembly. Otherwise falls back to
    single-frame decode.

    Returns a dict with at least {'kind': ...}:
        kind='file'      -> {'data': bytes, 'chunk_status': [...]}
        kind='text'/'gps'/'emergency' -> {'payload': bytes}
        kind='fail'      -> decode failed entirely
    """
    samples_per_bit = int(sample_rate / baud_rate)
    chunk_block_samples = CHUNK_BLOCK_BITS * samples_per_bit

    if len(samples) >= chunk_block_samples:
        window = samples[:chunk_block_samples]
        bits = demodulate(window, sample_rate=sample_rate, baud_rate=baud_rate)
        if bits is not None:
            recovered_bytes = bits_to_bytes(bits[:CHUNK_DATA_BITS])
            decoded = fec_decode(recovered_bytes)
            if decoded is not None:
                payload, msg_type, ok = unframe(decoded)
                if ok and msg_type == MSG_TYPE_FILE:
                    data, chunk_status = decode_chunked_file(samples, sample_rate, baud_rate, progress_cb)
                    if data is None:
                        return {'kind': 'fail', 'reason': 'incomplete file — some chunks failed', 'chunk_status': chunk_status}
                    return {'kind': 'file', 'data': data, 'chunk_status': chunk_status, 'msg_type': msg_type}

    payload, msg_type, ok = decode_single_frame(samples, sample_rate, baud_rate)
    if not ok:
        return {'kind': 'fail', 'reason': 'no valid frame decoded'}

    kind = _MSG_TYPE_NAMES.get(msg_type, 'unknown')
    return {'kind': kind, 'payload': payload, 'msg_type': msg_type}
