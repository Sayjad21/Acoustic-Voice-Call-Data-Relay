# Project Progress: Acoustic Voice Call Data Relay

## What Has Been Completed (Phase 1-5)
1. **Core FSK Modulation/Demodulation (`fsk.h`)**
   - Implemented standard Goertzel-based FSK demodulation.
   - Frequency shift keying generates 1200 Hz (Mark) and 2200 Hz (Space) tones at 48kHz audio sample rate.
2. **Framing & CRC (`framing.h`)**
   - Packets are structured with `[SYNC (0xAA 0x55)] [LENGTH] [TYPE] [PAYLOAD] [CRC32]`.
   - Protects against malformed data on the audio channel.
3. **Forward Error Correction (`fec.h`)**
   - Integrated `libcorrect` Reed-Solomon (RS 255,223).
   - Generates 32 bytes of parity per block, capable of fixing up to 16 corrupted bytes per block.
4. **Semantic Compression (`semantic_compression.h`)**
   - Compresses common emergency phrases (e.g., "SOS - MEDICAL EMERGENCY") down to 2 bytes.
   - Falls back to raw ASCII for non-dictionary text.
5. **Analytical CNN Demodulator (`cnn_inference.h`)**
   - Replaced a mock CNN with a mathematically robust Gabor filter approach.
   - Performs convolution at target frequencies, avoiding the need for pre-trained AI models while maximizing accuracy in noisy environments.
6. **Jami Plugin Integration (`AcousticRelayMediaHandler`)**
   - Hooks into Jami's `CallMediaHandler` to intercept live audio frames (`AV_SAMPLE_FMT_FLTP` and `AV_SAMPLE_FMT_S16`).
   - Injects FSK tones during `Send` mode.
   - Collects frames during `Receive` mode.
   - Exposes preferences (Message, Mode, SOS Beacon) to the Jami user interface.

## Current Status
The plugin successfully builds and its settings appear in the Jami UI. However, during live testing, the audio injection/extraction is not executing because the Jami Daemon is failing to instantiate the plugin's `CallMediaHandler`.

The most likely culprit is a **Daemon Restart Failure**. Jami runs in two parts: the Client (UI) and the Daemon (`dring` / `jamid`). Restarting the client does not always restart the background daemon, meaning the daemon is holding onto an older version of the plugin (or no plugin at all) in memory.

## Next Phase
Execute `todo_v3.md` to properly diagnose the daemon, verify the `.so` loading using `jamid` directly, and finalize the live call testing.
