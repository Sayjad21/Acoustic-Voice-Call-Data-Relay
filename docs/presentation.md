I am building a crisis-tech project called **'Acoustic Voice-Call Data Relay'**. It transmits critical data (like SOS messages, coordinates, or small files) over standard 2G voice calls by encoding it as sound, bypassing internet shutdowns entirely. 

Below, I have provided the contents of four key documentation files from my repository for context: `README.md`, `slide_deck_outline.md`, `demo.md`, and `android_dialer_integration.md`. 

Please act as an expert presentation designer and write the content for a modern, visually stunning, and compelling pitch deck. Use engaging, impactful language.

Please structure the presentation into exactly these 7 sections. For each slide, provide the **Slide Title**, **Main Bullet Points**, and **Visual/Layout Suggestions** (e.g., diagrams, icons, layout to make it look beautiful):

**1. The Problem (The July Movement Context):** Explain the problem in simple, easy-to-understand language. Ground the narrative in the reality of the July movement (internet blackouts, SMS blocked, absolute communication isolation). 
**2. The Failure of Traditional Systems:** Explain why traditional apps (WhatsApp, Messenger) and even SMS fail completely during these state-sponsored blackouts or severe crises, leaving people entirely disconnected.
**3. Introducing Our System:** Introduce the Acoustic Voice Call Data Relay. Explain our "aha!" moment: leveraging the one thing that usually stays online—basic 2G voice calls—by encoding data as sound (acoustic coupling).
**4. Feature List:** Highlight our core technical achievements (e.g., robust Text/GPS messaging, byte-for-byte file transfer, automatic image downsampling, and resilience against AMR vocoders). 
**5. How Our Live Demo Works:** Explain our interactive Streamlit UI. Highlight how we can encode an actual image into a WAV file, simulate a hostile/noisy 2G channel dynamically using an SNR slider, and auto-decode it perfectly on the other end to prove resilience without risking live room noise on stage.
**6. System Integration & The Final Product:** Explain how this transitions from a standalone tool to an integrated product. Highlight our plan to integrate the DSP pipeline directly into open-source dialers (like Fossify Phone) via Chaquopy, or as a plugin for messengers like Jami. Mention that basic acoustic coupling will always remain as a universal fallback for *any* unrooted device.
**7. Future Scope & P2P SOS:** Detail the broader impact. Highlight the planned **Peer-to-Peer (P2P) SOS feature**, allowing devices to bounce emergency beacons across voice calls autonomously. Mention other use cases like natural disasters, rural areas, or secure air-gapped data transfer.

---
# PROJECT CONTEXT FILES BELOW:
---



========================================
FILE: README.md
========================================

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


========================================
FILE: docs/slide_deck_outline.md
========================================

# Slide Deck Outline — Acoustic Voice-Call Data Relay

## Slide 1: Title
- **Acoustic Relay — Data Over Voice Calls**
- "Emergency communication when internet and SMS are blocked"
- July Hackathon 2026 | Track A: Crisis Tech

## Slide 2: The Problem
- Internet shutdowns block data and SMS
- But 2G voice calls often survive (emergency service requirement)
- Gap: no tool leverages this surviving voice channel for data

## Slide 3: Our Solution
- Acoustic modem: encode data as sound → send through a live voice call
- Like a 1970s acoustic coupler, reimagined for 2026 crisis scenarios
- Works on any device with mic + speaker, no special permissions

## Slide 4: How It Works (Architecture)
- Diagram: Text → FEC → FSK modulation → Speaker → [GSM Voice Call] → Mic → Demodulation → FEC → Text
- Key: acoustic coupling bypasses OS call-audio restrictions entirely

## Slide 5: Live Demo / Screenshots
- Streamlit UI showing waveform + spectrogram
- "Sending... 40%... Decoded: 'safe, at shelter B'"
- Before/after spectrogram showing signal surviving channel

## Slide 6: Technical Deep Dive
- FSK modulation at 50 baud (survives AMR vocoder)
- Reed-Solomon FEC (32 ECC symbols, corrects 16 byte errors)
- Goertzel-based tone detection for efficient demodulation
- BER tuning table from NOTES.md

## Slide 7: Honest Trade-offs
| What works | What doesn't |
|-----------|--------------|
| Short text/GPS/emergency codes | Large files, images |
| Any device with mic+speaker | Button-phone user alone |
| Legacy 2G circuit-switched networks | VoLTE-only networks |
| Acoustic coupling (no permissions) | High bitrate |

## Slide 8: Anti-Blocking Considerations
- Threat model: AMR manipulation, pattern detection, infrastructure shutdown
- Built: frequency hopping, call-pattern blending
- Analyzed: audio steganography, ML evasion, app distribution (roadmap)

## Slide 9: Roadmap
- **Next:** Voicemail-drop store-and-forward mode
- **Future:** Adaptive modulation (adjust bitrate to channel quality)
- **Research:** Audio steganography for deeper signal hiding
- **Hardware:** Dedicated acoustic coupler cradle for phone-to-phone

## Slide 10: Team & Links
- Team members and roles
- GitHub repo link
- "No personal data collected. All processing is local/peer-to-peer."


========================================
FILE: demo.md
========================================

