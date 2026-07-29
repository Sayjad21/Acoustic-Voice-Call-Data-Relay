# Graceful Degradation — Acoustic Relay

This document describes how the Acoustic Relay system degrades under adverse conditions and the automatic/manual mitigations available at each level.

---

## Degradation Tiers

The system operates across a spectrum of conditions.  This table summarises the expected behaviour at each tier and the recommended response.

| Tier | Condition | Expected Behaviour | Mitigation |
|------|-----------|--------------------|------------|
| **T0 — Ideal** | Clean channel, close proximity | 100% decode success, 0% BER | None needed |
| **T1 — Moderate** | SNR 20–30 dB (some background noise) | 0% BER after FEC; occasional raw bit errors corrected transparently | System self-corrects via FEC |
| **T2 — Noisy** | SNR 15–20 dB (loud environment) | FEC corrects most frames; occasional decode failures | Retry transmission; move closer; reduce ambient noise |
| **T3 — Hostile** | SNR 10–15 dB (very noisy) | Frequent FEC failures; sync may still be found | Switch to lower baud rate (25 baud); increase FEC to RS(48); shorten payload |
| **T4 — Unusable** | SNR < 10 dB or heavy codec distortion | Sync word not found; no decode possible | Wait for quieter conditions; use different phones; try wired acoustic coupling |

---

## Automatic Recovery Mechanisms

### 1. Reed-Solomon Forward Error Correction
- **Default:** RS(32) — corrects up to 16 byte errors per block.
- **Behaviour:** Up to ~20% raw byte errors are silently corrected.  The user never sees corrupted data; the system either delivers the correct message or reports failure.
- **No silent corruption:** The CRC-16 checksum inside the frame ensures that a mis-corrected message is always caught.

### 2. Sync-word detection
- **32-bit preamble** of alternating 1/0 tones lets the receiver lock onto the baud timing.
- **16-bit Barker-like sync word** marks the start of data.
- **Failure mode:** If the sync word is not found, the receiver cleanly reports "no signal detected" rather than producing garbage output.

### 3. Auto-gain calibration
- A 0.5 s calibration tone (900 Hz) precedes every transmission.
- The receiver measures the received amplitude and normalises all subsequent audio automatically.
- **Failure mode:** If the calibration tone is too weak to detect, gain defaults to 1.0 (passthrough).

---

## User-Facing Failure Messages

The system provides clear, actionable feedback at every failure point:

| Failure Point | User Message | Suggested Action |
|---------------|-------------|------------------|
| Sync not found | *"No valid signal detected."* | Move devices closer, increase volume, reduce background noise |
| FEC decode failed | *"Data corrupted beyond FEC recovery."* | Retry with less noise or closer proximity |
| CRC mismatch | *"Frame validation failed."* | Automatic — user sees "decode failed" |
| Payload too long | *"Message too long (N bytes, max 160)."* | Shorten the message |

---

## Parameter Tuning for Degraded Channels

When conditions are poor, the following parameter adjustments can help.  These are available via CLI flags and the Streamlit UI sidebar.

| Parameter | Default | Degraded-Channel Setting | Effect |
|-----------|---------|--------------------------|--------|
| Baud rate | 50 bps | 25 bps | Doubles tone duration → better detection through noise |
| FEC symbols | 32 | 48 | Corrects up to 24 byte errors (from 16) at cost of longer transmission |
| Mark frequency | 600 Hz | 800 Hz | May avoid band-edge rolloff on some handsets |
| Space frequency | 1200 Hz | 1600 Hz | Paired with mark for wider separation |

### Automatic parameter recommendations (roadmap)

Future versions will implement **adaptive modulation**: the system probes the channel with a short test pattern and automatically selects the optimal baud rate and FEC level.  This is not yet implemented but is architecturally straightforward — the calibration tone infrastructure already supports channel probing.

---

## Real-Call vs Simulation Gap

The channel simulator (`core/channel_sim.py`) applies:
1. Bandpass filtering (300–3400 Hz)
2. Narrowband resampling (44.1 kHz → 8 kHz → 44.1 kHz)
3. Additive white Gaussian noise
4. Optional real AMR codec pass (via ffmpeg)

**Known optimistic assumptions:**
- AWGN noise is simpler than real-world interference (e.g., crosstalk, burst noise).
- The bandpass filter is a clean Butterworth; real handset microphones have irregular frequency responses.
- No simulation of acoustic coupling effects (speaker-to-mic transfer function, room reflections).

**Known pessimistic assumptions:**
- No simulation of AMR codec's built-in noise suppression, which can actually *help* by cleaning up background noise before our demodulator processes the signal.

---

## Edge Cases and Known Limitations

1. **Maximum payload:** 160 bytes.  Exceeding this is rejected at the application layer before any DSP processing.
2. **Minimum signal length:** A single-byte payload still requires ~6 seconds of audio (preamble + sync + FEC overhead + data).  There is no "instant" mode.
3. **Clock drift:** Long transmissions (>30 s) may suffer from sample-rate mismatch between sender and receiver devices.  The preamble handles initial sync but does not continuously track drift.
4. **Concurrent signals:** The system does not multiplex; two simultaneous transmissions on the same call will collide.
5. **VoLTE:** Voice-over-LTE uses different codecs (EVS/AMR-WB).  The system is untested on VoLTE and may require re-tuning.

---

## Failure Recovery Flowchart

```
Transmission attempt
        │
        ▼
  Sync found? ──No──▶ "No signal" → Retry closer / louder
        │
       Yes
        ▼
  FEC decode OK? ──No──▶ "Data corrupted" → Retry / lower baud / more FEC
        │
       Yes
        ▼
  CRC valid? ──No──▶ "Frame invalid" → Retry
        │
       Yes
        ▼
  ✅ Message delivered
```

---

*Last updated: July 2026*
