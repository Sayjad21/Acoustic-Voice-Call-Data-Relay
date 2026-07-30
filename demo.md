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
