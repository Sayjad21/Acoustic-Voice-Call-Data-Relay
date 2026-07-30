# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Acoustic Voice-Call Data Relay: sends small structured data payloads (SMS-length text, GPS coordinates, emergency codes) over a live GSM 2G voice call using acoustic FSK modulation — audio out one phone's speaker, into another phone's mic, riding on top of the actual voice call. No internet, no SMS, no special OS permissions (bypasses Android/iOS call-audio API restrictions entirely by staying acoustic). Built for a hackathon (July Hackathon 2026, Track A: Crisis Tech).

Bitrate is intentionally tiny (~50 bps) — this is not a file transfer tool, it's for short structured messages that need to survive a hostile, lossy channel (AMR vocoder distortion, GSM narrowband filtering).

## Commands

```bash
# Install
pip install -r requirements.txt
pip install -e .          # editable install, registers acoustic-send / acoustic-listen entry points

# Run full test suite
pytest tests/ -v

# Run a single test file / test
pytest tests/test_fec.py -v
pytest tests/test_modem_roundtrip.py::test_name -v

# Offline loopback test — no audio hardware needed, exercises the full encode/decode pipeline
python -m app.cli test "safe, at shelter B"
python -m app.cli test "SOS" --snr 20          # with simulated channel impairment
python -m app.cli test "23.8103,90.4125" --type gps

# Real acoustic test — needs mic/speaker, run in two terminals/devices, speaker near mic
python -m app.cli send "safe, at shelter B"
python -m app.cli listen --duration 15

# Visual demo (waveform/spectrogram)
streamlit run app/demo_ui.py

# BER parameter sweep (writes results table into NOTES.md)
python scripts/tuning_loop.py

# Analyze a real recorded call WAV and get re-tuning suggestions
python scripts/offline_analysis.py <path-to-wav>

# Syntax-check all core modules (mirrors CI "lint" job)
python -m py_compile core/*.py app/*.py audio/*.py
```

CI (`.github/workflows/ci.yml`) runs the pytest suite + CLI loopback sanity checks on Python 3.9–3.12, plus a separate `py_compile` syntax-check job. There is no linter/formatter configured (no flake8/black/ruff config in the repo) — don't add one unless asked.

## Architecture

Pipeline, sender → channel → receiver:

```
text → frame() → fec_encode() → bytes_to_bits() → modulate() → speaker
                                                                   │
                                                     GSM 2G voice call (acoustic coupling)
                                                                   │
mic → demodulate() → bits_to_bytes() → fec_decode() → unframe() → text
```

### `core/` — pure DSP, fully offline-testable, no I/O

- `framing.py` — wraps payload in `[SYNC 0xAA55][LENGTH][MSG_TYPE][PAYLOAD][CRC16]`. `unframe()` never throws — always returns `(payload, msg_type, ok)`, treat `ok=False` as the only corruption signal.
- `fec.py` — Reed-Solomon (`reedsolo`), default `nsym=32` → corrects up to 16 byte errors per block. Deliberately aggressive redundancy: the design bias throughout this codebase is "fail loud/return None" over "silently deliver corrupted data" — `fec_decode` returns `None` rather than guessing.
- `modem.py` — binary FSK modulate/demodulate. Goertzel algorithm (not FFT) does single-frequency tone detection since only mark/space energy needs comparing. A preamble (32 alternating bits) + 16-bit Barker-like sync word prefix every transmission for receiver clock recovery; `demodulate()` searches for the sync word and returns `None` if not found. Phase is kept continuous across bit boundaries to avoid audible clicks — preserve this if touching the modulator.
- `channel_sim.py` — offline proxy for what a real GSM call does to the signal: bandpass to telephone passband (300–3400 Hz) → resample through 8kHz narrowband and back → AWGN at a target SNR → optional real AMR-NB pass via `ffmpeg` (closest available proxy to an actual call, requires ffmpeg built with `libopencore_amrnb`; silently returns `None`/skips if unavailable). This is what `--snr` in `app.cli test` drives.
- `freq_hopping.py` and `call_blending.py` — anti-blocking hardening (stretch phase). Frequency hopping jumps the mark/space pair per-bit across an 8-channel table using a shared PRNG seed embedded in an 8-bit header (preamble/sync stay fixed-frequency for sync purposes; only the data portion hops). Call blending shapes the FSK waveform with a speech-like burst/pause envelope + comfort noise + amplitude jitter so it doesn't look like a pure tone signal to network-side monitors. Both are independent post-processing/alternate-modulation layers that compose on top of the base `modem.py` pipeline — not required for the base pipeline to work.

