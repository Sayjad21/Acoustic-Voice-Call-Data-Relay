# Acoustic Voice-Call Data Relay — 72-Hour Implementation Plan

Companion to the [deep-dive](Acoustic-Voice-Call-Data-Relay-Deep-Dive.md). This is the execution plan for the sprint: **28 July 00:00 → 30 July 23:59 BST**. Today (28 July) is Day 1 — this plan assumes you are starting at or near Hour 0.

Scope is locked to the deep-dive's §6 "✅ বানাও" list: FSK encode/decode proof-of-concept → acoustic coupling lab test → real 2G call test → small structured payload + FEC. Everything marked ❌ there (big file transfer, adaptive modulation) stays out. Voicemail-drop stays a slide-deck roadmap item only.

---

## 0. How to use this document (read this first if you're an agent)

- Work top to bottom. Each task has an **ID**, **owner** (`agent` = fully doable by an AI coding agent unsupervised, `human` = needs physical hardware/hands/a real phone call, `agent+human` = agent prepares it, human executes the physical step and feeds results back), and a **Definition of Done (DoD)** that is checkable, not vague.
- Commit after every completed task, not every phase. Small, incremental, buildable commits — this repo's commit history is graded evidence (Section 06, rule 05). Suggested message format: `[P1.3] FSK demodulator: Goertzel-based tone detection, round-trip test passing`.
- Do not skip a `human` task and mark it done from a simulation alone. Simulated-channel tests (Phase 1) are necessary but not sufficient — the deep-dive is explicit that AMR vocoder distortion is only provable on a real call.
- If a task's DoD can't be met after 2-3 focused attempts, stop, log the blocker in `NOTES.md`, and move to the next non-dependent task rather than burning the clock. Flag it for the human to look at.
- Keep a running `TODO.md` mirroring this plan's checkboxes so progress survives context resets between agent sessions.

---

## 1. Stack recommendation (pick this unless you have a strong reason not to)

**Python** for the DSP core (`numpy`, `scipy.signal`, `reedsolo`, `sounddevice`), reasons specific to agentic building:

- Huge amount of agent training data on numpy/scipy DSP — fewer hallucinated APIs than niche audio libraries.
- Fully offline-testable: synthetic waveforms + `scipy.signal` filters simulate the telephone band, noise, and narrowband resampling without touching a microphone or a phone call. This gives the agent a tight write→test→iterate loop for the hardest, riskiest part of the whole project (Phase 1) before any hardware is involved.
- `sounddevice`/`pyaudio` gives cross-platform mic/speaker I/O for the acoustic-coupling step with a few lines of code.
- CLI is an explicitly allowed form factor (Section 05) — no app-store dependency risk for the MVP.
- A thin **Streamlit** app on top (single file, agent can write it in under an hour) gives a live waveform/spectrogram visualizer and a "sending... 40%... decoded: 'safe, at shelter B'" progress UI for free — this directly serves the Presentation & Usability criterion the deep-dive flagged as needing exactly this.

```
acoustic-relay/
├── core/
│   ├── framing.py       # payload -> header+CRC+FEC frame, and back
│   ├── fec.py           # Reed-Solomon / Hamming encode-decode wrappers
│   ├── modem.py         # FSK modulate(bits)->samples, demodulate(samples)->bits
│   └── channel_sim.py   # bandpass filter, noise, 8kHz resample, AMR-ish distortion for offline testing
├── io/
│   ├── audio_io.py      # mic capture / speaker playback (sounddevice)
│   └── calibration.py   # gain/volume auto-calibration
├── app/
│   ├── cli.py           # `send "text"` / `listen` CLI entrypoints
│   └── demo_ui.py       # Streamlit visualizer + demo control panel
├── tests/
│   ├── test_framing.py
│   ├── test_fec.py
│   ├── test_modem_roundtrip.py       # pure digital round-trip
│   └── test_modem_channel_sim.py     # round-trip through simulated impaired channel
├── docs/                 # architecture diagram, test logs from real call sessions
├── NOTES.md              # blockers, parameter decisions, tuning history
├── TODO.md               # live mirror of this plan's checkboxes
├── README.md
└── LICENSE                # MIT
```

If the team ends up >1 person, the four `core/`, `io/`, `app/`, `docs+submission` directories are natural parallel workstreams with a clean interface boundary (`core` exposes `bits_to_samples` / `samples_to_bits`; `io` exposes `play(samples)` / `record(duration)`).

