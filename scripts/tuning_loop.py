#!/usr/bin/env python3
"""
scripts/tuning_loop.py — BER tuning sweep (Phase 1.6)

Sweeps parameter combinations and records BER results to NOTES.md.

Usage:
    python scripts/tuning_loop.py
    python scripts/tuning_loop.py --trials 50
    python scripts/tuning_loop.py --output results.csv
"""

import sys
import os
import csv
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
from core.modem import modulate, demodulate, bytes_to_bits, bits_to_bytes, DEFAULT_SAMPLE_RATE
from core.channel_sim import simulate_channel
from core.framing import frame, unframe
from core.fec import fec_encode, fec_decode


# ── Parameter grid ────────────────────────────────────────────────

PARAM_GRID = [
    # (baud_rate, mark_hz, space_hz, fec_nsym)
    (50,  600,  1200, 32),   # Default
    (50,  600,  1200, 48),   # Heavier FEC
    (50,  600,  1200, 16),   # Lighter FEC
    (50,  800,  1600, 32),   # Higher tones
    (50,  500,  1000, 32),   # Lower tones
    (100, 600,  1200, 32),   # Faster baud
    (100, 800,  1600, 32),   # Faster + higher tones
    (25,  600,  1200, 32),   # Ultra-slow
]

SNR_LEVELS = [35, 30, 25, 20, 15, 10, 5]

TEST_PAYLOAD = "test payload data"


def compute_ber(original_bits, recovered_bits):
    """Compute bit error rate between two bit sequences."""
    min_len = min(len(original_bits), len(recovered_bits))
    if min_len == 0:
        return 1.0
    errors = sum(a != b for a, b in zip(original_bits[:min_len], recovered_bits[:min_len]))
    return errors / min_len


def run_single_trial(payload_text, baud_rate, mark_hz, space_hz, fec_nsym, snr_db, seed):
    """Run one encode → channel → decode trial. Returns (raw_ber, pipeline_success)."""
    payload = payload_text.encode('utf-8')

    # Sender pipeline
    framed = frame(payload)
    fec_bytes = fec_encode(framed, nsym=fec_nsym)
    bits = bytes_to_bits(fec_bytes)
    waveform = modulate(bits, baud_rate=baud_rate, freq_mark=mark_hz, freq_space=space_hz)

    # Channel
    impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=snr_db, seed=seed)

    # Receiver pipeline
    recovered = demodulate(impaired, baud_rate=baud_rate, freq_mark=mark_hz, freq_space=space_hz)

    if recovered is None:
        return 1.0, False

    raw_ber = compute_ber(bits, recovered)

    # Full pipeline check
    rec_bytes = bits_to_bytes(recovered[:len(bits)])
    decoded = fec_decode(rec_bytes, nsym=fec_nsym)
    if decoded is None:
        return raw_ber, False

    rec_payload, _, ok = unframe(decoded)
    pipeline_success = ok and rec_payload == payload

    return raw_ber, pipeline_success


def run_sweep(trials=20, verbose=True):
    """Run the full parameter sweep. Returns a list of result dicts."""
    results = []
    total_combos = len(PARAM_GRID) * len(SNR_LEVELS)
    done = 0

    for baud, mark, space, nsym in PARAM_GRID:
        for snr_db in SNR_LEVELS:
            bers = []
            successes = 0

            for seed in range(trials):
                raw_ber, ok = run_single_trial(
                    TEST_PAYLOAD, baud, mark, space, nsym, snr_db, seed
                )
                bers.append(raw_ber)
                if ok:
                    successes += 1

            avg_ber = float(np.mean(bers))
            success_rate = successes / trials * 100.0

            result = {
                'baud_rate': baud,
                'mark_hz': mark,
                'space_hz': space,
                'fec_nsym': nsym,
                'snr_db': snr_db,
                'avg_ber': avg_ber,
                'success_rate': success_rate,
                'trials': trials,
            }
            results.append(result)

            done += 1
            if verbose:
                status = "✅" if success_rate == 100 else "⚠️" if success_rate >= 70 else "❌"
                print(
                    f"  [{done:3d}/{total_combos}] "
                    f"Baud={baud:3d} Mark={mark:4d} Space={space:4d} "
                    f"FEC={nsym:2d} SNR={snr_db:2d}dB → "
                    f"BER={avg_ber:.6f} Success={success_rate:5.1f}% {status}"
                )

    return results


