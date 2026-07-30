# Acoustic Voice-Call Data Relay

**Send critical data over standard GSM 2G voice calls — no internet, no SMS, just sound.**

> 🏆 July Hackathon 2026 — Track A: Crisis Tech

---

## One-Line Pitch

Emergency data relay over voice calls using acoustic FSK modulation — works when internet and SMS are blocked, using only a standard 2G voice line.

---

## Problem Statement

During internet shutdowns and communication blackouts, mobile data and SMS services are typically blocked first. However, basic GSM 2G voice calls often remain operational — kept active for emergency services and essential communication. Despite this, there's no practical tool that leverages this surviving voice channel to transmit structured data (emergency status codes, GPS coordinates, short text messages).

This project bridges that gap: an acoustic modem that encodes data as sound, transmittable through a live voice call, requiring no special permissions, no internet, and no SMS — just a microphone and speaker.

---

## How It Works

```
 Sender Device                                    Receiver Device
 ┌───────────────────┐                       ┌───────────────────┐
 │ Text/Data Input    │                       │ Decoded Text       │
 │       ↓            │                       │       ↑            │
 │ FEC + Encoding     │                       │ FEC Decode + CRC   │
 │       ↓            │                       │       ↑            │
 │ FSK Modulator (DSP)│                       │ FSK Demodulator    │
 │       ↓            │                       │       ↑            │
 │ Speaker Output     │── GSM 2G Voice Call ──│ Mic Input          │
 └───────────────────┘   (acoustic coupling)  └───────────────────┘
```

1. **Sender:** Text → binary → FEC (Reed-Solomon) → FSK modulation → audio waveform → speaker
2. **Channel:** Standard GSM 2G voice call (acoustic coupling — speaker near mic)
3. **Receiver:** Mic → Goertzel demodulation → FEC decode → CRC verify → text

---

## Features

- **Text / GPS / emergency-code messaging** — SMS-length payloads (160 bytes), framed with CRC16 and Reed-Solomon FEC.
- **Byte-for-byte file transfer** — send any small file (an icon, a logo, a tiny image) and get the exact same bytes back, not just text. The file is split into fixed-size chunks, each one an independent frame → FEC → FSK block, and reassembled on decode (`core/file_transfer.py`, `scripts/file_relay.py`).
- **Automatic image downsample/upsample** — a real photo is normally far too big for this bitrate; passing one to the encoder auto-shrinks it to a lossy 1-bit thumbnail that fits a time budget, and the decoder auto-detects and upsamples it back to a viewable (blocky, but recognizable) image — no manual image editing required (`core/image_codec.py`).
- **Simulated bad-channel testing** — bandpass filter → narrowband resample → AWGN (and an optional real AMR codec pass via ffmpeg), so the whole pipeline can be stress-tested offline without real hardware (`core/channel_sim.py`, `--snr` flags throughout).
- **Interactive Streamlit demo UI** — encode a message or file, download the WAV, upload a WAV to auto-detect and decode (text vs. image, no manual type selection, images render directly in-browser), corrupt a signal with a live SNR slider and watch it auto-decode, or run a full BER sweep (`app/demo_ui.py`).
- **CLI tools** — `app.cli send/listen/test` for messages, `scripts/file_relay.py` for files/images (`encode`/`decode`/`simulate` subcommands), `scripts/offline_analysis.py` for analyzing a real recorded call WAV.
- **Anti-blocking hardening** *(stretch phase)* — per-bit frequency hopping and speech-cadence call-pattern blending, so the transmission doesn't look like a pure tone to network-side monitors (`core/freq_hopping.py`, `core/call_blending.py`).
- **Jami messenger plugin** *(experimental, secondary track)* — a parallel C++ port of the same encode/decode pipeline that injects data directly into a live Jami call's `AVFrame*` stream (no acoustic coupling needed, works over WiFi/LAN too). Builds and loads into a real daemon; live in-call verification still in progress — see `jami_plugin/` and `docs/jami_integration.md`. Not required for the core deliverable.

---

## Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| **Low baud rate (50 bps)** | AMR vocoder severely distorts arbitrary audio; low baud rate survives codec compression |
| **Binary FSK (600/1200 Hz)** | Simple, robust, frequencies well inside the 300–3400 Hz telephone passband |
| **Acoustic coupling** | Bypasses OS call-audio restrictions (Android API 29+, iOS) entirely; works on any device with mic+speaker |
| **Heavy FEC (RS-32)** | Channel is hostile; 16-byte error correction budget prevents silent data corruption |
| **SMS-length payload cap (160 bytes)** | Realistic for the achievable bitrate; prevents overclaiming |

---

## Honest Trade-offs

- **Bitrate is very low (~50 bps)** — the primary use case is short structured messages, not bulk data. Arbitrary small files (icons, logos, tiny compressed thumbnails) can be sent byte-for-byte, but each 160-byte chunk costs ~33 seconds; a real multi-megabyte photo is not practical at this rate (auto-downsampling to a tiny lossy thumbnail is the intended path for anything photo-sized — see Features).
- **Both ends need an encode/decode-capable device** — a basic button-phone user alone cannot run the software; they need a smartphone or gateway device on at least one end.
- **AMR vocoder distortion is a real and significant challenge** — classic high-speed modem protocols (V.34, etc.) will not work through a GSM voice codec.
- **Acoustic coupling is intentionally chosen** — a deliberate design decision to avoid OS call-recording restrictions, not a workaround for ignorance.
- **Legacy 2G dependency** — this approach works where circuit-switched 2G/3G voice exists (currently true in Bangladesh). In VoLTE-only networks, the voice/data separation assumption breaks down.

