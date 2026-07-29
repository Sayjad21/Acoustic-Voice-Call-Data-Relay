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

- **Bitrate is very low (~50 bps)** — this is NOT a file/image transfer tool. Designed for short structured messages only.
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

# Send via speaker (needs audio hardware)
python -m app.cli send "safe, at shelter B"

# Listen via microphone (needs audio hardware)
python -m app.cli listen --duration 15

# Launch the visual demo UI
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
│   ├── freq_hopping.py     # Frequency hopping (anti-blocking)
│   └── call_blending.py    # Call-pattern blending (anti-blocking)
├── audio/                  # Audio I/O layer
│   ├── audio_io.py         # Mic/speaker via sounddevice
│   └── calibration.py      # Auto-gain calibration
├── app/                    # Application layer
│   ├── cli.py              # Command-line interface
│   └── demo_ui.py          # Streamlit visual demo
├── tests/                  # Automated test suite
│   ├── test_framing.py
│   ├── test_fec.py
│   ├── test_modem_roundtrip.py
│   ├── test_modem_channel_sim.py
│   └── test_expanded_channel_matrix.py  # Extended parameter sweep tests
├── scripts/                # Tooling and analysis scripts
│   ├── tuning_loop.py      # BER parameter sweep (Phase 1.6)
│   └── offline_analysis.py # Real-call WAV analysis (Phase 3.3)
├── docs/                   # Architecture docs, test recordings
│   ├── slide_deck_outline.md
│   ├── graceful_degradation.md  # Degradation tiers & recovery guide
│   └── team_members.md     # Team roster
├── .github/workflows/ci.yml  # GitHub Actions CI
├── requirements.txt
├── setup.py
├── NOTES.md                # Parameter tuning log, blockers
├── TODO.md                 # Progress tracker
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

*Companion documents: [Deep Dive](docs/deep-dive.md) | [Implementation Plan](docs/implementation-plan.md)*
