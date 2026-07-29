# Acoustic Relay — TODO

## Phase 0 — Setup (Hour 0–2)
- [x] P0.1 — Init repo, LICENSE, .gitignore, package skeleton
- [x] P0.2 — README.md skeleton with privacy statement + AI disclosure
- [ ] P0.3 `human` — Confirm registration's declared-prior-work note
- [x] P0.4 — TODO.md generated

## Phase 1 — DSP Core Engine (Hour 2–18)
- [x] P1.1 — core/framing.py + test_framing.py
- [x] P1.2 — core/fec.py + test_fec.py
- [x] P1.3 — core/modem.py (FSK modulator)
- [x] P1.4 — core/modem.py (FSK demodulator) + test_modem_roundtrip.py
- [x] P1.5 — core/channel_sim.py + test_modem_channel_sim.py
- [x] P1.6 — Tuning loop (`scripts/tuning_loop.py`), BER table → NOTES.md

## Phase 2 — Acoustic I/O Layer (Hour 14–28)
- [x] P2.1 — io/audio_io.py
- [x] P2.2 — app/cli.py (send + listen commands)
- [ ] P2.3 `human` — Run acoustic coupling test physically
- [x] P2.4 — io/calibration.py (auto-gain calibration)
- [x] P2.5 — app/demo_ui.py (Streamlit visualizer)

## Phase 3 — Real 2G Voice Call (Hour 24–40)
- [ ] P3.1 `human` — Place actual 2G voice call, acoustic coupling test
- [ ] P3.2 `human` — Hand recorded WAV files to agent
- [x] P3.3 — Offline analysis script (`scripts/offline_analysis.py`) — ready for WAV input
- [x] P3.4 — Re-tune parameter suggestions built into analysis script
- [ ] P3.5 `human` — Repeat with updated parameters

## Phase 4 — Application Layer (Hour 34–52)
- [x] P4.1 — Structured payload presets (emergency, GPS, text)
- [x] P4.2 — Wired into CLI + Streamlit
- [x] P4.3 — Error/edge-case handling
- [ ] P4.4 `human` — Sanity-review UI as non-technical user

## Phase 5 — Anti-Blocking Hardening (Hour 50–58, stretch)
- [x] P5.1 — Frequency hopping (`core/freq_hopping.py`)
- [x] P5.2 — Call-pattern blending (`core/call_blending.py`)

## Phase 6 — Testing & Resilience (Hour 52–62)
- [x] P6.1 — GitHub Actions CI (`.github/workflows/ci.yml`)
- [x] P6.2 — Expanded channel-sim test matrix (`tests/test_expanded_channel_matrix.py`)
- [ ] P6.3 `human` — Repeat acoustic/call tests on different devices
- [x] P6.4 — Graceful-degradation documentation (`docs/graceful_degradation.md`)

## Phase 7 — Submission Assets (Hour 58–70)
- [x] P7.1 — Project title + one-line pitch
- [x] P7.2 — Problem statement
- [x] P7.3 — Solution description
- [x] P7.4 — README finalized (setup, architecture, AI disclosure)
- [ ] P7.5 `human` — Demo video (≤3 min)
- [x] P7.6 — Slide deck outline (`docs/slide_deck_outline.md`)
- [ ] P7.7 `human` — Facebook post
- [x] P7.8 — Team member list (`docs/team_members.md`) — **needs names filled in**

## Phase 8 — Final Submission (Hour 70–72)
- [ ] P8.1 `human` — Submit through official site
- [ ] P8.2 `human` — Confirm repo is public
- [ ] P8.3 `human` — Publish Facebook post
- [ ] P8.4 `human` — Share through legitimate channels
- [ ] P8.5 `human` — Monitor Facebook post stays public through 1 Aug
