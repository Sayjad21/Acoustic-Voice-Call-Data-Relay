#!/usr/bin/env python3
"""
scripts/file_relay.py — Send an arbitrary small file (image, whatever) over
the acoustic relay pipeline and get the exact same bytes back out.

Thin CLI wrapper around core/file_transfer.py — see that module for the
chunking protocol and its constraints (fixed-offset decode, ~33s/chunk at
default baud).

Usage:
    python scripts/file_relay.py encode myicon.png --save signal.wav
    python scripts/file_relay.py decode signal.wav --out received.png
    python scripts/file_relay.py simulate signal.wav --snr 12 --save noisy.wav
"""

import sys
import os
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

if sys.stdout.encoding is not None and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

import numpy as np

from core.file_transfer import (
    chunks_needed, estimate_seconds, encode_file_to_waveform, decode_chunked_file,
    CHUNK_DATA_SIZE, CHUNK_BLOCK_BITS, GAP_SECONDS,
)
from core.image_codec import (
    looks_like_image, is_downsampled_format, encode_downsampled, decode_downsampled,
)
from core.modem import DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE
from core.channel_sim import _write_wav
from audio.calibration import prepend_calibration, strip_calibration_and_normalize


def cmd_encode(args):
    print("+===========================================+")
    print("|  Acoustic Relay -- FILE ENCODE            |")
    print("+===========================================+")
    print()

    with open(args.input, 'rb') as f:
        data = f.read()

    original_size = len(data)
    total_chunks = chunks_needed(len(data))
    est_seconds = estimate_seconds(total_chunks, args.baud)

    if args.downsample == 'auto' and looks_like_image(data) and est_seconds > args.target_seconds:
        per_chunk_time = CHUNK_BLOCK_BITS / args.baud + GAP_SECONDS
        budget_chunks = max(1, int(args.target_seconds / per_chunk_time))
        max_bytes = budget_chunks * CHUNK_DATA_SIZE
        blob = encode_downsampled(data, max_bytes)
        if blob is not None:
            print(f"  [AUTO-DOWNSAMPLE] {original_size} bytes -> {len(blob)} bytes "
                  f"(to fit ~{args.target_seconds:.0f}s budget) — this is lossy, a thumbnail, "
                  f"not the original resolution.")
            data = blob
            total_chunks = chunks_needed(len(data))
            est_seconds = estimate_seconds(total_chunks, args.baud)
        else:
            print(f"  [AUTO-DOWNSAMPLE] Could not shrink this image to fit the budget — sending raw.")

    print(f"  Input:       {args.input} ({original_size} bytes"
          f"{f' -> downsampled to {len(data)} bytes' if len(data) != original_size else ''})")
    print(f"  Chunks:      {total_chunks} ({CHUNK_DATA_SIZE} bytes/chunk)")
    print(f"  Baud rate:   {args.baud} bps")
    print(f"  Est. audio:  {est_seconds:.1f} seconds ({est_seconds / 60:.1f} min)")
    print()

    if est_seconds > 180 and not args.force:
        print(f"  [REFUSING] Estimated transmission time is {est_seconds/60:.1f} minutes.")
        print(f"  This is meant for tiny files (small icons/logos), not photos.")
        print(f"  Pass --force to proceed anyway, or --baud to speed it up.")
        sys.exit(1)

    def progress(i, total, status):
        print(f"  Chunk {i}/{total} modulated ({status})")

    waveform = encode_file_to_waveform(data, baud_rate=args.baud, progress_cb=progress)

    if not args.no_calibration:
        waveform = prepend_calibration(waveform, DEFAULT_SAMPLE_RATE)

    duration = len(waveform) / DEFAULT_SAMPLE_RATE
    print(f"\n  Total duration: {duration:.1f} seconds")

    _write_wav(args.save, waveform, DEFAULT_SAMPLE_RATE)
    print(f"  [OK] Saved to {args.save}")