---

## Setup & Installation

### Prerequisites
- Python 3.9+
- A device with a speaker and microphone (for acoustic coupling tests)

### Install

```bash
# Clone the repository
git clone https://github.com/YOUR-USERNAME/acoustic-relay.git
cd acoustic-relay

# Install dependencies
pip install -r requirements.txt

# Or install as a package
pip install -e .
```

### Run Tests

```bash
# Run the full offline test suite
pytest tests/ -v
```

### Quick Start

```bash
# Offline loopback test (no audio hardware needed)
python -m app.cli test "safe, at shelter B"

# With simulated channel impairment
python -m app.cli test "SOS" --snr 20

# Send via speaker (needs audio hardware) — or --save to a WAV instead of playing
python -m app.cli send "safe, at shelter B" --save signal.wav

# Listen via microphone (needs audio hardware)
python -m app.cli listen --duration 15

# Decode a WAV file directly — no mic needed, this is what the CI/offline demo uses
python scripts/offline_analysis.py signal.wav

# Send a small file/image, byte-for-byte (auto-downsamples if it's an oversized image)
python scripts/file_relay.py encode myicon.png --save signal.wav
python scripts/file_relay.py decode signal.wav --out received.png --verify myicon.png

# Simulate a bad channel on any WAV
python scripts/file_relay.py simulate signal.wav --snr 12 --save noisy.wav

# Launch the interactive demo UI (encode/decode/noisy-channel test, all upload/download based)
streamlit run app/demo_ui.py
```

---

## Project Structure

```
acoustic-relay/
├── core/                   # DSP core — pure functions, fully offline-testable
│   ├── framing.py          # Payload → header + CRC16 frame
│   ├── fec.py              # Reed-Solomon forward error correction
│   ├── modem.py            # FSK modulate/demodulate (Goertzel-based)
│   ├── channel_sim.py      # Simulated telephone channel for testing
│   ├── file_transfer.py    # Chunked byte-for-byte file transfer + auto-detect decode
│   ├── image_codec.py      # Optional lossy downsample/upsample for oversized images
│   ├── freq_hopping.py     # Frequency hopping (anti-blocking)
│   └── call_blending.py    # Call-pattern blending (anti-blocking)
├── audio/                  # Audio I/O layer
│   ├── audio_io.py         # Mic/speaker via sounddevice
│   └── calibration.py      # Auto-gain calibration
├── app/                    # Application layer
│   ├── cli.py              # Command-line interface
│   └── demo_ui.py          # Streamlit interactive demo (encode/decode/noisy-channel/BER)
├── .streamlit/config.toml  # Dark theme matching the demo UI's design tokens
├── tests/                  # Automated test suite
│   ├── test_framing.py
│   ├── test_fec.py
│   ├── test_modem_roundtrip.py
│   ├── test_modem_channel_sim.py
│   └── test_expanded_channel_matrix.py  # Extended parameter sweep tests
├── scripts/                # Tooling and analysis scripts
│   ├── tuning_loop.py      # BER parameter sweep (Phase 1.6)
│   ├── offline_analysis.py # Real-call WAV analysis (Phase 3.3)
│   └── file_relay.py       # CLI for byte-for-byte file/image transfer
├── jami_plugin/            # Experimental C++ port — Jami messenger plugin (secondary track)
├── docs/                   # Architecture docs, test recordings
│   ├── slide_deck_outline.md
│   ├── graceful_degradation.md  # Degradation tiers & recovery guide
│   ├── jami_integration.md      # Jami plugin rationale
│   ├── jami_two_way_call_walkthrough.md
│   └── team_members.md     # Team roster
├── .github/workflows/ci.yml  # GitHub Actions CI
├── requirements.txt
├── setup.py
├── NOTES.md                # Parameter tuning log, blockers
├── TODO.md                 # Progress tracker
├── demo.md                 # Demo recording script/handoff notes
├── README.md
└── LICENSE                 # MIT
```

---

## Tech Stack & Third-Party Components

| Component | Library | Purpose |
|-----------|---------|---------|
| DSP / Signal Processing | numpy, scipy | FSK modulation, filtering, resampling |
| Forward Error Correction | reedsolo | Reed-Solomon encoding/decoding |
| Audio I/O | sounddevice | Microphone recording, speaker playback |
| Demo UI | streamlit, matplotlib | Waveform/spectrogram visualization |
| Testing | pytest | Automated test suite |

---

## Data Collection & Privacy Statement

**This tool does not collect, store, or transmit any personal data to any server.** All audio processing is performed locally on the device. Data is transmitted only through the direct acoustic/voice-call channel between the sender and receiver — no cloud services, no analytics, no telemetry. The tool operates entirely peer-to-peer.

---

## AI-Tool Usage Disclosure

Portions of this codebase were developed with the assistance of an AI coding agent (Gemini/Antigravity). Specifically:
- DSP core modules (framing, FEC, modem, channel simulator)
- Test suite
- CLI and Streamlit UI scaffolding
- Documentation and README

All AI-generated code was reviewed, tested, and validated by the human team member(s). The core DSP design decisions (baud rate, tone frequencies, FEC parameters) are grounded in the project's technical deep-dive analysis and validated through automated testing.

---

## License

MIT — see [LICENSE](LICENSE).

---

*Companion documents: [Deep Dive](docs/Acoustic-Voice-Call-Data-Relay-Deep-Dive.md) | [Implementation Plan](docs/Acoustic-Voice-Call-Data-Relay-Implementation-Plan.md) | [Demo Guide](demo.md)*
