# Acoustic Relay — Technical Notes

## Parameter Decisions

### Chosen Default Parameters
- **Baud rate:** 50 bps
- **Mark frequency:** 600 Hz (binary 1)
- **Space frequency:** 1200 Hz (binary 0)
- **Sample rate:** 44100 Hz
- **FEC:** Reed-Solomon with 32 error-correction symbols (nsym=32)

### Rationale
- 600 Hz and 1200 Hz are well inside the 300–3400 Hz telephone passband, away from band edges where filter rolloff causes distortion.
- 50 baud is intentionally very low — AMR vocoder (CELP-based) is designed for speech, not arbitrary tones. Lower baud rate = longer tone duration per bit = more robust detection through codec distortion.
- Frequency spacing of 600 Hz (1200 - 600) provides strong discrimination between mark and space tones, reducing bit errors from spectral leakage.
- RS(32) can correct up to 16 byte errors per block — aggressive redundancy trades throughput for reliability, which is the right trade-off for a crisis communication tool.

## BER Tuning Results

*To be populated after Phase 1.6 tuning loop runs.*

| Baud Rate | Mark (Hz) | Space (Hz) | FEC nsym | SNR (dB) | BER (%) | Notes |
|-----------|-----------|------------|----------|----------|---------|-------|
| 50 | 600 | 1200 | 32 | 30 | TBD | |
| 50 | 600 | 1200 | 32 | 25 | TBD | |
| 50 | 600 | 1200 | 32 | 20 | TBD | |
| 50 | 600 | 1200 | 32 | 15 | TBD | |
| 100 | 600 | 1200 | 32 | 25 | TBD | |
| 100 | 800 | 1600 | 32 | 25 | TBD | |

## Channel Simulation vs Real Call

*To be populated after Phase 3 real-call testing.*

### Simulation Accuracy
- Where was the simulation optimistic?
- Where was the simulation pessimistic?
- What did the real AMR pipeline do that the simulation didn't capture?

## Blockers Log

*Log any blockers here instead of burning time. Flag for human review.*

| Date | Task | Blocker | Resolution |
|------|------|---------|------------|
| | | | |

## Tuning History

*Log parameter changes and their effects here.*

| Change | Before | After | Effect |
|--------|--------|-------|--------|
| | | | |