### `audio/` — hardware I/O, thin wrapper, no DSP logic

- `audio_io.py` — `sounddevice` wrapper (`play`, `record`, `play_and_record` for loopback testing). Raises `RuntimeError` if `sounddevice`/PortAudio isn't available rather than crashing; `app/cli.py` catches this and falls back to saving a WAV file.
- `calibration.py` — prepends a 900 Hz reference tone before the payload so the receiver can auto-normalize gain instead of requiring manual volume matching between devices.

### `app/` — user-facing layer

- `cli.py` — `send` / `listen` / `test` subcommands. `test` is the offline loopback path (encode → optionally run through `channel_sim` → decode, compare) and is what CI exercises. Message types: `text`, `gps`, `emergency` (emergency codes are a small fixed lookup table — `safe`/`need_help`/`medical` — mapped to single bytes to save payload space).
- `demo_ui.py` — Streamlit visual demo (waveform/spectrogram).

### `scripts/`

- `tuning_loop.py` — sweeps baud rate / frequency pairs / FEC symbol count × SNR levels, writes the results table directly into `NOTES.md`.
- `offline_analysis.py` — takes a WAV recorded from an actual phone call, estimates SNR/spectral characteristics, attempts demodulation, and suggests parameter re-tuning.

### `jami_plugin/` — secondary/experimental C++ track

A parallel effort to port the same encode/decode pipeline into a Jami messenger plugin (`CallMediaHandler` API gives a plugin direct `AVFrame*` access to call audio — no root, no OS permission fighting, works over WiFi/LAN without internet too). Headers under `acoustic_relay/` (`fsk.h`, `fec.h`, `framing.h`, `bitops.h`) mirror the Python `core/` modules; `cnn_inference.h` and `semantic_compression.h` are forward-looking additions not yet mirrored in the Python side. See `docs/jami_integration.md` for the full rationale. Treat this as a separate, less mature implementation — don't assume parity with `core/` unless verified by reading both sides.

## Key constants (defaults, tunable — see `NOTES.md` for the BER sweep behind these choices)

```python
DEFAULT_SAMPLE_RATE = 44100  # Hz
DEFAULT_BAUD_RATE = 50       # bps — low on purpose, survives AMR vocoder distortion
DEFAULT_FREQ_MARK = 600      # Hz — binary 1
DEFAULT_FREQ_SPACE = 1200    # Hz — binary 0
DEFAULT_FEC_NSYM = 32        # RS symbols, corrects 16 byte errors/block
MAX_PAYLOAD_SIZE = 160       # bytes — SMS-length parity, enforced in framing.py
CALIBRATION_FREQ = 900       # Hz
```

Frequency choices are not arbitrary: 600/1200 Hz sit well inside the 300–3400 Hz telephone passband away from filter-rolloff band edges, and the 600 Hz mark/space spacing is chosen for tone discrimination margin. Don't change these without re-running `scripts/tuning_loop.py` and updating `NOTES.md`.

## Project tracking files

- `TODO.md` — phase-by-phase progress tracker; items tagged `` `human` `` need physical hardware/two real phones/manual submission steps and can't be done from this environment.
- `NOTES.md` — parameter tuning log and BER results table (auto-updated by `scripts/tuning_loop.py`), plus a blockers log.
- `SESSION_CONTEXT.md` — point-in-time snapshot for resuming work across sessions; useful for historical context but can drift stale — prefer reading code/`git log` over trusting it for current state.
