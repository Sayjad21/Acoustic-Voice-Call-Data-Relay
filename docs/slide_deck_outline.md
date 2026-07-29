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