def cmd_decode(args):
    print("+===========================================+")
    print("|  Acoustic Relay -- FILE DECODE            |")
    print("+===========================================+")
    print()

    from offline_analysis import read_wav_file
    samples, sample_rate = read_wav_file(args.wavfile)

    if not args.no_calibration:
        samples = strip_calibration_and_normalize(samples, sample_rate)

    if sample_rate != DEFAULT_SAMPLE_RATE:
        from scipy.signal import resample
        target_len = int(len(samples) * DEFAULT_SAMPLE_RATE / sample_rate)
        samples = resample(samples, target_len).astype(np.float32)
        sample_rate = DEFAULT_SAMPLE_RATE

    def progress(slot, total, status):
        print(f"  Chunk {slot}/{total}: {status}")

    result, statuses = decode_chunked_file(samples, sample_rate, args.baud, progress_cb=progress)

    print()
    if result is None:
        print("  [FAIL] Could not reassemble the file — see chunk statuses above.")
        sys.exit(1)

    print(f"  [OK] Reassembled {len(result)} bytes")

    was_downsampled = is_downsampled_format(result)
    if was_downsampled:
        png_bytes, thumb_w, thumb_h = decode_downsampled(result)
        with open(args.out, 'wb') as f:
            f.write(png_bytes)
        print(f"  [AUTO-UPSAMPLE] Detected a downsampled thumbnail ({thumb_w}x{thumb_h}) — "
              f"reconstructed as a viewable PNG at {args.out} ({len(png_bytes)} bytes).")
        print(f"  This is a lossy approximation (nearest-neighbor upsample), not the original.")
    else:
        with open(args.out, 'wb') as f:
            f.write(result)
        print(f"  Saved to {args.out}")

    if args.verify:
        with open(args.verify, 'rb') as f:
            original = f.read()
        if was_downsampled:
            print(f"  (Skipping byte-verify against {args.verify} — this was auto-downsampled, "
                  f"so it will never byte-match the original; that's expected.)")
        else:
            match = original == result
            print(f"  Verify against {args.verify}: {'MATCH' if match else 'MISMATCH'}")
            if not match:
                sys.exit(1)


def cmd_simulate(args):
    print("+===========================================+")
    print("|  Acoustic Relay -- CHANNEL SIMULATE       |")
    print("+===========================================+")
    print()

    from offline_analysis import read_wav_file
    from core.channel_sim import simulate_channel

    samples, sample_rate = read_wav_file(args.wavfile)
    print(f"  Input:     {args.wavfile} ({len(samples)/sample_rate:.1f}s @ {sample_rate}Hz)")
    print(f"  SNR:       {args.snr} dB")
    if args.amr:
        print(f"  AMR pass:  yes (requires ffmpeg w/ libopencore_amrnb; skips silently if unavailable)")

    impaired = simulate_channel(samples, sample_rate, snr_db=args.snr, seed=args.seed, use_amr=args.amr)

    _write_wav(args.save, impaired, sample_rate)
    print(f"  [OK] Saved noisy signal to {args.save}")
    print(f"  Now: python scripts/file_relay.py decode {args.save} --out ... --verify ...")


def main():
    parser = argparse.ArgumentParser(description='Send an arbitrary small file over the acoustic relay')
    subparsers = parser.add_subparsers(dest='command')

    enc = subparsers.add_parser('encode', help='Encode a file to a WAV file')
    enc.add_argument('input', type=str, help='Path to the file to send (any format)')
    enc.add_argument('--save', type=str, default='file_signal.wav')
    enc.add_argument('--baud', type=int, default=DEFAULT_BAUD_RATE,
                      help=f'Baud rate (default: {DEFAULT_BAUD_RATE} — the crisis-tech default; '
                           f'raise it only to speed up a demo, not a claim it survives a real call at that rate)')
    enc.add_argument('--no-calibration', action='store_true')
    enc.add_argument('--force', action='store_true', help='Proceed even if estimated time exceeds 3 minutes')
    enc.add_argument('--downsample', choices=['auto', 'off'], default='auto',
                      help="auto (default): if the input looks like an image and would take longer "
                           "than --target-seconds, shrink it to a lossy 1-bit thumbnail that fits. "
                           "off: always send the raw file bytes, subject to the normal 3-minute refusal.")
    enc.add_argument('--target-seconds', type=float, default=120.0,
                      help='Auto-downsample target transmission time in seconds (default: 120)')

    dec = subparsers.add_parser('decode', help='Decode a WAV file back to the original file')
    dec.add_argument('wavfile', type=str)
    dec.add_argument('--out', type=str, default='file_received.bin')
    dec.add_argument('--baud', type=int, default=DEFAULT_BAUD_RATE,
                      help='Must match the baud rate used for encode')
    dec.add_argument('--no-calibration', action='store_true')
    dec.add_argument('--verify', type=str, default=None, metavar='ORIGINAL_PATH',
                      help='Compare the reassembled output against this file byte-for-byte')

    sim = subparsers.add_parser('simulate', help='Run a WAV through a simulated bad channel (bandpass + narrowband + AWGN)')
    sim.add_argument('wavfile', type=str, help='Clean WAV to degrade (e.g. output of encode)')
    sim.add_argument('--snr', type=float, default=15.0, help='Target SNR in dB (default: 15 — moderately bad)')
    sim.add_argument('--seed', type=int, default=42, help='Noise seed, for reproducibility')
    sim.add_argument('--amr', action='store_true', help='Also pass through a real AMR codec (needs ffmpeg w/ libopencore_amrnb)')
    sim.add_argument('--save', type=str, default='noisy_signal.wav')

    args = parser.parse_args()

    if args.command == 'encode':
        cmd_encode(args)
    elif args.command == 'decode':
        cmd_decode(args)
    elif args.command == 'simulate':
        cmd_simulate(args)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
