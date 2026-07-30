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
