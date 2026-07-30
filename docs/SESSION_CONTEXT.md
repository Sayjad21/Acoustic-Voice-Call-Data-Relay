# SESSION_CONTEXT.md — Acoustic Voice-Call Data Relay

> **Purpose:** Concise project state snapshot so any AI model can seamlessly resume.  
> **Generated:** 2026-07-29T16:51 UTC+6  

---

## Project Overview

**Acoustic Voice-Call Data Relay** — sends small data payloads (SMS-length text, GPS, emergency codes) over GSM 2G voice calls using FSK modulation.  Works when internet and SMS are blocked.

- **Repo:** `/home/tawhidumar/codes/Acoustic-Voice-Call-Data-Relay`
- **Language:** Python 3.9+
- **Key deps:** numpy, scipy, reedsolo, sounddevice, streamlit, matplotlib, pytest
- **License:** MIT
- **Context:** July Hackathon 2026, Track A: Crisis Tech

---

## Architecture at a Glance

```
Sender: Text → frame(payload) → fec_encode() → modulate(bits) → speaker
Channel: GSM 2G voice call (acoustic coupling)
Receiver: mic → demodulate(samples) → fec_decode() → unframe() → text
```

### Core Modules (`core/`)
| Module | Purpose |
|--------|---------|
| `framing.py` | SYNC + header + CRC16 framing |
| `fec.py` | Reed-Solomon FEC (default RS-32, corrects 16 byte errors) |
| `modem.py` | FSK modulator/demodulator (Goertzel detection, 50 baud, 600/1200 Hz) |
| `channel_sim.py` | Bandpass + narrowband resample + AWGN + optional AMR codec |
| `freq_hopping.py` | **NEW** — 8-channel hopping with seeded PRNG sequence |
| `call_blending.py` | **NEW** — Speech-cadence envelope + comfort noise + amplitude jitter |

### I/O & App Modules
| Module | Purpose |
|--------|---------|
| `audio/audio_io.py` | sounddevice wrapper (play, record, playrec) |
| `audio/calibration.py` | 900 Hz calibration tone, auto-gain normalization |
| `app/cli.py` | CLI: send / listen / test commands |
| `app/demo_ui.py` | Streamlit visual demo with waveform/spectrogram |

### Scripts (`scripts/`)
| Script | Purpose |
|--------|---------|
| `tuning_loop.py` | **NEW** — BER parameter sweep, writes results to NOTES.md |
| `offline_analysis.py` | **NEW** — Analyse real-call WAV recordings, suggest re-tuning |

### Tests (`tests/`)
| Test | Coverage |
|------|----------|
| `test_framing.py` | Frame/unframe, CRC validation |
| `test_fec.py` | RS encode/decode, error correction budget |
| `test_modem_roundtrip.py` | Clean modulate/demodulate, 50+ random trials |
| `test_modem_channel_sim.py` | Channel-impaired roundtrip, BER measurement |
| `test_expanded_channel_matrix.py` | **NEW** — Baud sweep, FEC sweep, freq pairs, hopping, blending, Unicode, edge cases |

---

## Changes Made This Session

### New Files Created
1. **`core/freq_hopping.py`** — Frequency hopping (Phase 5.1)
   - 8-channel table (400–2400 Hz mark, 1000–2400 Hz space)
   - Seeded PRNG hop sequence, 8-bit hop header
   - Preamble/sync on fixed channel, data hops

2. **`core/call_blending.py`** — Call-pattern blending (Phase 5.2)
   - Speech-cadence envelope (burst/pause with cosine ramps)
   - Comfort noise during pauses (mimics GSM DTX/CN)
   - Per-bit amplitude jitter

3. **`scripts/tuning_loop.py`** — BER tuning sweep (Phase 1.6)
   - Sweeps 8 param combos × 7 SNR levels × N trials
   - Auto-updates NOTES.md BER table

4. **`scripts/offline_analysis.py`** — Real-call WAV analysis (Phase 3.3/3.4)
   - SNR estimation, spectral analysis, demodulation attempt
   - Automatic re-tuning suggestions

5. **`.github/workflows/ci.yml`** — GitHub Actions CI (Phase 6.1)
   - Matrix: Python 3.9–3.12 on Ubuntu
   - Runs pytest + CLI loopback sanity checks + syntax compile

6. **`tests/test_expanded_channel_matrix.py`** — Expanded tests (Phase 6.2)
   - 35 test cases covering baud rates, FEC levels, freq pairs, hopping, blending, payloads, edge cases

7. **`docs/graceful_degradation.md`** — Degradation docs (Phase 6.4)
   - 5-tier degradation table, auto-recovery mechanisms, user-facing messages, tuning guide

8. **`docs/team_members.md`** — Team roster template (Phase 7.8)
   - Placeholder table; needs real names before submission

### Modified Files
- **`README.md`** — Updated project structure tree to include all new modules
- **`TODO.md`** — Marked completed items; see current state below
- **`NOTES.md`** — BER table being updated by tuning_loop.py (in progress)

---

## Test Results

- **Existing tests:** 127/127 passed ✅
- **New expanded tests:** 35/35 passed ✅
- **BER tuning loop:** Running (8 param combos × 7 SNR levels × 10 trials)

---

## What's Left (Only `human`-tagged items)

| ID | Task | Needs |
|----|------|-------|
| P0.3 | Confirm registration's declared-prior-work note | Human action |
| P2.3 | Run acoustic coupling test physically | Hardware |
| P3.1 | Place actual 2G voice call | Two phones + 2G |
| P3.2 | Hand recorded WAV files to agent | WAV from P3.1 |
| P3.5 | Repeat with updated parameters | After P3.3/P3.4 |
| P4.4 | Sanity-review UI as non-technical user | Human feedback |
| P6.3 | Repeat acoustic/call tests on different devices | Hardware |
| P7.5 | Demo video (≤3 min) | Screen recording |
| P7.7 | Facebook post | Human action |
| P7.8 | Fill in team member names | Human info |
| P8.1–P8.5 | Final submission steps | Human actions |

---

## Key Decisions & Constants

```python
DEFAULT_SAMPLE_RATE = 44100  # Hz
DEFAULT_BAUD_RATE = 50       # bps
DEFAULT_FREQ_MARK = 600      # Hz (binary 1)
DEFAULT_FREQ_SPACE = 1200    # Hz (binary 0)
DEFAULT_FEC_NSYM = 32        # RS symbols (corrects 16 byte errors)
MAX_PAYLOAD_SIZE = 160       # bytes
CALIBRATION_FREQ = 900       # Hz
```

---

## How to Resume

1. Read this file for context
2. Check `TODO.md` for current progress
3. Check `NOTES.md` for BER tuning data
4. Run `pytest tests/ -v` to verify everything still passes
5. The remaining work is mostly `human`-tagged physical testing tasks