---

## 2. Phase 0 — Setup (Hour 0–2, `agent+human`)

- [ ] **P0.1** `agent` — Init repo, `LICENSE` (MIT — matches the deep-dive's own recommendation and Track A's permissive-license steer), `.gitignore`, empty package skeleton per §1 layout, first commit.
- [ ] **P0.2** `agent` — `README.md` skeleton: problem statement placeholder, setup instructions placeholder, architecture diagram placeholder (reuse the ASCII diagram from the deep-dive §5), data-collection statement — **required by Code of Conduct**: state plainly that this tool does not collect, store, or transmit any personal data to a server; all processing is local/peer-to-peer. This one paragraph is a submission-completeness item, write it now while it's fresh, not at Hour 70.
- [ ] **P0.3** `human` — Confirm registration's declared-prior-work note matches reality (idea was conceived pre-sprint per the deep-dive doc, implementation starts now) — this is already satisfied by the plan itself but double-check the registration form text says so.
- [ ] **P0.4** `agent` — `TODO.md` generated from this plan's checkboxes.

**DoD:** `git log` shows ≥3 small commits, repo builds/installs (`pip install -e .` or equivalent) with zero code yet, README has all section headers even if empty.

---

## 3. Phase 1 — DSP Core Engine (Hour 2–18, `agent`, fully offline-testable)

This is the highest-risk, highest-value phase and the one best suited to unsupervised agent work — everything here is a pure function with a deterministic test.