def update_notes_md(results, notes_path=None):
    """Update the BER table in NOTES.md with measured results."""
    if notes_path is None:
        notes_path = os.path.join(os.path.dirname(__file__), '..', 'NOTES.md')

    with open(notes_path, 'r') as f:
        content = f.read()

    # Build the new BER table
    table_lines = [
        "",
        f"*Measured {datetime.now().strftime('%Y-%m-%d %H:%M')} "
        f"({results[0]['trials']} trials per combination)*",
        "",
        "| Baud Rate | Mark (Hz) | Space (Hz) | FEC nsym | SNR (dB) | BER (%) | Success Rate | Status |",
        "|-----------|-----------|------------|----------|----------|---------|--------------|--------|",
    ]

    for r in results:
        status = "✅" if r['success_rate'] == 100 else "⚠️" if r['success_rate'] >= 70 else "❌"
        ber_pct = r['avg_ber'] * 100
        table_lines.append(
            f"| {r['baud_rate']:3d} | {r['mark_hz']:4d} | {r['space_hz']:5d} | "
            f"{r['fec_nsym']:2d} | {r['snr_db']:2d} | {ber_pct:.4f} | "
            f"{r['success_rate']:.0f}% | {status} |"
        )

    table_text = "\n".join(table_lines) + "\n"

    # Replace the old placeholder table
    marker_start = "## BER Tuning Results"
    marker_end = "## Channel Simulation vs Real Call"

    if marker_start in content and marker_end in content:
        before = content[:content.index(marker_start) + len(marker_start)]
        after = content[content.index(marker_end):]
        content = before + "\n" + table_text + "\n" + after
    else:
        # Fallback: append at end
        content += "\n" + marker_start + "\n" + table_text

    with open(notes_path, 'w') as f:
        f.write(content)

    print(f"\n  ✅ Updated {notes_path}")


def save_csv(results, csv_path):
    """Save results to CSV for external analysis."""
    with open(csv_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    print(f"  ✅ Saved {csv_path}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description='BER tuning sweep (Phase 1.6)')
    parser.add_argument('--trials', type=int, default=20,
                        help='Number of trials per parameter combo (default: 20)')
    parser.add_argument('--output', type=str, default=None,
                        help='Save results to CSV file')
    parser.add_argument('--no-update-notes', action='store_true',
                        help='Skip updating NOTES.md')
    args = parser.parse_args()

    print("=" * 60)
    print("  Acoustic Relay — BER Tuning Sweep (Phase 1.6)")
    print("=" * 60)
    print(f"  Trials per combo: {args.trials}")
    print(f"  Parameter combos: {len(PARAM_GRID)}")
    print(f"  SNR levels:       {len(SNR_LEVELS)}")
    print(f"  Total runs:       {len(PARAM_GRID) * len(SNR_LEVELS) * args.trials}")
    print("=" * 60)
    print()

    start_time = time.time()
    results = run_sweep(trials=args.trials)
    elapsed = time.time() - start_time

    print(f"\n  Completed in {elapsed:.1f}s")

    if args.output:
        save_csv(results, args.output)

    if not args.no_update_notes:
        update_notes_md(results)

    # Summary
    print("\n" + "=" * 60)
    print("  SUMMARY — Best operating points")
    print("=" * 60)

    # Find the lowest SNR that still gives 100% success for each param set
    for baud, mark, space, nsym in PARAM_GRID:
        matching = [r for r in results
                    if r['baud_rate'] == baud and r['mark_hz'] == mark
                    and r['space_hz'] == space and r['fec_nsym'] == nsym
                    and r['success_rate'] == 100]
        if matching:
            min_snr = min(r['snr_db'] for r in matching)
            print(f"  Baud={baud:3d} Mark={mark:4d} Space={space:4d} FEC={nsym:2d} → "
                  f"reliable down to SNR={min_snr} dB")
        else:
            print(f"  Baud={baud:3d} Mark={mark:4d} Space={space:4d} FEC={nsym:2d} → "
                  f"NO 100% success at any tested SNR")


if __name__ == '__main__':
    main()
