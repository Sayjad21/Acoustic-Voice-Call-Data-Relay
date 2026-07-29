# Acoustic Relay — Jami Integration TODO (v2)

## Phase 0 — Environment Setup 
- [x] P0.1 `human` — Clone Jami plugins and daemon repositories
- [x] P0.2 `human` — Install Jami Plugin SDK requirements
- [x] P0.3 `human` — Generate the `AcousticRelay` plugin skeleton with the SDK
- [x] P0.4 — Port manual creation of source files (C++ and headers)

## Phase 1 — Port DSP Core to C++
- [x] P1.1 — Create `fsk.h` (FSK Modulator / Goertzel Demodulator)
- [x] P1.2 — Create `framing.h` (Framing + CRC16)
- [x] P1.3 — Create `fec.h` (Reed-Solomon FEC wrapper)
- [x] P1.4 — Create `bitops.h` (Bit ↔ byte conversion)

## Phase 2 — Implement the MediaHandler Plugin
- [x] P2.1 — Understand the Jami `CallMediaHandler` API
- [x] P2.2 — Implement the audio observer (`AcousticRelayMediaHandler.h`)
- [x] P2.3 — Implement the MediaHandler bridge (`AcousticRelayMediaHandler.cpp`)
- [x] P2.4 — Handle AVFrame sample formats (FLTP, S16)

## Phase 3 — Plugin Preferences & UI
- [x] P3.1 — Define preferences in `preferences.json`
- [x] P3.2 — Update `manifest.json`

## Phase 4 — Build & Test
- [x] P4.1 `human` — Build for Linux (`AcousticRelay.jpl`)
- [ ] P4.2 `human` — Install in Jami Desktop
- [ ] P4.3 `human` — Test with two Jami Desktop instances (LAN/WiFi)
- [ ] P4.4 `human` — Build for Android
- [ ] P4.5 `human` — Test on physical Android devices over P2P calls

## Phase 5 — Advanced Features (Future Enhancements)
- [ ] P5.1 — Neural Demodulation (1D CNN) integration
- [ ] P5.2 — Semantic compression to break 160-byte limit
- [ ] P5.3 — Silent SOS beacon background loop (Layer 3)
- [ ] P5.4 — Legitimate Reed-Solomon C++ implementation (Schifra/libcorrect)