# Demo Prep — Session Handoff

For whoever picks up the demo video from here. Everything below is
already committed/working in the repo as of 2026-07-30 — you shouldn't
need to touch `core/` or debug the DSP pipeline, just record.

## What's done this session

1. **Confirmed the offline demo path works end-to-end** — this is the
   recommended way to shoot the video, not live mic/speaker (see below
   for why).
2. **Added `--save PATH` to `app.cli send`** — encodes the message and
   writes a clean WAV file instead of playing it live. Lets you generate
   the audio once and reuse it across as many takes as you need.
3. **Fixed a Windows console crash in `scripts/offline_analysis.py`**
   (`UnicodeEncodeError` on the ✅/── characters under the default
   `cp1252` codepage) — it now force-reconfigures stdout to UTF-8, works
   out of the box in plain PowerShell.
4. **Added `scripts/file_relay.py` — sends an actual file (image or
   otherwise, any format, byte-for-byte) over the acoustic pipeline.**
   This is the real WOW-factor addition — see its own section below.
5. **Rebuilt `app/demo_ui.py` (Streamlit) around upload/download instead of
   live audio** — encode a message or file, download the WAV, upload a WAV
   to auto-detect + decode (text vs. image, no manual type selection),
   corrupt a signal with a live SNR slider and watch it auto-decode. This
   is now the single best way to run the whole demo — see its own section
   below. Factored the chunking protocol into `core/file_transfer.py` so
   the CLI (`file_relay.py`) and the UI share one implementation instead
   of duplicating it.
6. Ran the full test suite after all changes — **162/162 pass**.
7. Jami plugin (`jami_plugin/`, C++, secondary/experimental track) — fixed
   an audio-format assumption bug and wrote
   `docs/jami_two_way_call_walkthrough.md`. **Not required for
   submission** — the Python `core/` pipeline is the actual deliverable.
   Ignore this unless you specifically want the Jami angle in the demo.

## Why not live mic/speaker

Tried it — real room noise made `python -m app.cli listen` fail to find
the sync pattern reliably (`[FAIL] Sync pattern not found`). Rather than
fight room acoustics against a deadline, the demo instead runs the exact
same DSP pipeline (frame → FEC → FSK modulate → demodulate → FEC decode →
unframe) against a WAV file directly — same code, same proof, zero
environment risk. `offline_analysis.py` is literally the tool built for
"analyze a WAV and tell me if/what it decoded to," which is exactly what
a demo needs.

If you DO want a genuine over-the-air moment on camera (recommended if
you have 10 spare minutes and a quiet-ish room): play `signal.wav`
through a speaker while recording separately with Windows Voice Recorder
or OBS into `recorded.wav`, then run `offline_analysis.py recorded.wav`
afterward. Decoupled from timing, retriable, and shows real measured SNR
from an actual acoustic hop instead of a clean encode.

## The WOW-factor: sending a real file, byte-for-byte