- [ ] **P1.1 Framing** — `core/framing.py`: `frame(payload: bytes) -> bytes` prepends a short header (length, message-type byte for future extension) and a CRC16 checksum; `unframe(bytes) -> (payload, ok: bool)` validates the CRC.
  **DoD:** `test_framing.py` — round-trip identity for payloads from 1 byte up to 160 bytes (the deep-dive's target ceiling); corrupted-byte input returns `ok=False`, never throws.

- [ ] **P1.2 FEC** — `core/fec.py`: wrap Reed-Solomon (`reedsolo` package) or hand-rolled Hamming(7,4) if a dependency-free option is preferred. Expose `fec_encode(bytes) -> bytes`, `fec_decode(bytes) -> bytes | None`.
  **DoD:** `test_fec.py` — recovers correctly from N-byte corruption up to the code's stated error-correction budget; returns `None` (not a wrong-but-silent answer) when corruption exceeds that budget.

- [ ] **P1.3 FSK modulator** — `core/modem.py::modulate(bits) -> np.ndarray`. Two-tone (or 4-tone for higher throughput) FSK, target baud rate **low** — start at 50–100 baud, not classic modem speeds (V.34/Bell 202 territory is explicitly ruled out per the deep-dive §4.1). Tone frequencies inside the 300–3400 Hz telephone passband, away from the band edges.
  **DoD:** output is a valid float32 waveform at a declared sample rate; visually/programmatically confirms expected frequency content via FFT at known bit positions.

- [ ] **P1.4 FSK demodulator** — `core/modem.py::demodulate(samples) -> bits`. Goertzel algorithm (cheap, robust, exactly the classic tone-detection tool for this) or a simple matched filter per tone.
  **DoD:** `test_modem_roundtrip.py` — `demodulate(modulate(bits)) == bits` for randomized bit sequences, 100% pass over ≥50 trials, no channel impairment yet.

- [ ] **P1.5 Channel simulator** — `core/channel_sim.py`: bandpass filter to 300–3400 Hz, additive noise at a configurable SNR, resample to 8 kHz (narrowband speech rate) to approximate what survives a GSM AMR pipeline. If `ffmpeg` with an AMR codec is available in the environment, add an optional real-codec pass (`ffmpeg -i in.wav -ar 8000 -ac 1 -c:a libopencore_amrnb out.amr`) as a stronger proxy than the filter-only simulation — this is the closest an agent can get to §4.1's core risk without a live call.
  **DoD:** function is deterministic given a seed; produces audibly/measurably degraded but structurally similar output.

- [ ] **P1.6 Tuning loop** — run `modulate → channel_sim → demodulate` in a loop across baud rate × tone spacing × FEC redundancy combinations, log bit-error-rate (BER) per combination to `NOTES.md`. Pick the lowest-baud/highest-redundancy combination that survives the *AMR-passed* simulation (if `ffmpeg`+AMR available) at 0% BER over ≥50 trials; otherwise use the filter-only simulation and flag in `NOTES.md` that this parameter set is provisional pending Phase 3's real-call test.
  **DoD:** one documented parameter set (baud rate, tone frequencies, FEC scheme) becomes the default in `core/modem.py`, with the BER table saved in `NOTES.md` for the slide deck later (this table is a technical-depth signal for judges — don't discard it).

**Phase 1 exit gate:** offline round-trip works at 0% BER through the best available simulated channel. If this gate isn't clean, do not proceed to real-call testing in Phase 3 — burning a live-call attempt on parameters that already fail in simulation wastes the scarcest resource (human time on a real phone).

---

## 4. Phase 2 — Acoustic I/O Layer (Hour 14–28, `agent+human`, overlaps Phase 1 tail)

- [ ] **P2.1** `agent` — `io/audio_io.py`: `play(samples, samplerate)` and `record(duration, samplerate) -> np.ndarray` via `sounddevice`. Keep this a thin wrapper — no DSP logic here, that all lives in `core/`.
- [ ] **P2.2** `agent` — CLI commands: `python -m app.cli send "message"` (frame → FEC → modulate → play) and `python -m app.cli listen` (record → demodulate → FEC-decode → unframe → print).
  **DoD:** on a single machine, running `listen` in one process and `send` in another, with the laptop's own speaker near its own mic (or two laptops on a desk), successfully decodes text end-to-end through open air. This is the **first real acoustic-coupling proof**, no phone call involved yet.
- [ ] **P2.3** `human` — Run P2.2's test physically (agent cannot operate a speaker/mic pair in the real world). Feed back: did it decode correctly, what volume/distance worked, any observed clipping/echo.
- [ ] **P2.4** `agent` — Auto-gain calibration in `io/calibration.py` using P2.3's feedback: a short calibration tone sent before the payload so the receiver can normalize levels automatically instead of requiring manual volume tuning per attempt.
- [ ] **P2.5** `agent` — Add live waveform + spectrogram view to `app/demo_ui.py` (Streamlit), wired to the same `core`/`io` functions as the CLI. This becomes the demo-video centerpiece and directly answers the deep-dive's §7 Presentation concern about the demo being "just noise" without a visual.

**DoD for Phase 2:** two independent devices, open-air acoustic coupling (no phone call yet), reliably exchange a short text message, repeatably (≥8/10 attempts), with a visible progress/decode UI.

---

## 5. Phase 3 — Real 2G Voice Call Validation (Hour 24–40, `human`-critical checkpoint)

This is the phase the deep-dive calls "the real proof, the moment to show judges" — and the one an agent categorically cannot do alone. Budget real calendar time for this, including possible failed attempts and re-tuning cycles.

- [ ] **P3.1** `human` — Two phones (button phone + smartphone running the app, or two smartphones), place an actual 2G voice call between them. Hold sender phone's speaker near a device running the app in `listen` mode (acoustic coupling across the live call), or route it however the physical setup requires. Record the raw received audio to a file regardless of whether decoding succeeds.
- [ ] **P3.2** `human` — Hand the recorded WAV file(s) to the agent.
- [ ] **P3.3** `agent` — Offline-analyze the real recording: run it through `demodulate()` directly, and separately inspect its spectrum vs. the pre-call clean signal to characterize what the real AMR pipeline actually did (compare against the Phase 1 simulated distortion — note where the simulation was optimistic or pessimistic, log it in `NOTES.md`).
- [ ] **P3.4** `agent` — Re-tune baud rate / tone spacing / FEC redundancy based on P3.3's findings, re-run the Phase 1 offline test suite with updated parameters to confirm it still passes there.
- [ ] **P3.5** `human` — Repeat P3.1 with updated parameters. Iterate P3.1→P3.4 until reliable (target: correct decode on ≥7/10 real-call attempts for a short payload, e.g. a GPS coordinate or a short preset code).

**DoD:** at least one clean, reproducible successful decode over an actual live 2G voice call, on record (recording saved to `docs/` as evidence and as raw material for the demo video). If reliability plateaus below the target, that's fine — document the real BER honestly rather than overclaiming; the deep-dive already flags overclaiming bitrate/reliability as a specific judge-visible risk.

**Go/no-go:** if by Hour 40 no real-call decode has ever succeeded even once, pivot the live demo to the acoustic-coupling-without-a-call version from Phase 2 (still genuinely works and is still novel) and be explicit in the write-up that the live-2G-call path is validated offline via P3.3's analysis but not yet reliable end-to-end. Honest partial success beats a live demo that fails on stage.

---

## 6. Phase 4 — Application / Demo Layer (Hour 34–52, `agent`, light `human` review)

- [ ] **P4.1** `agent` — Structured payload presets: emergency status codes ("safe", "need help", "medical emergency"), GPS coordinate capture-and-send (grab device location, encode as compact lat/long, well under the 160-byte ceiling), free-short-text input (~160 bytes, SMS-length parity is a good judge-facing anchor).
- [ ] **P4.2** `agent` — Wire P4.1 into both the CLI and the Streamlit demo UI.
- [ ] **P4.3** `agent` — Error/edge-case handling: payload too long → reject with a clear message before attempting to send (never silently truncate); decode failure → show "checksum failed, retry" rather than garbage text.
- [ ] **P4.4** `human` — Sanity-review the UI copy and flow as a non-technical user would see it (this is a `human` task specifically because "is this usable by the intended user" is a judged, subjective criterion an agent can't self-assess well).

**DoD:** a person who did not write the code can, unaided, send one of the three payload types and see it decoded on the receiving end, via the UI alone.

---

## 7. Phase 5 — Anti-Blocking Hardening (Hour 50–58, `agent`, stretch — pick 2, not all 9)

Per the deep-dive's §4.5 threat table, most of the 9 additional attack vectors are describe-only for a 72h scope (true audio steganography, ML-classifier evasion, and legal/insider mitigations are organizational or research-level, not weekend-buildable). Pick the two cheapest, most demonstrable ones:

- [ ] **P5.1** `agent` — Frequency hopping: instead of fixed tone pairs, derive tone frequency from a shared pseudo-random sequence (seeded by a pre-shared key or message counter) so a simple fixed-frequency notch filter can't trivially strip the signal. Keep it simple — a PRNG-seeded lookup table, not a cryptographic protocol.
- [ ] **P5.2** `agent` — Call-pattern blending: when running over an actual call (Phase 3 path), pad the data burst with a few seconds of silence-avoiding low-level tone or (if feasible) sit the data burst between short recorded/live speech segments, so the whole call isn't 100% pure tone. Document, don't over-engineer.
- [ ] Everything else in the §4.5 table (E, F, G, I–M) — write into the slide deck as "identified and analyzed, roadmap item" rather than attempting to build. This is explicitly the deep-dive's own recommendation (§10 final verdict) and keeps scope disciplined.

**DoD:** P5.1 and P5.2 are optional — only mark this phase's exit gate met if Phases 1–4 are already fully done with time to spare. Never let this phase eat time budgeted for Phase 6/7.

---

## 8. Phase 6 — Resilience & Regression Testing (Hour 52–62, `agent`, `human` spot-checks)

- [ ] **P6.1** `agent` — GitHub Actions CI: run the full offline test suite (`test_framing.py`, `test_fec.py`, `test_modem_roundtrip.py`, `test_modem_channel_sim.py`) on every push. This is a free, visible technical-execution signal for judges browsing the repo.
- [ ] **P6.2** `agent` — Expand the channel-sim test matrix: multiple SNR levels, multiple simulated codec passes (if AMR/ffmpeg available), confirm the locked-in Phase 1 parameters still hold with margin, not just barely passing.
- [ ] **P6.3** `human` — Repeat the acoustic-coupling test (Phase 2) and, time-permitting, the real-call test (Phase 3) once more each, on a different device pair than originally used, to catch device-specific speaker/mic quirks before the demo.
- [ ] **P6.4** `agent` — Explicit graceful-degradation check for the Track A bonus criterion: confirm and document — no internet used anywhere in the send/receive path, no SMS/data channel touched, works on any device with a mic+speaker (state plainly in the README that a button-phone user alone cannot run the app itself — it requires an encode/decode-capable device on both ends, per the deep-dive's own honesty note in §7/§8. Don't let marketing copy overclaim this).

**DoD:** CI green on `main`, at least one successful repeat test recorded, README's feasibility claims match exactly what was actually tested (no aspirational claims).

---

## 9. Phase 7 — Submission Assets (Hour 58–70, `agent` drafts, `human` finalizes/records)

Mapped directly to Section 07's completeness checklist:

- [ ] **P7.1** `agent` — Project title + one-line pitch (≤25 words).
- [ ] **P7.2** `agent` — Problem statement (≤200 words) — draft from deep-dive §1–§2.
- [ ] **P7.3** `agent` — Solution description (≤400 words) — draft from deep-dive §3 + §5, plus the honest trade-offs from §8 (a judge-credibility asset, not a liability — keep them in).
- [ ] **P7.4** `agent` — README finalized: setup + run instructions (must actually work — `human` should do a clean-machine test), architecture diagram, tech-stack + third-party components list, **AI-tool usage disclosure** (state clearly which parts were built with agentic coding assistance — Section 05 explicitly requires this, and it's a compliance risk to omit).
- [ ] **P7.5** `human` — Demo video (≤3 min): show the acoustic-coupling send/receive (Phase 2/4 UI), then the real-2G-call clip if Phase 3 succeeded, narrate the "why this matters" framing using the deep-dive's **humanitarian crisis-resilience framing, not anti-government-evasion framing** (§4.5's communication-strategy note — this matters for Code-of-Conduct alignment and judge credibility).
- [ ] **P7.6** `agent` — Slide deck outline (6–10 slides): problem → mechanism → live demo screenshot/GIF → the honest trade-offs table from deep-dive §8 → BER tuning table from `NOTES.md` (technical-depth signal) → roadmap (voicemail-drop, adaptive modulation, §4.5's unbuilt items E/F/G/I–M). `human` turns outline into actual slides/visuals.
- [ ] **P7.7** `human` — Record and publish the public Facebook post per Section 8's exact requirements: project name, track (Crisis Tech), one-line description, demo video/link, `#JulyHackathon2026` hashtag, tag/link the official event page. Must stay public and unedited-reach until 1 Aug 23:59.
- [ ] **P7.8** `agent` — Team member list with roles, compiled into the submission form content.

**DoD:** every checkbox in this phase has a corresponding filled field ready to paste into `hackathon2026.jrabd.org` before Hour 70, leaving buffer before the hard 30 July 23:59 deadline.

---

## 10. Phase 8 — Final Submission & Social Engagement (Hour 70–72, then through 1 Aug 23:59)

- [ ] **P8.1** `human` — Submit through the official site only (email/social submissions don't count per Section 07).
- [ ] **P8.2** `human` — Confirm repo is public, license file present, submit repo URL through the site (private/renamed repo at deadline = zero on the GitHub engagement component — this is a hard, unforgiving rule, double-check it).
- [ ] **P8.3** `human` — Publish the Facebook post (P7.7), submit the post URL through the site.
- [ ] **P8.4** `human` — Share the repo/post through legitimate channels only — no bought stars/reactions, no bot accounts, no star-exchange rings (Section 08 rules are explicit that this results in a score of zero and possible disqualification, not just a penalty).
- [ ] **P8.5** `human` — Monitor that the Facebook post stays public and unedited in reach settings through 1 Aug 23:59.

**DoD:** submission confirmed complete on the site, repo public with stars trending organically, Facebook post live and compliant, nothing further to do until results on 2 Aug.

---

## 11. Risk register (carried over from the deep-dive, kept visible here)

| Risk | Phase it bites in | Mitigation already in this plan |
|---|---|---|
| AMR vocoder destroys the signal in practice, not just in theory | Phase 3 | Phase 1's channel simulator + tuning loop front-loads parameter discovery before burning real-call attempts |
| Live demo fails on stage | Phase 3/Demo | Phase 3's go/no-go gate — fall back to acoustic-coupling-without-a-call if real-call reliability doesn't converge |
| Overclaiming bitrate/button-phone-usability to judges | Phase 7 | P6.4 + P7.3 explicitly lock claims to what was actually tested |
| Scope creep into big-file-transfer or adaptive modulation | All phases | Explicitly out of scope per deep-dive §6, not listed anywhere in this plan's task list |
| Squashed/late commit history looking non-incremental | All phases | §0's per-task commit discipline |
| Missing AI-tool disclosure (compliance risk) | Phase 7 | P7.4 makes it an explicit checklist item |

---

*Companion document to [Acoustic-Voice-Call-Data-Relay-Deep-Dive.md](Acoustic-Voice-Call-Data-Relay-Deep-Dive.md).*