`MAX_PAYLOAD_SIZE` is 160 bytes per frame (SMS-length parity, by design —
see `CLAUDE.md`), so a real image file doesn't fit in one frame.
`scripts/file_relay.py` splits any file into 160-byte chunks, sends each
one through the normal frame → FEC → FSK modulate pipeline (unmodified —
`core/` wasn't touched), and reassembles them on decode into the exact
original bytes — a real `.png`/`.jpg`/`.bmp`/whatever, openable normally,
not a re-rendered approximation. Added `core.framing.MSG_TYPE_FILE`
(0x04) — the docstring already called `msg_type` "extensible," this is
that.

```powershell
# Encode any file — this is your actual image, not a placeholder
python scripts/file_relay.py encode myicon.png --save signal.wav

# Decode back to a real file of the same format
python scripts/file_relay.py decode signal.wav --out received.png --verify myicon.png
```

`--verify` compares the reassembled output against the original
byte-for-byte and prints `MATCH`/`MISMATCH` — good for your own testing,
obviously not part of what you'd show in the video (the receiver
wouldn't have the original to compare against in a real scenario).

**The real constraint — pick your file size around this:** each 160-byte
chunk takes **~33 seconds** at the default 50 baud, fixed overhead
included, regardless of how much of the chunk is actually used. A 225-byte
PNG (tested this session — a tiny 24x24 icon) is 2 chunks, ~66 seconds
total, and decoded byte-for-byte identical both on a clean signal and
through a simulated SNR=15dB bad channel. **This only works for something
genuinely tiny — an icon or a simple logo, not a photo.** The script
refuses anything estimated over 3 minutes unless you pass `--force`, so
you won't accidentally kick off a file that takes 20 minutes.

If you want a faster runthrough for the video and are fine being upfront
that it's not the crisis-tech default rate: `--baud 200` (encode) /
`--baud 200` (decode, must match) cuts the estimate ~4x. Narrate it
honestly: "at 50 baud this really would survive a real GSM call; we're
speeding it up for the video."

**Simulating a noisy channel for the image**, same idea as `app.cli test
--snr`:

```powershell
python scripts/file_relay.py simulate signal.wav --snr 12 --save noisy_signal.wav
python scripts/file_relay.py decode noisy_signal.wav --out received.png --verify demo_icon.png
```

Swept this session (same `demo_icon.png`/`signal.wav`, seed 42):
**decodes correctly all the way down to -14 dB SNR, fails at -18 dB.**
That's an enormous margin — a real 2G call is nowhere near that bad. Good
numbers to say on camera: "survives down to -14 dB, only breaks past
-18." `--snr 12` or `--snr 5` both still cleanly succeed if you want a
"clearly bad but still works" demo moment without going all the way to
the edge.

This is the single most demo-able thing in the whole project — "we don't
just send text, we can send a real image file over a voice call and get
it back exactly as it was" lands hard with judges. Strongly consider
leading with this over the plain text example. Since it takes 30–90+
seconds of actual runtime, plan to either show it in real time (fine —
narrate over it) or speed up/cut the waiting in editing while still
showing the terminal output at both ends.

## Exact commands for the demo recording

```powershell
# 1. Encode the message to a WAV file (no playback, no mic needed)
python -m app.cli send "safe, at shelter B" --save signal.wav

# 2. Decode straight from the file — this is the money shot
python scripts/offline_analysis.py signal.wav
```

Expected output ends in:
```
── Demodulation Attempt ──
✅ Sync found! Recovered 456 data bits
✅ DECODE SUCCESS!
Type:    text
Payload: "safe, at shelter B"
Length:  18 bytes
```

Also worth showing on screen (cheap wins, already built, no new work):

```powershell
# GPS message type
python -m app.cli send "23.8103,90.4125" --type gps --save gps.wav
python scripts/offline_analysis.py gps.wav

# Simulated bad channel — proves resilience, the actual selling point
python -m app.cli test "SOS" --snr 15
```

`app.cli test` runs the whole pipeline offline (encode → simulated GSM
channel impairment → decode → compare) in one shot, no files needed —
good for a quick second example without re-running the WAV dance.

## The UI — now the recommended way to run the whole demo

`streamlit run app/demo_ui.py` opens a browser app with five modes, all
upload/download based — no mic, no speaker, no terminal needed once it's
running:

- **📤 Encode Message** — text/GPS/emergency, shows stats + waveform +
  spectrogram, **Download WAV** button, and an in-browser audio player.
- **🖼️ Encode File / Image** — upload any small file (your `demo_icon.png`
  works directly), shows chunk count + time estimate, live per-chunk
  progress bar while encoding, download the resulting WAV. Warns and
  requires a confirmation checkbox if the estimate is over 3 minutes.
- **📥 Decode Uploaded Audio** — upload any WAV (from this app or the CLI).
  **Auto-detects** whether it's a short message or a chunked file — no
  need to tell it which. If it's an image, it's rendered directly with
  `st.image()` in the browser, not printed as bytes. Has a
  "use last generated signal" shortcut so you can encode → decode in one
  continuous flow without manually downloading/reuploading.
- **🌩️ Noisy Channel Test** — the resilience story, interactively: an SNR
  slider corrupts either your last-generated signal or an uploaded WAV
  through the same channel simulator as `app.cli test --snr`, shows
  before/after waveforms, and auto-decodes the result live. Sliding SNR
  down on camera until it breaks is a genuinely compelling shot.
- **📊 BER Sweep** — the original channel-analysis mode, kept as-is for
  engineering depth if judges probe further.

Verified working this session: booted headlessly (`streamlit run ... 
--server.headless true`), served HTTP 200 with no import/runtime errors.
The underlying decode logic (`core.file_transfer.detect_and_decode`) was
also verified directly — correctly told a text-message WAV and an
image WAV apart and reconstructed both byte-for-byte.

**This is what to actually record for the video** — it's far more visual
and "look, no code" than a terminal, and every claim (text, image, bad
channel) is demoable within one continuous browser session without
alt-tabbing to PowerShell at all.

## What's still remaining (not done this session)

From `TODO.md`, only human-actionable items are left:

- **Demo video itself** (≤3 min) — your job from here.
- **`docs/team_members.md`** — still has placeholder names, needs real
  ones before submission.
- **Real acoustic/2G call test** — optional stretch; skip if time's
  tight, the offline proof above is sufficient for judging the DSP core.
- **Facebook post** — write + publish, keep public through Aug 1.
- **Confirm repo is public** on GitHub.
- **Submit through the official hackathon site.**

## Suggested video structure (~3 min) — all in the Streamlit UI

1. **0:00–0:20** — Hook: disaster zone, internet/SMS down, voice calls
   still work. State the one-line pitch.
2. **0:20–0:45** — Architecture in one shot: `text → frame → FEC → FSK →
   speaker ... mic → demod → FEC → text` diagram, no deep dive.
3. **0:45–1:45** — Open the UI's **Encode File / Image** tab, upload
   `demo_icon.png`, show the chunk/time estimate, hit encode, watch the
   progress bar, download the WAV. Cut to **Decode Uploaded Audio**,
   upload it back (or use the "last generated signal" shortcut), watch it
   auto-detect + render the image in-browser. This is the hook moment —
   "an actual image, over sound, decoded automatically." Speed up or
   narrate over the ~1 min encode runtime.
4. **1:45–2:10** — **Encode Message** tab: text or GPS, same
   encode→download→decode loop, to show it's general-purpose.
5. **2:10–2:40** — **Noisy Channel Test** tab: slide the SNR slider down
   live on camera until it breaks (verified this session: works to -14dB,
   fails at -18dB). This is the resilience story, visually, in real time.
6. **2:40–2:55** — Quick look at the **BER Sweep** tab for engineering
   depth, if there's room.
7. **2:55–3:00** — Close: restate the pitch (no internet, no SMS, no
   special OS permissions, ~50 bps but survives a hostile voice channel),
   team name.

If the UI has any hiccup on recording day, the terminal fallback commands
earlier in this doc (`app.cli send --save`, `file_relay.py`,
`offline_analysis.py`) produce identical results and are the
already-proven backup path.


========================================
FILE: docs/android_dialer_integration.md
========================================

# Android Dialer Integration Guide

> **Goal:** Run the Acoustic Data Relay directly on two Android phones —
> no laptops needed. One phone sends data through a 2G voice call,
> the other decodes it.

---

## Recommended Base: Fossify Phone

| | Simple-Dialer | **Fossify Phone** |
|---|---|---|
| Status | **Dead** — acquired by adware company | **Active** — community fork |
| Stars | 702 | 1200+ |
| Last update | Abandoned | May 2026 |
| Language | Kotlin | Kotlin |
| License | GPL-3.0 | GPL-3.0 |
| Link | ~~github.com/SimpleMobileTools/Simple-Dialer~~ | [github.com/FossifyOrg/Phone](https://github.com/FossifyOrg/Phone) |

**Do NOT fork Simple-Dialer.** It is abandoned and was compromised.
Fork **Fossify Phone** instead.

---

## The Hard Truth: Android Call Audio Restrictions

Before diving in, you must understand what Android blocks and what it allows.
This determines which strategy you can use.

### What Android BLOCKS (non-rooted)

| Action | API | Why It Fails |
|---|---|---|
| Capture incoming call audio | `AudioSource.VOICE_DOWNLINK` | Requires `CAPTURE_AUDIO_OUTPUT` — system apps only |
| Capture both sides | `AudioSource.VOICE_CALL` | Same restriction |
| Inject audio into call uplink | `AudioTrack` → GSM path | GSM audio path is hardware-locked by the RIL/baseband |
| Record from mic during call | `AudioSource.MIC` | Android HAL **silences** all third-party `AudioRecord` during `MODE_IN_CALL` |
| Play media audio during call and have mic pick it up | Speakerphone | AEC (Acoustic Echo Canceller) actively removes speaker output from mic signal |

Source: [Android developer docs](https://developer.android.google.cn/reference/android/media/MediaRecorder.AudioSource),
[XDA investigation](https://xdaforums.com/t/android-hal-silences-all-audiorecord-sources-during-active-calls.4786798/),
[2026 GSM gateway analysis](https://ictinnovations.com/using-android-phone-as-gsm-gateway/)

### What IS Possible

| Strategy | Root Required | Hardware Needed | Reliability |
|---|---|---|---|
| **A. Rooted phone + system permissions** | Yes | None | High |
| **B. Audio cable loopback** | No | TRRS splitter cable | High |
| **C. Speakerphone + AEC disable** | No | None | Low (device-dependent) |
| **D. System-signed app / Custom ROM** | No (but needs build keys) | None | High |

**For a hackathon, Strategy A (rooted) or Strategy B (cable) are the most realistic.**

---

## Strategy A: Rooted Phone (Recommended for Hackathon)

### Why This Works

On a rooted phone, you can grant `CAPTURE_AUDIO_OUTPUT` to any app via:
```bash
adb shell pm grant com.yourapp.relay android.permission.CAPTURE_AUDIO_OUTPUT
```
This unlocks `VOICE_DOWNLINK` and `VOICE_CALL` audio sources, giving your
app direct access to the call's audio stream.

For injection, the speakerphone approach becomes viable because you can
also disable the kernel-level AEC enforcement.

### Requirements

- A rooted Android phone (Magisk is the standard method)
- Android 10+ (API 29+)
- ADB access
- Android Studio + Kotlin knowledge (or vibe-code with AI)

---

## Implementation Phases

### Phase 0 — Environment Setup (2–4 hours)

#### 0.1 Fork and clone Fossify Phone

```bash
# Fork on GitHub first, then:
git clone https://github.com/YOUR_USERNAME/Phone.git fossify-relay
cd fossify-relay
```

#### 0.2 Open in Android Studio

- Open Android Studio → File → Open → select the cloned folder
- Let Gradle sync (may take 5–10 minutes first time)
- Confirm it builds: Build → Make Project

#### 0.3 Add Chaquopy (Python-on-Android)

This lets you run your existing Python DSP code directly inside the Android app
instead of rewriting it in Kotlin.

**In `settings.gradle.kts` (project root), ensure `mavenCentral()` is in plugin repos:**
```kotlin
pluginManagement {
    repositories {
        mavenCentral()
        google()
        gradlePluginPortal()
    }
}
```

**In project-level `build.gradle.kts`:**
```kotlin
plugins {
    // ... existing plugins ...
    id("com.chaquo.python") version "17.0.0" apply false
}
```

**In `app/build.gradle.kts`:**
```kotlin
plugins {
    // ... existing plugins ...
    id("com.chaquo.python")
}

android {
    defaultConfig {
        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
        python {
            version = "3.10"
            pip {
                install("numpy")
                install("scipy")
                install("reedsolo")
            }
        }
    }
}
```

#### 0.4 Copy DSP core modules

Copy your Python DSP code into the Android project:

```bash
mkdir -p app/src/main/python/core
cp /path/to/Acoustic-Voice-Call-Data-Relay/core/modem.py    app/src/main/python/core/
cp /path/to/Acoustic-Voice-Call-Data-Relay/core/framing.py  app/src/main/python/core/
cp /path/to/Acoustic-Voice-Call-Data-Relay/core/fec.py      app/src/main/python/core/
touch app/src/main/python/core/__init__.py
```

#### 0.5 Verify Chaquopy works

Create a quick test in any Activity:
```kotlin
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

// In onCreate or wherever:
if (!Python.isStarted()) {
    Python.start(AndroidPlatform(this))
}
val py = Python.getInstance()
val modem = py.getModule("core.modem")
// Quick sanity check — modulate a single bit
val testBits = listOf(1, 0, 1, 1)
Log.d("DSP", "Modem module loaded: ${modem}")
```

Build and run on device. If you see the log, Chaquopy is working.

---

### Phase 1 — Standalone DSP UI (4–6 hours)

Before touching call audio, build the encode/decode UI as a standalone feature.
This validates the DSP pipeline works on Android.

#### 1.1 Create the Data Relay Activity

Add a new Activity (or Fragment) to Fossify Phone with:
- A text input field for the message to send
- A "Send" button that encodes → modulates → plays FSK through the speaker
- A "Listen" button that records from mic → demodulates → shows decoded text
- Message type selector (Text / GPS / Emergency)

#### 1.2 Kotlin ↔ Python bridge for encoding

```kotlin
class DspBridge(context: Context) {
    private val py: Python
    private val modem: PyObject
    private val framing: PyObject
    private val fec: PyObject

    init {
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(context))
        }
        py = Python.getInstance()
        modem = py.getModule("core.modem")
        framing = py.getModule("core.framing")
        fec = py.getModule("core.fec")
    }

    fun encodeMessage(text: String): FloatArray {
        val payload = text.toByteArray(Charsets.UTF_8)
        // frame → fec_encode → bytes_to_bits → modulate
        val framed = framing.callAttr("frame", payload)
        val fecEncoded = fec.callAttr("fec_encode", framed)
        val bits = modem.callAttr("bytes_to_bits", fecEncoded)
        val waveform = modem.callAttr("modulate", bits)
        return waveform.toJava(FloatArray::class.java)
    }

    fun decodeAudio(samples: FloatArray): String? {
        val npSamples = py.getModule("numpy")
            .callAttr("array", samples.toList(), py.getModule("numpy")["float32"])
        val bits = modem.callAttr("demodulate", npSamples)
        if (bits == null) return null
        val byteData = modem.callAttr("bits_to_bytes", bits)
        val decoded = fec.callAttr("fec_decode", byteData)
        if (decoded == null) return null
        val result = framing.callAttr("unframe", decoded)
        // unframe returns (payload, msg_type, ok)
        val ok = result.asList()[2].toBoolean()
        if (!ok) return null
        return result.asList()[0].toJava(ByteArray::class.java)
            .toString(Charsets.UTF_8)
    }
}
```

#### 1.3 Audio playback (sender)

```kotlin
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack

fun playFskAudio(samples: FloatArray, sampleRate: Int = 44100) {
    val bufferSize = samples.size * 4 // float32 = 4 bytes
    val audioTrack = AudioTrack.Builder()
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
        )
        .setAudioFormat(
            AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(sampleRate)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build()
        )
        .setBufferSizeInBytes(bufferSize)
        .setTransferMode(AudioTrack.MODE_STATIC)
        .build()

    audioTrack.write(samples, 0, samples.size, AudioTrack.WRITE_BLOCKING)
    audioTrack.play()
}
```

#### 1.4 Audio recording (listener)

```kotlin
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder

fun recordAudio(durationSec: Float, sampleRate: Int = 44100): FloatArray {
    val numSamples = (durationSec * sampleRate).toInt()
    val bufferSize = maxOf(
        numSamples * 4,
        AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_FLOAT
        )
    )

    val recorder = AudioRecord.Builder()
        .setAudioSource(MediaRecorder.AudioSource.MIC)
        .setAudioFormat(
            AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(sampleRate)
                .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                .build()
        )
        .setBufferSizeInBytes(bufferSize)
        .build()

    val buffer = FloatArray(numSamples)
    recorder.startRecording()
    recorder.read(buffer, 0, numSamples, AudioRecord.READ_BLOCKING)
    recorder.stop()
    recorder.release()
    return buffer
}
```

#### 1.5 Test standalone (no call)

- Install on two phones
- Phone A: type message, press Send → FSK plays through speaker
- Phone B: press Listen, hold near Phone A's speaker → message decoded
- This is the equivalent of your Phase 2 laptop test, but running natively on phones

---

### Phase 2 — Call Audio Integration (4–8 hours)

This is where it gets device-specific. Choose your strategy based on what
hardware you have.

#### Strategy A: Rooted Phone

##### 2A.1 Add permissions to AndroidManifest.xml

```xml
<!-- Standard permissions (already in Fossify Phone) -->
<uses-permission android:name="android.permission.RECORD_AUDIO" />
<uses-permission android:name="android.permission.READ_PHONE_STATE" />

<!-- Requires root to grant -->
<uses-permission android:name="android.permission.CAPTURE_AUDIO_OUTPUT" />
```

##### 2A.2 Grant the permission via ADB (rooted device)

```bash
# On your development machine, with phone connected:
adb shell pm grant org.fossify.phone android.permission.CAPTURE_AUDIO_OUTPUT
```

If that fails (some ROMs block this even with root), use Magisk:
```bash
# Via Magisk shell:
su -c pm grant org.fossify.phone android.permission.CAPTURE_AUDIO_OUTPUT
```

##### 2A.3 Capture incoming call audio (receiver side)

Modify the audio source to `VOICE_DOWNLINK`:

```kotlin
fun recordCallDownlink(durationSec: Float, sampleRate: Int = 8000): FloatArray {
    // GSM calls use 8kHz sample rate internally
    val numSamples = (durationSec * sampleRate).toInt()
    val bufferSize = maxOf(
        numSamples * 4,
        AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_FLOAT
        )
    )

    val recorder = AudioRecord.Builder()
        .setAudioSource(MediaRecorder.AudioSource.VOICE_DOWNLINK)
        .setAudioFormat(
            AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(sampleRate)
                .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                .build()
        )
        .setBufferSizeInBytes(bufferSize)
        .build()

    val buffer = FloatArray(numSamples)
    recorder.startRecording()
    recorder.read(buffer, 0, numSamples, AudioRecord.READ_BLOCKING)
    recorder.stop()
    recorder.release()

    // Resample from 8kHz to 44.1kHz for the demodulator
    return resampleTo44100(buffer, sampleRate)
}
```

> **Note:** GSM voice calls operate at 8kHz. Your demodulator expects 44.1kHz.
> You will need a resampling step, or adapt the demodulator to work at 8kHz.
> For a hackathon, resampling with scipy is easiest:
>
> ```python
> from scipy.signal import resample
> resampled = resample(samples, int(len(samples) * 44100 / 8000))
> ```

##### 2A.4 Inject audio into call uplink (sender side)

On a rooted phone with speakerphone active, you can try disabling AEC
and playing FSK audio so the mic picks it up:

```kotlin
import android.media.audiofx.AcousticEchoCanceler

fun playFskDuringCall(samples: FloatArray, sampleRate: Int = 44100) {
    val audioTrack = AudioTrack.Builder()
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                .build()
        )
        .setAudioFormat(
            AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(sampleRate)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build()
        )
        .setBufferSizeInBytes(samples.size * 4)
        .build()

    // Disable AEC if available
    if (AcousticEchoCanceler.isAvailable()) {
        val aec = AcousticEchoCanceler.create(audioTrack.audioSessionId)
        aec?.enabled = false
    }

    audioTrack.write(samples, 0, samples.size, AudioTrack.WRITE_BLOCKING)
    audioTrack.play()
}
```

> **Caveat:** Even with AEC disabled, the phone's audio routing during
> `MODE_IN_CALL` may prevent media audio from reaching the call mic.
> If this doesn't work, fall back to Strategy B (audio cable).

---

#### Strategy B: Audio Cable Loopback (No Root Required)

This bypasses ALL software restrictions by using hardware.

##### What you need

A **TRRS audio splitter** (3.5mm, ~$2) or **USB-C audio adapter** that
separates mic input and headphone output into two jacks.

```
┌──────────────────────────────────────────────┐
│                  SENDER PHONE                │
│                                              │
│  App generates FSK waveform                  │
│       ↓                                      │
│  AudioTrack plays to STREAM_MUSIC            │
│       ↓                                      │
│  Audio goes to 3.5mm headphone jack          │
│       ↓                                      │
│  TRRS splitter routes to mic input           │
│       ↓                                      │
│  Phone's call mic input picks up FSK         │
│       ↓                                      │
│  GSM call transmits FSK to receiver          │
└──────────────────────────────────────────────┘

┌──────────────────────────────────────────────┐
│                 RECEIVER PHONE               │
│                                              │
│  GSM call delivers audio                     │
│       ↓                                      │
│  Audio comes through 3.5mm headphone output  │
│       ↓                                      │
│  TRRS splitter separates headphone out       │
│       ↓                                      │
│  Feed into a second phone/recorder OR        │
│  use USB audio interface to loop back to app │
│       ↓                                      │
│  App captures → demodulates → text           │
└──────────────────────────────────────────────┘
```

##### 2B.1 Sender: play FSK into the headphone/mic loopback

```kotlin
// Same as playFskAudio() from Phase 1, but use USAGE_MEDIA
// The TRRS cable physically routes headphone out → mic in
// The phone's call system picks up the mic input normally
fun sendViaAudioCable(samples: FloatArray) {
    playFskAudio(samples) // reuse Phase 1 code — it just works
}
```

##### 2B.2 Receiver: capture from headphone jack output

On the receiver side, route the call audio to the headphone jack.
Use a USB audio interface or a second splitter to feed it back to the app.

Alternatively: record from the headphone output using an OTG USB audio
adapter, which appears as an external mic to the app.

---

#### Strategy C: Speakerphone + AEC Disable (No Root, No Cable)

Least reliable but zero hardware requirements.

```kotlin
fun attemptSpeakerphoneRelay(samples: FloatArray) {
    val audioManager = getSystemService(AUDIO_SERVICE) as AudioManager

    // Force speakerphone
    audioManager.isSpeakerphoneOn = true
    audioManager.mode = AudioManager.MODE_IN_COMMUNICATION

    // Play FSK audio through speaker
    val track = AudioTrack.Builder()
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA) // or USAGE_VOICE_COMMUNICATION
                .build()
        )
        .setAudioFormat(
            AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(44100)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build()
        )
        .setBufferSizeInBytes(samples.size * 4)
        .build()

    // Try to disable AEC on this session
    if (AcousticEchoCanceler.isAvailable()) {
        val aec = AcousticEchoCanceler.create(track.audioSessionId)
        aec?.enabled = false
    }

    track.write(samples, 0, samples.size, AudioTrack.WRITE_BLOCKING)
    track.play()
}
```

> **Expect this to fail on most modern phones.** Android's HAL-level AEC
> operates below the API layer and cannot be disabled by apps.
> Test on your specific devices before committing to this strategy.

---

### Phase 3 — In-Call UI Integration (3–5 hours)

Wire the Data Relay feature into Fossify Phone's actual call screen.

#### 3.1 Find the in-call Activity

In Fossify Phone's codebase, the in-call UI is in:
```
app/src/main/kotlin/org/fossify/phone/activities/CallActivity.kt
```

The `InCallService` implementation is in:
```
app/src/main/kotlin/org/fossify/phone/services/CallService.kt
```

#### 3.2 Add a "Data Relay" button to the call screen

In the call Activity's layout, add a button alongside the existing
mute/speaker/hold controls:

```kotlin
// In CallActivity.kt, add to the call controls area:
Button(
    onClick = { showDataRelaySheet() },
    text = "Data Relay"
)
```

#### 3.3 Create a bottom sheet for Data Relay

When the user taps "Data Relay" during a call, show a bottom sheet with:
- **Send tab:** Text input + Send button
- **Receive tab:** "Start Listening" button + decoded message display
- **Status:** Signal quality indicator, BER estimate

#### 3.4 Wire to DSP

```kotlin
// Send mode: user types message, presses Send
fun onSendMessage(message: String) {
    val waveform = dspBridge.encodeMessage(message)

    when (selectedStrategy) {
        Strategy.ROOTED -> playFskDuringCall(waveform)
        Strategy.CABLE  -> playFskAudio(waveform) // cable handles routing
        Strategy.SPEAKER -> attemptSpeakerphoneRelay(waveform)
    }

    showStatus("Transmitting... ${waveform.size / 44100}s")
}

// Receive mode: user presses Listen
fun onStartListening(durationSec: Float = 15f) {
    thread {
        val samples = when (selectedStrategy) {
            Strategy.ROOTED -> recordCallDownlink(durationSec)
            Strategy.CABLE  -> recordAudio(durationSec) // USB audio input
            Strategy.SPEAKER -> recordAudio(durationSec) // mic picks up speaker
        }

        val message = dspBridge.decodeAudio(samples)
        runOnUiThread {
            if (message != null) {
                showDecodedMessage(message)
            } else {
                showError("Could not decode. Try again with less noise.")
            }
        }
    }
}
```

---

### Phase 4 — GSM Sample Rate Adaptation (2–3 hours)

GSM voice calls compress audio to 8kHz using the AMR codec.
Your demodulator expects 44.1kHz input. You need to handle this.

#### 4.1 Option A: Resample in Python (easiest)

Add a resampling wrapper to your Python DSP:

```python
# core/resample.py
from scipy.signal import resample
import numpy as np

def resample_for_demod(samples, original_rate=8000, target_rate=44100):
    """Resample audio captured at GSM rate to demodulator's expected rate."""
    ratio = target_rate / original_rate
    num_target = int(len(samples) * ratio)
    return resample(samples, num_target).astype(np.float32)

def resample_for_call(samples, original_rate=44100, target_rate=8000):
    """Downsample modulated audio to GSM rate for direct injection."""
    ratio = target_rate / original_rate
    num_target = int(len(samples) * ratio)
    return resample(samples, num_target).astype(np.float32)
```

#### 4.2 Option B: Adjust modem parameters for 8kHz (better performance)

Modify the FSK parameters to work natively at 8kHz:

```python
# When running on Android with direct call audio access:
ANDROID_SAMPLE_RATE = 8000
ANDROID_BAUD_RATE = 40       # slower to survive with fewer samples per bit
ANDROID_FREQ_MARK = 600      # still within GSM passband
ANDROID_FREQ_SPACE = 1200    # still within GSM passband
# samples_per_bit = 8000/40 = 200 (enough for Goertzel detection)
```

---

### Phase 5 — Testing & Hardening (2–4 hours)

#### 5.1 Loopback test (no call)

```
Phone A (send mode) ──speaker──→ ──mic──→ Phone B (listen mode)
```
Same room, no phone call. Verifies the full DSP pipeline works on Android.

#### 5.2 Call test — same network

```
Phone A ──2G call──→ Phone B
  ↑ app send mode      ↑ app listen mode
```
Both phones on same carrier. Tests GSM codec survival.

#### 5.3 Call test — cross network

Same as 5.2 but phones on different carriers.
May introduce additional transcoding (AMR-NB ↔ AMR-WB).

#### 5.4 Edge cases to test

- [ ] Short message (1 character)
- [ ] Max-length message (160 bytes)
- [ ] GPS coordinates
- [ ] Emergency codes
- [ ] Bengali/Unicode text
- [ ] Noisy environment
- [ ] Weak 2G signal

---

### Phase 6 — Polish for Demo (1–2 hours)

#### 6.1 Visual feedback

- Waveform visualizer during send/receive (reuse Streamlit concepts)
- Progress bar showing transmission duration
- Green checkmark on successful decode
- Clear error messages with retry suggestions

#### 6.2 Auto-detect strategy

```kotlin
fun detectBestStrategy(): Strategy {
    // Check if CAPTURE_AUDIO_OUTPUT is granted
    if (checkPermission(CAPTURE_AUDIO_OUTPUT) == GRANTED) {
        return Strategy.ROOTED
    }
    // Check if external audio device is connected
    if (audioManager.getDevices(GET_DEVICES_INPUTS).any { it.type == TYPE_USB_DEVICE }) {
        return Strategy.CABLE
    }
    // Fallback
    return Strategy.SPEAKER
}
```

#### 6.3 One-tap send

For emergency scenarios, add a "Quick Send" button on the main dialer screen
that dials a pre-set number and automatically sends a pre-configured
emergency payload once the call connects.

---

## Quick Reference: Key Files to Modify in Fossify Phone

| File | What to Add |
|---|---|
| `app/build.gradle.kts` | Chaquopy plugin + numpy/scipy/reedsolo deps |
| `AndroidManifest.xml` | `CAPTURE_AUDIO_OUTPUT` permission |
| `app/src/main/python/core/` | Your DSP modules (modem, framing, fec) |
| `activities/CallActivity.kt` | "Data Relay" button + bottom sheet UI |
| `services/CallService.kt` | Hook into call lifecycle for auto-relay |
| **(NEW)** `relay/DspBridge.kt` | Kotlin ↔ Python bridge class |
| **(NEW)** `relay/AudioRelay.kt` | Audio capture/playback during calls |
| **(NEW)** `relay/DataRelayFragment.kt` | Send/receive UI |

---

## Time Estimate

| Phase | Hours | Depends On |
|---|---|---|
| Phase 0 — Setup | 2–4 | Android Studio, ADB |
| Phase 1 — Standalone DSP | 4–6 | Phase 0 |
| Phase 2 — Call audio | 4–8 | Phase 1 + root or cable |
| Phase 3 — In-call UI | 3–5 | Phase 2 |
| Phase 4 — Sample rate | 2–3 | Phase 2 |
| Phase 5 — Testing | 2–4 | Phase 3 + 4 |
| Phase 6 — Polish | 1–2 | Phase 5 |
| **Total** | **18–32** | |

---

## Decision Checklist

Before starting, answer these:

1. **Do you have a rooted Android phone?**
   - Yes → Strategy A (best results)
   - No → go to question 2

2. **Do you have a 3.5mm headphone jack on your phones?**
   - Yes → Strategy B (buy a TRRS splitter, ~$2)
   - No (USB-C only) → buy a USB-C audio adapter with mic input

3. **No root, no cables?**
   - Strategy C (speakerphone) — test first, expect low success rate
   - Consider using the **laptop approach** for the hackathon demo instead

4. **How much time do you have?**
   - 20+ hours → Full integration (Phases 0–6)
   - 10–15 hours → Phases 0–2 only (standalone + basic call test)
   - < 10 hours → **Stick with the laptop approach** — it's proven and reliable

---

## Appendix: Alternative Dialer Repos

If Fossify Phone doesn't suit your needs:

| Repo | Stars | Language | Notes |
|---|---|---|---|
| [FossifyOrg/Phone](https://github.com/FossifyOrg/Phone) | 1200+ | Kotlin | **Recommended.** Active, clean, GPL-3.0 |
| [msusman1/Amadz](https://github.com/msusman1/amadz/) | 100+ | Kotlin | Modern Compose UI, Apache 2.0, modular |
| [user-grinch/RivoPhoneApp](https://github.com/user-grinch/RivoPhoneApp/) | 150+ | Kotlin | Material 3, active development |
| [arekolek/simple-phone](https://github.com/arekolek/simple-phone) | 215 | Kotlin | Bare minimum InCallService reference |
| ~~SimpleMobileTools/Simple-Dialer~~ | 702 | Kotlin | **DEAD — do not use** |
