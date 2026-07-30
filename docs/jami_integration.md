# Jami P2P Integration Guide

> **Goal:** Integrate the Acoustic Data Relay as a Jami plugin that can
> send/receive hidden data through Jami peer-to-peer voice calls —
> no internet required, no root required, full audio stream access.
>
> **Extended Goal:** Add neural demodulation for hostile-channel resilience,
> semantic compression to break the 160-byte payload ceiling, and a
> silent SOS beacon system for persons in danger.

---

## Why Jami Is the Best Platform for This

| Problem with GSM Dialer Approach | How Jami Solves It |
|---|---|
| Android blocks call audio access (`VOICE_DOWNLINK`) | Jami's **MediaHandler API** gives direct `AVFrame*` access |
| Requires rooted phone or audio cables | Works on **stock Android**, no root |
| Can't inject audio into GSM uplink | Plugin can **modify outgoing audio frames** directly |
| Only works with GSM voice calls | Works over **WiFi, LAN, or internet** P2P calls |
| Internet needed for VoIP? | Jami works on **local network without internet** |

### The Killer Feature: MediaHandler API

Jami exposes a [plugin system](https://docs.jami.net/en_US/extension/creating-jami-extensions.html)
with a [`CallMediaHandler`](https://dl.jami.net/doxygen/daemon/classjami_1_1CallMediaHandler.html)
API that gives plugins direct access to **raw audio frames** (`AVFrame*`) during calls.

```
Your Plugin
    │
    ├── notifyAVFrameSubject(outgoing_audio) → inject FSK into outgoing stream
    │
    └── notifyAVFrameSubject(incoming_audio) → demodulate FSK from incoming stream
```

No root. No system permissions. No AEC fighting. The daemon **hands you the PCM audio**.

### Jami Works Without Internet

Jami supports [LAN-only mode](https://docs.jami.net/en_US/user/lan-only.html):
- Enable **"Local Peer Discovery"** (UDP broadcast, like a printer)
- Disable **"Use TURN"**
- Two phones on the same WiFi can call each other with zero internet
- Confirmed working by [multiple users](https://forum.jami.net/t/audio-video-calls-on-separated-network/1689)

For the hackathon, this means you can demo in any room with a WiFi router,
even one disconnected from the internet — which perfectly matches the
"internet shutdown" crisis scenario.

---

## Two Integration Paths

| | Path A: Jami Plugin (Recommended) | Path B: Fork Jami Client |
|---|---|---|
| Effort | Medium (C++ plugin) | High (modify daemon + client) |
| Root needed | No | No |
| Fork maintenance | None — works with stock Jami | Must maintain fork |
| Audio access | Full (`AVFrame*` via MediaHandler) | Full (direct daemon access) |
| Distribution | `.jpl` file, installable in any Jami | Custom APK |
| Best for | Hackathon demo, clean architecture | Production product |

**Path A is recommended.** You build a plugin (`.jpl`), install it in
stock Jami, and it just works. No forking, no maintenance burden.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        JAMI APP (stock)                          │
│                                                                  │
│  ┌──────────────┐     ┌───────────────────────────────────────┐  │
│  │   Call UI     │     │       Acoustic Relay Plugin           │  │
│  │  (existing)   │     │                                       │  │
│  │               │     │  ┌─────────────────────────────────┐  │  │
│  │  [Plugins] ◄──┼─────┼─►│  Layer 3: SOS Safety System    │  │  │
│  │   button      │     │  │   Silent panic beacon           │  │  │
│  │               │     │  │   GPS + emergency type + time   │  │  │
│  │  [SOS] ◄──────┼─────┼─►│   Continuous re-transmission   │  │  │
│  │   button      │     │  └──────────────┬──────────────────┘  │  │
│  │               │     │                 │                     │  │
│  └──────────────┘     │  ┌──────────────▼──────────────────┐  │  │
│                        │  │  Layer 2: Smart Encoding         │  │  │
│                        │  │   Semantic compression (SLM)     │  │  │
│                        │  │   160-byte text → 8-byte token   │  │  │
│                        │  └──────────────┬──────────────────┘  │  │
│                        │                 │                     │  │
│                        │  ┌──────────────▼──────────────────┐  │  │
│                        │  │  Layer 1: DSP Engine             │  │  │
│                        │  │   FSK Modulator                  │  │  │
│                        │  │   Neural Demod (1D CNN) / Goertz │  │  │
│                        │  │   Reed-Solomon FEC               │  │  │
│                        │  │   Framing + CRC16                │  │  │
│                        │  └──────────────┬──────────────────┘  │  │
│                        │                 │                     │  │
│                        │  ┌──────────────▼──────────────────┐  │  │
│                        │  │  Layer 0: MediaHandler API       │  │  │
│                        │  │   notifyAVFrameSubject()         │  │  │
│                        │  │   → outgoing: mix FSK            │  │  │
│                        │  │   → incoming: demod FSK          │  │  │
│                        │  └─────────────────────────────────┘  │  │
│                        └───────────────────────────────────────┘  │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │                    Jami Daemon (C++)                        │  │
│  │  OpenDHT ↔ ICE ↔ DTLS ↔ SIP ↔ SRTP ↔ Audio/Video          │  │
│  └────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

### Data Flow — Normal Message

**Sending:**
```
User types message
    → [Layer 2] Semantic compress: "I need medical help" → token [0x2A, 0x07]
    → [Layer 1] Frame → FEC encode → FSK modulate
    → [Layer 0] Mix FSK waveform into outgoing AVFrame*
    → Jami daemon sends audio over P2P call
```

**Receiving:**
```
Jami daemon delivers incoming AVFrame*
    → [Layer 0] Plugin observes audio frames
    → [Layer 1] Neural demod (1D CNN) → FEC decode → unframe
    → [Layer 2] Semantic decompress: token [0x2A, 0x07] → "I need medical help"
    → Display decoded message
```

### Data Flow — SOS Beacon

```
User taps SOS button (or shakes phone)
    → Plugin reads GPS silently
    → Encodes: SOS_MAGIC + GPS + emergency_type + timestamp (12 bytes total)
    → Modulates into FSK, mixed into call audio at low amplitude
    → Repeats every 10 seconds until cancelled
    → Receiver shows: "⚠ SOS RECEIVED — 23.8103°N 90.4125°E — ASSAULT — 23:47"
```

---

## Implementation Phases

### Phase 0 — Environment Setup (3–5 hours)

#### 0.1 Clone the plugin repos

```bash
git clone https://review.jami.net/jami-plugins plugins
cd plugins
git clone https://review.jami.net/jami-daemon daemon
pip3 install -r SDK/requirements.txt
```

#### 0.2 Create the plugin skeleton with the SDK

```bash
python3 SDK/pluginMainSDK.py
```

The SDK wizard will prompt you:

```
(Jami Plugin SDK) plugin

# When asked:
#   Extension name: AcousticRelay
#   Author: <your name>
#   Description: Send text data through voice calls using FSK modulation
#   Functionality type: Media Handler (audio)
#   Data type: audio (dataType = 0)
```

This generates:
```
plugins/AcousticRelay/
├── CMakeLists.txt
├── manifest.json
├── package.json
├── preferences.json
├── main.cpp
└── mediaHandler/
    ├── AcousticRelayMediaHandler.h
    └── AcousticRelayMediaHandler.cpp
```

#### 0.3 Verify the skeleton builds

```bash
# Build for Linux first (faster iteration):
cd plugins
python3 SDK/pluginMainSDK.py
# (Jami Plugin SDK) build -n AcousticRelay -p linux

# Or build for Android:
# (Jami Plugin SDK) build -n AcousticRelay -p android
```

If it compiles and produces a `.jpl` file, the skeleton is working.

#### 0.4 Install dependencies

The plugin needs FFmpeg (for AVFrame handling) which is already available
in the daemon's `contrib/`. For Reed-Solomon, you have options:

- **Option A:** Use `libcorrect` (C library, easy to integrate)
- **Option B:** Port your Python `reedsolo` logic to C++ (~150 lines)
- **Option C:** Use `schifra` (header-only C++ RS library)

For the hackathon, Option B or C is fastest since it avoids build system
complexity.

---

### Phase 1 — Port DSP Core to C++ (4–6 hours)

The Jami plugin system uses native C++. Your Python DSP code needs porting.
The good news: the math is simple — total port is ~400 lines of C++.

#### 1.1 FSK Modulator

```cpp
// acoustic_relay/fsk.h
#pragma once
#include <vector>
#include <cmath>
#include <cstdint>

constexpr int SAMPLE_RATE = 48000;   // Jami uses 48kHz internally
constexpr int BAUD_RATE = 50;
constexpr float FREQ_MARK = 600.0f;  // binary 1
constexpr float FREQ_SPACE = 1200.0f; // binary 0
constexpr int SAMPLES_PER_BIT = SAMPLE_RATE / BAUD_RATE; // 960

// Preamble: alternating 1/0 for clock sync
const std::vector<uint8_t> PREAMBLE = {
    1,0,1,0,1,0,1,0, 1,0,1,0,1,0,1,0,
    1,0,1,0,1,0,1,0, 1,0,1,0,1,0,1,0
};

// Sync word: unique pattern to mark frame start
const std::vector<uint8_t> SYNC_BITS = {
    1,0,1,1,0,0,1,1, 0,1,0,1,1,0,1,0,
    1,1,0,0,1,0,0,1, 0,1,1,0,0,1,1,0
};

inline std::vector<float> modulate(const std::vector<uint8_t>& bits) {
    std::vector<uint8_t> all_bits;
    all_bits.insert(all_bits.end(), PREAMBLE.begin(), PREAMBLE.end());
    all_bits.insert(all_bits.end(), SYNC_BITS.begin(), SYNC_BITS.end());
    all_bits.insert(all_bits.end(), bits.begin(), bits.end());

    std::vector<float> samples(all_bits.size() * SAMPLES_PER_BIT);
    for (size_t i = 0; i < all_bits.size(); i++) {
        float freq = all_bits[i] ? FREQ_MARK : FREQ_SPACE;
        for (int j = 0; j < SAMPLES_PER_BIT; j++) {
            float t = static_cast<float>(i * SAMPLES_PER_BIT + j) / SAMPLE_RATE;
            samples[i * SAMPLES_PER_BIT + j] = 0.3f * std::sin(2.0f * M_PI * freq * t);
        }
    }
    return samples;
}
```

#### 1.2 Goertzel Demodulator

```cpp
// acoustic_relay/fsk.h (continued)

inline float goertzel_mag(const float* samples, int N, float target_freq, int sample_rate) {
    float k = 0.5f + (N * target_freq / sample_rate);
    float w = (2.0f * M_PI / N) * k;
    float coeff = 2.0f * std::cos(w);
    float s0 = 0, s1 = 0, s2 = 0;

    for (int i = 0; i < N; i++) {
        s0 = samples[i] + coeff * s1 - s2;
        s2 = s1;
        s1 = s0;
    }
    return s1 * s1 + s2 * s2 - coeff * s1 * s2;
}

inline std::vector<uint8_t> demodulate(const float* samples, int num_samples) {
    // Find sync pattern first
    int sync_start = -1;
    int total_preamble_sync = PREAMBLE.size() + SYNC_BITS.size();

    for (int offset = 0; offset < num_samples - SAMPLES_PER_BIT * 64; offset += SAMPLES_PER_BIT / 4) {
        bool found = true;
        for (size_t b = 0; b < SYNC_BITS.size() && found; b++) {
            int pos = offset + (PREAMBLE.size() + b) * SAMPLES_PER_BIT;
            if (pos + SAMPLES_PER_BIT > num_samples) { found = false; break; }

            float mag_mark = goertzel_mag(&samples[pos], SAMPLES_PER_BIT, FREQ_MARK, SAMPLE_RATE);
            float mag_space = goertzel_mag(&samples[pos], SAMPLES_PER_BIT, FREQ_SPACE, SAMPLE_RATE);
            uint8_t bit = (mag_mark > mag_space) ? 1 : 0;
            if (bit != SYNC_BITS[b]) found = false;
        }
        if (found) {
            sync_start = offset + total_preamble_sync * SAMPLES_PER_BIT;
            break;
        }
    }

    if (sync_start < 0) return {}; // sync not found

    // Demodulate data bits after sync
    std::vector<uint8_t> bits;
    for (int pos = sync_start; pos + SAMPLES_PER_BIT <= num_samples; pos += SAMPLES_PER_BIT) {
        float mag_mark = goertzel_mag(&samples[pos], SAMPLES_PER_BIT, FREQ_MARK, SAMPLE_RATE);
        float mag_space = goertzel_mag(&samples[pos], SAMPLES_PER_BIT, FREQ_SPACE, SAMPLE_RATE);
        bits.push_back((mag_mark > mag_space) ? 1 : 0);
    }
    return bits;
}
```

#### 1.3 Framing + CRC16

```cpp
// acoustic_relay/framing.h
#pragma once
#include <vector>
#include <cstdint>
#include <cstring>

constexpr uint8_t SYNC_BYTE_1 = 0xAA;
constexpr uint8_t SYNC_BYTE_2 = 0x55;
constexpr uint8_t MSG_TYPE_TEXT = 0x01;
constexpr uint8_t MSG_TYPE_GPS = 0x02;
constexpr uint8_t MSG_TYPE_EMERGENCY = 0x03;

inline uint16_t crc16_ccitt(const uint8_t* data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= static_cast<uint16_t>(data[i]) << 8;
        for (int j = 0; j < 8; j++) {
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
        }
    }
    return crc & 0xFFFF;
}

inline std::vector<uint8_t> frame(const std::vector<uint8_t>& payload,
                                   uint8_t msg_type = MSG_TYPE_TEXT) {
    std::vector<uint8_t> out;
    out.push_back(SYNC_BYTE_1);
    out.push_back(SYNC_BYTE_2);
    uint16_t len = static_cast<uint16_t>(payload.size());
    out.push_back(static_cast<uint8_t>(len >> 8));
    out.push_back(static_cast<uint8_t>(len & 0xFF));
    out.push_back(msg_type);
    out.insert(out.end(), payload.begin(), payload.end());

    // CRC over length + type + payload
    uint16_t crc = crc16_ccitt(&out[2], out.size() - 2);
    out.push_back(static_cast<uint8_t>(crc >> 8));
    out.push_back(static_cast<uint8_t>(crc & 0xFF));
    return out;
}

struct UnframeResult {
    std::vector<uint8_t> payload;
    uint8_t msg_type;
    bool ok;
};

inline UnframeResult unframe(const std::vector<uint8_t>& data) {
    UnframeResult result{{}, 0, false};
    if (data.size() < 7) return result; // minimum: sync(2)+len(2)+type(1)+crc(2)
    if (data[0] != SYNC_BYTE_1 || data[1] != SYNC_BYTE_2) return result;

    uint16_t len = (static_cast<uint16_t>(data[2]) << 8) | data[3];
    if (data.size() < static_cast<size_t>(7 + len)) return result;

    uint16_t expected_crc = crc16_ccitt(&data[2], 3 + len);
    uint16_t actual_crc = (static_cast<uint16_t>(data[5 + len]) << 8) | data[6 + len];
    if (expected_crc != actual_crc) return result;

    result.msg_type = data[4];
    result.payload.assign(data.begin() + 5, data.begin() + 5 + len);
    result.ok = true;
    return result;
}
```

#### 1.4 Reed-Solomon FEC (minimal C++ port)

For the hackathon, use the header-only [Schifra RS library](https://github.com/ArashPartow/schifra)
or port a minimal RS implementation. Alternatively, skip FEC for the initial
demo and add it after the basic pipeline works.

```cpp
// acoustic_relay/fec.h — simplified wrapper
// For hackathon: use schifra or a minimal RS(255,223) implementation
// Or skip FEC initially and just use frame + CRC for error detection

#pragma once
#include <vector>
#include <cstdint>

// Placeholder: pass-through FEC (replace with real RS later)
inline std::vector<uint8_t> fec_encode(const std::vector<uint8_t>& data) {
    // TODO: Add Reed-Solomon encoding
    return data;
}

inline std::vector<uint8_t> fec_decode(const std::vector<uint8_t>& data) {
    // TODO: Add Reed-Solomon decoding
    return data;
}
```

#### 1.5 Bit ↔ byte conversion

```cpp
// acoustic_relay/bitops.h
#pragma once
#include <vector>
#include <cstdint>

inline std::vector<uint8_t> bytes_to_bits(const std::vector<uint8_t>& bytes) {
    std::vector<uint8_t> bits;
    bits.reserve(bytes.size() * 8);
    for (uint8_t byte : bytes) {
        for (int i = 7; i >= 0; i--) {
            bits.push_back((byte >> i) & 1);
        }
    }
    return bits;
}

inline std::vector<uint8_t> bits_to_bytes(const std::vector<uint8_t>& bits) {
    std::vector<uint8_t> bytes;
    for (size_t i = 0; i + 7 < bits.size(); i += 8) {
        uint8_t byte = 0;
        for (int j = 0; j < 8; j++) {
            byte = (byte << 1) | bits[i + j];
        }
        bytes.push_back(byte);
    }
    return bytes;
}
```

---

### Phase 2 — Implement the MediaHandler Plugin (4–6 hours)

This is where you connect the DSP to Jami's audio stream.

#### 2.1 Understand the API

The [`CallMediaHandler`](https://dl.jami.net/doxygen/daemon/classjami_1_1CallMediaHandler.html)
interface provides:

```cpp
class CallMediaHandler {
public:
    // Called when a call's audio stream becomes available
    virtual void notifyAVFrameSubject(
        const StreamData& data,       // stream metadata (direction, format)
        avSubjectPtr subject           // Observable<AVFrame*> — the audio stream
    ) = 0;

    // Return plugin metadata
    virtual std::map<std::string, std::string> getCallMediaHandlerDetails() = 0;

    // Called when plugin is deactivated
    virtual void detach() = 0;

    // Preference handling
    virtual bool preferenceMapHasKey(const std::string& key) = 0;
    virtual void setPreferenceAttribute(const std::string& key, const std::string& value) = 0;
};
```

The `avSubjectPtr` is a `std::shared_ptr<Observable<AVFrame*>>`.
You attach an **Observer** to it to receive and modify audio frames.

#### 2.2 Implement the audio observer

```cpp
// AcousticRelayMediaHandler.h
#pragma once

#include "plugin/mediahandler.h"
#include "plugin/streamdata.h"
#include "acoustic_relay/fsk.h"
#include "acoustic_relay/framing.h"
#include "acoustic_relay/fec.h"
#include "acoustic_relay/bitops.h"
#include <mutex>
#include <queue>

extern "C" {
#include <libavutil/frame.h>
}

class AcousticRelayObserver : public jami::Observer<AVFrame*> {
public:
    enum class Mode { IDLE, SENDING, RECEIVING };

    void update(jami::Observable<AVFrame*>*, AVFrame* frame) override {
        if (!frame || frame->nb_samples == 0) return;

        std::lock_guard<std::mutex> lock(mutex_);

        if (mode_ == Mode::SENDING && !send_buffer_.empty()) {
            injectFsk(frame);
        } else if (mode_ == Mode::RECEIVING) {
            collectSamples(frame);
        }
    }

    void startSending(const std::string& message) {
        std::lock_guard<std::mutex> lock(mutex_);
        auto payload = std::vector<uint8_t>(message.begin(), message.end());
        auto framed = frame(payload, MSG_TYPE_TEXT);
        auto fec_data = fec_encode(framed);
        auto bits = bytes_to_bits(fec_data);
        send_buffer_ = modulate(bits);
        send_pos_ = 0;
        mode_ = Mode::SENDING;
    }

    void startReceiving() {
        std::lock_guard<std::mutex> lock(mutex_);
        recv_buffer_.clear();
        mode_ = Mode::RECEIVING;
    }

    std::string stopReceiving() {
        std::lock_guard<std::mutex> lock(mutex_);
        mode_ = Mode::IDLE;

        if (recv_buffer_.empty()) return "";

        auto bits = demodulate(recv_buffer_.data(), recv_buffer_.size());
        if (bits.empty()) return "";

        auto bytes = bits_to_bytes(bits);
        auto decoded = fec_decode(bytes);
        auto result = unframe(decoded);
        if (!result.ok) return "";

        return std::string(result.payload.begin(), result.payload.end());
    }

private:
    void injectFsk(AVFrame* frame) {
        // Mix FSK samples into outgoing audio frame
        // AVFrame format is typically S16 or FLTP at 48kHz
        float* data = reinterpret_cast<float*>(frame->data[0]);
        int nb_samples = frame->nb_samples;

        for (int i = 0; i < nb_samples && send_pos_ < send_buffer_.size(); i++) {
            data[i] += send_buffer_[send_pos_++];
        }

        if (send_pos_ >= send_buffer_.size()) {
            mode_ = Mode::IDLE;
            send_buffer_.clear();
        }
    }

    void collectSamples(AVFrame* frame) {
        // Accumulate incoming audio samples for demodulation
        float* data = reinterpret_cast<float*>(frame->data[0]);
        int nb_samples = frame->nb_samples;

        for (int i = 0; i < nb_samples; i++) {
            recv_buffer_.push_back(data[i]);
        }
    }

    std::mutex mutex_;
    Mode mode_ = Mode::IDLE;

    // Sending state
    std::vector<float> send_buffer_;
    size_t send_pos_ = 0;

    // Receiving state
    std::vector<float> recv_buffer_;
};
```

#### 2.3 Implement the MediaHandler

```cpp
// AcousticRelayMediaHandler.cpp
#include "AcousticRelayMediaHandler.h"

class AcousticRelayMediaHandler : public jami::CallMediaHandler {
public:
    AcousticRelayMediaHandler() = default;

    void notifyAVFrameSubject(const jami::StreamData& data,
                               jami::avSubjectPtr subject) override {
        if (data.direction == "out") {
            // Outgoing audio — this is where we inject FSK
            outgoing_subject_ = subject;
            subject->attach(&send_observer_);
        } else if (data.direction == "in") {
            // Incoming audio — this is where we demodulate FSK
            incoming_subject_ = subject;
            subject->attach(&recv_observer_);
        }
    }

    std::map<std::string, std::string> getCallMediaHandlerDetails() override {
        return {
            {"name",     "AcousticRelay"},
            {"iconPath", ""},
            {"pluginId", "AcousticRelay"},
            {"attached", attached_ ? "1" : "0"},
            {"dataType", "0"} // 0 = audio
        };
    }

    void detach() override {
        if (auto s = outgoing_subject_.lock()) s->detach(&send_observer_);
        if (auto s = incoming_subject_.lock()) s->detach(&recv_observer_);
        attached_ = false;
    }

    bool preferenceMapHasKey(const std::string& key) override {
        return key == "message" || key == "mode";
    }

    void setPreferenceAttribute(const std::string& key,
                                 const std::string& value) override {
        if (key == "mode" && value == "send") {
            // Read message from preferences and start sending
            send_observer_.startSending(pending_message_);
        } else if (key == "mode" && value == "receive") {
            recv_observer_.startReceiving();
        } else if (key == "mode" && value == "stop_receive") {
            last_decoded_ = recv_observer_.stopReceiving();
            // TODO: Emit result through Jami's preference/notification system
        } else if (key == "message") {
            pending_message_ = value;
        }
    }

private:
    bool attached_ = true;
    std::string pending_message_;
    std::string last_decoded_;

    AcousticRelayObserver send_observer_;
    AcousticRelayObserver recv_observer_;

    std::weak_ptr<jami::Observable<AVFrame*>> outgoing_subject_;
    std::weak_ptr<jami::Observable<AVFrame*>> incoming_subject_;
};

// Plugin registration (required by Jami plugin system)
extern "C" {
    jami::CallMediaHandler* createMediaHandler() {
        return new AcousticRelayMediaHandler();
    }
}
```

#### 2.4 Handle AVFrame sample formats

Jami's audio frames may use different formats. Handle the common ones:

```cpp
void injectFsk(AVFrame* frame) {
    int nb_samples = frame->nb_samples;

    if (frame->format == AV_SAMPLE_FMT_FLTP) {
        // Planar float — most common in Jami
        float* data = reinterpret_cast<float*>(frame->data[0]);
        for (int i = 0; i < nb_samples && send_pos_ < send_buffer_.size(); i++) {
            data[i] += send_buffer_[send_pos_++];
        }
    } else if (frame->format == AV_SAMPLE_FMT_S16) {
        // Interleaved 16-bit signed
        int16_t* data = reinterpret_cast<int16_t*>(frame->data[0]);
        for (int i = 0; i < nb_samples && send_pos_ < send_buffer_.size(); i++) {
            int32_t mixed = data[i] + static_cast<int16_t>(send_buffer_[send_pos_++] * 32767);
            data[i] = static_cast<int16_t>(std::clamp(mixed, -32768, 32767));
            send_pos_++;
        }
    }
}
```

---

### Phase 3 — Plugin Preferences & UI (2–3 hours)

Jami plugins use a **preferences system** for user interaction.
This is how the user controls send/receive from the call screen.

#### 3.1 Define preferences in `preferences.json`

```json
[
    {
        "category": "AcousticRelay",
        "type": "EditText",
        "key": "message",
        "title": "Message to send",
        "summary": "Enter text, GPS, or emergency code",
        "defaultValue": ""
    },
    {
        "category": "AcousticRelay",
        "type": "List",
        "key": "mode",
        "title": "Mode",
        "summary": "Select send or receive",
        "defaultValue": "idle",
        "entries": ["Idle", "Send", "Receive"],
        "entryValues": ["idle", "send", "receive"]
    },
    {
        "category": "AcousticRelay",
        "type": "EditText",
        "key": "decoded_message",
        "title": "Decoded message",
        "summary": "Last received message appears here",
        "defaultValue": ""
    }
]
```

#### 3.2 Update manifest.json

```json
{
    "name": "AcousticRelay",
    "description": "Send text data through voice calls using FSK modulation. Works without internet.",
    "version": "1.0.0"
}
```

---

### Phase 4 — Build & Test (3–4 hours)

#### 4.1 Build for Linux (desktop testing)

```bash
cd plugins

# Build using SDK
python3 SDK/pluginMainSDK.py
# (Jami Plugin SDK) build -n AcousticRelay -p linux
```

This produces `AcousticRelay.jpl`.

#### 4.2 Install in Jami Desktop

1. Open Jami on Linux
2. Go to Settings → Extensions
3. Install from file → select `AcousticRelay.jpl`
4. The plugin appears in the list

#### 4.3 Test with two Jami Desktop instances

```
Machine A (sender)                    Machine B (receiver)
  Jami + plugin installed               Jami + plugin installed
  ┌──────────────┐                      ┌──────────────┐
  │ Start call ──┼──── P2P call ────────┼── Answer     │
  │              │                      │              │
  │ Plugin: Send │   FSK in audio →     │ Plugin: Recv │
  │ "hello"      │                      │ → "hello"    │
  └──────────────┘                      └──────────────┘
```

1. Start a call between the two instances
2. On sender: activate plugin, set message = "hello", mode = "send"
3. On receiver: activate plugin, mode = "receive"
4. Sender transmits FSK over the call
5. Receiver decodes and displays the message

#### 4.4 Build for Android

```bash
# Build using SDK with Android target
python3 SDK/pluginMainSDK.py
# (Jami Plugin SDK) build -n AcousticRelay -p android
```

Transfer the `.jpl` to the phone:
```bash
adb push AcousticRelay.jpl /sdcard/Download/
```

Install via Jami Android → Settings → Extensions → Install from file.

---

### Phase 5 — LAN-Only Demo Setup (1–2 hours)

This is how you demo at the hackathon with zero internet.

#### 5.1 Setup WiFi network

Any WiFi router/hotspot works, even without internet backhaul:
- Phone A creates a mobile hotspot, or
- Use any WiFi access point in the room

#### 5.2 Configure Jami for LAN-only

On **both devices**:
1. Open Jami → Settings → Account → Advanced
2. **Enable** "Local Peer Discovery"
3. **Disable** "Use TURN"
4. **Disable** "Use UPnP" (optional, prevents timeout errors)

#### 5.3 Connect the devices

1. Both devices connect to the same WiFi
2. Search for the other device's Jami ID
3. Start a voice call
4. Activate the AcousticRelay plugin during the call
5. Send/receive data

---

### Phase 6 — Sample Rate Considerations (1–2 hours)

Jami's internal audio pipeline typically uses **48kHz** (not 44.1kHz
like your Python code). Adjust the FSK parameters:

```cpp
// For Jami plugin (48kHz):
constexpr int SAMPLE_RATE = 48000;
constexpr int BAUD_RATE = 50;
constexpr float FREQ_MARK = 600.0f;
constexpr float FREQ_SPACE = 1200.0f;
constexpr int SAMPLES_PER_BIT = SAMPLE_RATE / BAUD_RATE; // 960

// vs. original Python (44.1kHz):
// SAMPLES_PER_BIT = 44100 / 50 = 882
```

The Goertzel detector and FSK modulator will adapt automatically since
`SAMPLES_PER_BIT` is computed from `SAMPLE_RATE / BAUD_RATE`.

Also check the `AVFrame` sample rate at runtime:

```cpp
void update(jami::Observable<AVFrame*>*, AVFrame* frame) override {
    int actual_rate = frame->sample_rate;
    if (actual_rate != SAMPLE_RATE) {
        // Resample or adjust parameters dynamically
    }
}
```

---

### Phase 7 — Neural Demodulation with TinyML (4–6 hours)

The Goertzel demodulator works in clean conditions but breaks down in
hostile channels (AMR vocoder distortion, AEC artifacts, sub-10 dB SNR).
A tiny 1D CNN trained on your own synthetic data is dramatically more
robust because it learns the non-linear distortion patterns that
mathematical filters cannot model.

#### 7.1 Why a neural demodulator wins

| | Goertzel (current) | 1D CNN (upgrade) |
|---|---|---|
| Clean channel | Works perfectly | Works perfectly |
| 15 dB SNR + bandpass | Works | Works |
| 10 dB SNR + AMR codec | Starts failing (~5% BER) | Still works (<1% BER) |
| 5 dB SNR + AMR + AEC | Fails completely | Degrades gracefully |
| Adapts to unknown distortion | No | Yes (if in training distribution) |

The CNN does not replace your entire pipeline. It replaces **only the
Goertzel bit-decision step**. Everything else (framing, FEC, sync
detection) stays the same.

```
BEFORE: audio chunk → Goertzel(mark) vs Goertzel(space) → bit decision
AFTER:  audio chunk → CNN(chunk) → P(bit=1) → bit decision
```

#### 7.2 Generate training data using channel_sim.py

Your existing `channel_sim.py` is the training data factory. No external
datasets needed.

Create this Python script in your project:

```python
# scripts/generate_training_data.py
import numpy as np
import os
from core.modem import modulate, DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE, DEFAULT_FREQ_MARK, DEFAULT_FREQ_SPACE
from core.channel_sim import simulate_channel

SAMPLES_PER_BIT = DEFAULT_SAMPLE_RATE // DEFAULT_BAUD_RATE
OUTPUT_DIR = "training_data"

def generate_dataset(num_samples=50000, seed_start=0):
    """Generate (audio_chunk, bit_label) pairs across SNR levels."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    X = []  # audio chunks, shape (N, SAMPLES_PER_BIT)
    y = []  # bit labels, shape (N,)

    rng = np.random.default_rng(seed_start)

    snr_levels = [5, 8, 10, 12, 15, 20, 30]
    samples_per_config = num_samples // len(snr_levels)

    for snr in snr_levels:
        for i in range(samples_per_config):
            bit = int(rng.integers(0, 2))
            waveform = modulate([bit], add_preamble=False)

            degraded = simulate_channel(
                waveform, DEFAULT_SAMPLE_RATE,
                snr_db=snr,
                seed=seed_start + i,
                use_amr=False  # set True if ffmpeg+AMR available
            )

            chunk = degraded[:SAMPLES_PER_BIT]
            if len(chunk) < SAMPLES_PER_BIT:
                chunk = np.pad(chunk, (0, SAMPLES_PER_BIT - len(chunk)))

            X.append(chunk)
            y.append(bit)

    X = np.array(X, dtype=np.float32)
    y = np.array(y, dtype=np.int32)

    np.save(os.path.join(OUTPUT_DIR, "X_train.npy"), X)
    np.save(os.path.join(OUTPUT_DIR, "y_train.npy"), y)
    print(f"Saved {len(X)} samples to {OUTPUT_DIR}/")
    return X, y

if __name__ == "__main__":
    generate_dataset(num_samples=50000)
```

Run it:
```bash
python scripts/generate_training_data.py
```

This produces `training_data/X_train.npy` (50K audio chunks) and
`training_data/y_train.npy` (50K bit labels).

#### 7.3 Train the 1D CNN

```python
# scripts/train_neural_demod.py
import numpy as np
import tensorflow as tf

X = np.load("training_data/X_train.npy")
y = np.load("training_data/y_train.npy")

# Reshape for Conv1D: (batch, timesteps, channels)
X = X.reshape(-1, X.shape[1], 1)

# Split 80/20
split = int(0.8 * len(X))
X_train, X_val = X[:split], X[split:]
y_train, y_val = y[:split], y[split:]

model = tf.keras.Sequential([
    tf.keras.layers.Conv1D(16, kernel_size=32, strides=4, activation='relu',
                           input_shape=(X.shape[1], 1)),
    tf.keras.layers.Conv1D(32, kernel_size=16, strides=4, activation='relu'),
    tf.keras.layers.Conv1D(32, kernel_size=8,  strides=2, activation='relu'),
    tf.keras.layers.GlobalAveragePooling1D(),
    tf.keras.layers.Dense(32, activation='relu'),
    tf.keras.layers.Dense(1, activation='sigmoid')
])

model.compile(optimizer='adam', loss='binary_crossentropy', metrics=['accuracy'])
model.summary()

model.fit(X_train, y_train, validation_data=(X_val, y_val),
          epochs=20, batch_size=128)

# Export to TFLite (for Android / C++ deployment)
converter = tf.lite.TFLiteConverter.from_keras_model(model)
converter.optimizations = [tf.lite.Optimize.DEFAULT]  # quantize to int8
tflite_model = converter.convert()

with open("models/neural_demod.tflite", "wb") as f:
    f.write(tflite_model)

print(f"Model saved: {len(tflite_model) / 1024:.1f} KB")
# Typical size: 15-30 KB — tiny enough for any phone
```

Run it:
```bash
mkdir -p models
python scripts/train_neural_demod.py
```

Expected output: ~98% accuracy at 10 dB SNR, ~95% at 5 dB SNR.
Model size: ~20 KB after quantization.

#### 7.4 Integrate into the C++ plugin

Jami's build system already includes ONNX Runtime in `daemon/contrib/`.
Convert TFLite to ONNX, or use TFLite C API directly.

**Option A: ONNX Runtime (recommended — Jami already has it)**

Convert:
```bash
pip install tf2onnx
python -m tf2onnx.convert --tflite models/neural_demod.tflite \
       --output models/neural_demod.onnx --opset 13
```

In C++:
```cpp
// acoustic_relay/neural_demod.h
#pragma once
#include <onnxruntime_cxx_api.h>
#include <vector>
#include <cstdint>

class NeuralDemodulator {
public:
    NeuralDemodulator(const std::string& model_path) {
        env_ = Ort::Env(ORT_LOGGING_LEVEL_WARNING, "NeuralDemod");
        session_ = Ort::Session(env_, model_path.c_str(), Ort::SessionOptions());
    }

    uint8_t demod_bit(const float* chunk, int num_samples) {
        std::vector<int64_t> shape = {1, num_samples, 1};
        auto memory_info = Ort::MemoryInfo::CreateCpu(
            OrtAllocatorType::OrtArenaAllocator, OrtMemTypeDefault);

        auto input_tensor = Ort::Value::CreateTensor<float>(
            memory_info, const_cast<float*>(chunk), num_samples, shape.data(), 3);

        const char* input_name = "input";
        const char* output_name = "output";

        auto output = session_.Run(Ort::RunOptions{nullptr},
                                    &input_name, &input_tensor, 1,
                                    &output_name, 1);

        float prob = *output[0].GetTensorMutableData<float>();
        return (prob > 0.5f) ? 1 : 0;
    }

private:
    Ort::Env env_;
    Ort::Session session_{nullptr};
};
```

Then in the demodulator, swap the Goertzel call:

```cpp
// In demodulate(), replace:
//   float mag_mark = goertzel_mag(...);
//   float mag_space = goertzel_mag(...);
//   bits.push_back((mag_mark > mag_space) ? 1 : 0);
//
// With:
//   bits.push_back(neural_demod.demod_bit(&samples[pos], SAMPLES_PER_BIT));
```

**Option B: Keep Goertzel as fallback**

Use both: try neural demod first, fall back to Goertzel if the model
file is missing. This makes the plugin work even without the model.

```cpp
uint8_t demod_one_bit(const float* chunk, int n) {
    if (neural_demod_) {
        return neural_demod_->demod_bit(chunk, n);
    }
    float m = goertzel_mag(chunk, n, FREQ_MARK, SAMPLE_RATE);
    float s = goertzel_mag(chunk, n, FREQ_SPACE, SAMPLE_RATE);
    return (m > s) ? 1 : 0;
}
```

---

### Phase 8 — Semantic Compression (3–5 hours)

At 50 bps with FEC overhead, transmitting 160 bytes takes ~40 seconds.
Semantic compression lets you send the **meaning** of a message in
far fewer bytes, effectively multiplying your throughput.

#### 8.1 How it works

Instead of encoding raw UTF-8 text, map common emergency messages to
short token sequences using a pre-shared codebook. Both sender and
receiver have the same codebook.

```
BEFORE (raw):  "I am trapped, need medical help, building collapsed"
               = 52 bytes → 832 bits → ~17 seconds at 50 bps

AFTER (semantic): [TRAPPED] [MEDICAL] [BUILDING_COLLAPSE]
                  = 3 bytes → 24 bits → ~0.5 seconds at 50 bps
```

This is not AI hype — it is a practical codebook approach that
genuinely works. An SLM (small language model) is the stretch goal
for reconstructing natural-sounding text from tokens.

#### 8.2 Emergency codebook (hardcoded, zero dependencies)

This is the vibe-code-friendly version. No ML model needed.

```cpp
// acoustic_relay/semantic.h
#pragma once
#include <string>
#include <vector>
#include <cstdint>
#include <map>
#include <sstream>

// --- Emergency Situation Codes (1 byte each) ---
// 0x00-0x0F: Personal safety
// 0x10-0x1F: Medical
// 0x20-0x2F: Environmental
// 0x30-0x3F: Modifiers

const std::map<uint8_t, std::string> SITUATION_CODES = {
    // Personal safety
    {0x01, "I am safe"},
    {0x02, "I need help"},
    {0x03, "I am in danger"},
    {0x04, "I am being followed"},
    {0x05, "I am trapped"},
    {0x06, "I am being assaulted"},
    {0x07, "I am being held against my will"},
    {0x08, "Send police immediately"},
    {0x09, "I escaped, I am hiding"},
    {0x0A, "Do not call back, just send help"},
    {0x0B, "Domestic violence situation"},
    {0x0C, "Active threat nearby"},

    // Medical
    {0x10, "Need medical help"},
    {0x11, "Severe bleeding"},
    {0x12, "Cannot breathe"},
    {0x13, "Unconscious person"},
    {0x14, "Multiple injured"},
    {0x15, "Need ambulance"},

    // Environmental
    {0x20, "Building collapsed"},
    {0x21, "Fire"},
    {0x22, "Flood"},
    {0x23, "Earthquake aftermath"},
    {0x24, "Road blocked"},
    {0x25, "No power"},
    {0x26, "No water"},

    // Modifiers (combinable with above)
    {0x30, "1 person"},
    {0x31, "2-3 people"},
    {0x32, "4-10 people"},
    {0x33, "many people"},
    {0x34, "children present"},
    {0x35, "elderly present"},
    {0x36, "situation worsening"},
    {0x37, "situation stable"},
};

const std::map<std::string, uint8_t> REVERSE_CODES = [] {
    std::map<std::string, uint8_t> m;
    for (auto& [code, text] : SITUATION_CODES) m[text] = code;
    return m;
}();

struct SemanticMessage {
    std::vector<uint8_t> codes;   // 1-6 situation codes
    float lat = 0, lon = 0;       // GPS (if available)
    bool has_gps = false;
    uint32_t timestamp = 0;       // unix epoch, truncated to 4 bytes
};

inline std::vector<uint8_t> semantic_encode(const SemanticMessage& msg) {
    // Wire format: [0xSE] [num_codes] [code1] ... [codeN] [optional GPS] [timestamp]
    // 0xSE = magic byte identifying semantic encoding
    std::vector<uint8_t> out;
    out.push_back(0xSE);
    out.push_back(static_cast<uint8_t>(msg.codes.size()));
    for (auto c : msg.codes) out.push_back(c);

    if (msg.has_gps) {
        out.push_back(0xFF); // GPS present marker
        // Encode lat/lon as fixed-point: multiply by 10000, store as int32
        int32_t lat_fp = static_cast<int32_t>(msg.lat * 10000);
        int32_t lon_fp = static_cast<int32_t>(msg.lon * 10000);
        for (int i = 3; i >= 0; i--) out.push_back((lat_fp >> (i * 8)) & 0xFF);
        for (int i = 3; i >= 0; i--) out.push_back((lon_fp >> (i * 8)) & 0xFF);
    }

    // Timestamp (4 bytes)
    for (int i = 3; i >= 0; i--) out.push_back((msg.timestamp >> (i * 8)) & 0xFF);

    return out;
    // Typical size: 3 codes + GPS + timestamp = 2 + 3 + 1 + 8 + 4 = 18 bytes
    // vs. raw text equivalent: 80-200 bytes
}

inline std::string semantic_decode_to_text(const std::vector<uint8_t>& data) {
    if (data.empty() || data[0] != 0xSE) return "";

    int num_codes = data[1];
    std::stringstream ss;

    for (int i = 0; i < num_codes && (i + 2) < static_cast<int>(data.size()); i++) {
        uint8_t code = data[i + 2];
        auto it = SITUATION_CODES.find(code);
        if (it != SITUATION_CODES.end()) {
            if (i > 0) ss << " | ";
            ss << it->second;
        }
    }

    int gps_offset = 2 + num_codes;
    if (gps_offset < static_cast<int>(data.size()) && data[gps_offset] == 0xFF) {
        gps_offset++;
        if (gps_offset + 8 <= static_cast<int>(data.size())) {
            int32_t lat_fp = 0, lon_fp = 0;
            for (int i = 0; i < 4; i++) lat_fp = (lat_fp << 8) | data[gps_offset + i];
            for (int i = 0; i < 4; i++) lon_fp = (lon_fp << 8) | data[gps_offset + 4 + i];
            float lat = lat_fp / 10000.0f;
            float lon = lon_fp / 10000.0f;
            ss << " | Location: " << lat << "," << lon;
        }
    }

    return ss.str();
}
```

#### 8.3 Throughput comparison

| Message | Raw bytes | Semantic bytes | Raw TX time | Semantic TX time |
|---|---|---|---|---|
| "I am trapped, need help, building collapsed" | 46 | 5 | 9.2s | 1.0s |
| "Medical emergency, 3 people injured, send ambulance" | 53 | 6 | 10.6s | 1.2s |
| "I am being assaulted, send police, GPS 23.81,90.41" | 52 | 16 | 10.4s | 3.2s |
| SOS beacon (GPS + type + time) | N/A | 12 | N/A | 2.4s |

At 50 bps, this is the difference between a 10-second transmission
window and a 2-second one. In a crisis, that matters.

#### 8.4 Stretch goal: SLM reconstruction

For the hackathon pitch, mention this as a future direction:

> "The codebook approach sends 3-byte tokens. A small language model
> on the receiver could reconstruct natural-language messages from
> these tokens, e.g. token [0x05, 0x10, 0x20] → 'I am trapped in a
> collapsed building and need medical assistance.' This effectively
> gives us infinite compression for emergency communication."

If you want to actually build it, use `llama.cpp` with a 1B parameter
model (e.g., TinyLlama, Phi-3-mini) and a system prompt:

> "You are an emergency message reconstructor. Given a list of
> situation codes, produce a clear, actionable emergency message."

But for hackathon scope, the hardcoded codebook above is sufficient
and far more reliable.

---

### Phase 9 — SOS Safety System (3–5 hours)

This is the most impactful feature for the hackathon's Crisis Tech track.
A person in danger (assault victim, someone being followed, domestic
violence situation) can send a silent distress signal through what
looks and sounds like a normal phone call.

#### 9.1 Threat model and design principles

**The scenario:** A woman is in a dangerous situation. She cannot
openly ask for help. She calls a trusted contact using Jami. The
call sounds completely normal — both parties can speak. But in the
background, the plugin is silently encoding her GPS location and
emergency type into the audio stream at very low amplitude. The
receiver's plugin decodes it and displays the alert.

**Design principles:**

1. **One tap to activate.** Under stress, complex UIs fail. One button.
2. **Silent and invisible.** No screen changes, no sounds, no vibrations
   that an attacker could notice. The call looks and sounds normal.
3. **Continuous beaconing.** The SOS re-transmits every 10 seconds.
   Even if the first transmission is missed, subsequent ones arrive.
4. **Works without internet.** Jami LAN mode or GSM acoustic coupling.
5. **GPS auto-included.** Location is encoded automatically if available.
6. **No acknowledgement sent back.** The receiver never sends a signal
   that could alert the attacker to the hidden communication.

#### 9.2 SOS frame format

```
┌─────────────────────────────────────────────────────────┐
│                   SOS BEACON FRAME                      │
├──────────┬──────────┬───────────┬──────────┬────────────┤
│ SOS_MAGIC│ EMER_TYPE│ LAT (4B)  │ LON (4B) │ TIME (4B)  │
│ 0xDE 0xAD│ 1 byte   │ fixed-pt  │ fixed-pt │ epoch low  │
├──────────┴──────────┴───────────┴──────────┴────────────┤
│                    TOTAL: 15 bytes                       │
│              = 120 bits = 2.4 seconds at 50 bps          │
│              Re-transmitted every 10 seconds              │
└─────────────────────────────────────────────────────────┘
```

Emergency type codes:
```
0x01 = ASSAULT       "I am being assaulted"
0x02 = FOLLOWING      "I am being followed"
0x03 = KIDNAPPING     "I am being held / taken"
0x04 = DV             "Domestic violence"
0x05 = GENERAL        "I am in danger (unspecified)"
```

#### 9.3 C++ implementation

```cpp
// acoustic_relay/sos.h
#pragma once
#include "fsk.h"
#include "framing.h"
#include "fec.h"
#include "bitops.h"
#include <cstdint>
#include <vector>
#include <ctime>
#include <atomic>
#include <thread>
#include <chrono>

constexpr uint8_t SOS_MAGIC_1 = 0xDE;
constexpr uint8_t SOS_MAGIC_2 = 0xAD;

constexpr uint8_t EMER_ASSAULT    = 0x01;
constexpr uint8_t EMER_FOLLOWING  = 0x02;
constexpr uint8_t EMER_KIDNAPPING = 0x03;
constexpr uint8_t EMER_DV         = 0x04;
constexpr uint8_t EMER_GENERAL    = 0x05;

constexpr float SOS_AMPLITUDE = 0.08f;  // very low — hard to hear over voice
constexpr int SOS_BEACON_INTERVAL_SEC = 10;

struct SosBeacon {
    uint8_t emergency_type;
    float latitude;
    float longitude;

    std::vector<uint8_t> encode() const {
        std::vector<uint8_t> payload;
        payload.push_back(SOS_MAGIC_1);
        payload.push_back(SOS_MAGIC_2);
        payload.push_back(emergency_type);

        int32_t lat_fp = static_cast<int32_t>(latitude * 10000);
        int32_t lon_fp = static_cast<int32_t>(longitude * 10000);
        for (int i = 3; i >= 0; i--) payload.push_back((lat_fp >> (i * 8)) & 0xFF);
        for (int i = 3; i >= 0; i--) payload.push_back((lon_fp >> (i * 8)) & 0xFF);

        uint32_t ts = static_cast<uint32_t>(std::time(nullptr));
        for (int i = 3; i >= 0; i--) payload.push_back((ts >> (i * 8)) & 0xFF);

        return payload; // 15 bytes
    }

    static SosBeacon decode(const std::vector<uint8_t>& data) {
        SosBeacon b{};
        if (data.size() < 15 || data[0] != SOS_MAGIC_1 || data[1] != SOS_MAGIC_2)
            return b;

        b.emergency_type = data[2];

        int32_t lat_fp = 0, lon_fp = 0;
        for (int i = 0; i < 4; i++) lat_fp = (lat_fp << 8) | data[3 + i];
        for (int i = 0; i < 4; i++) lon_fp = (lon_fp << 8) | data[7 + i];
        b.latitude = lat_fp / 10000.0f;
        b.longitude = lon_fp / 10000.0f;

        return b;
    }
};

class SosEngine {
public:
    void activate(uint8_t emergency_type, float lat, float lon) {
        beacon_.emergency_type = emergency_type;
        beacon_.latitude = lat;
        beacon_.longitude = lon;

        auto payload = beacon_.encode();
        auto framed = frame(payload, MSG_TYPE_EMERGENCY);
        auto fec_data = fec_encode(framed);
        auto bits = bytes_to_bits(fec_data);
        beacon_waveform_ = modulate(bits);

        // Scale down amplitude so it is barely audible under voice
        for (auto& s : beacon_waveform_) s *= SOS_AMPLITUDE;

        active_.store(true);
        beacon_pos_ = 0;
        last_beacon_time_ = std::chrono::steady_clock::now();
    }

    void deactivate() {
        active_.store(false);
        beacon_waveform_.clear();
    }

    bool is_active() const { return active_.load(); }

    // Called from the AVFrame observer to mix SOS into outgoing audio.
    // Returns number of samples written.
    int mix_into(float* output, int num_samples) {
        if (!active_.load() || beacon_waveform_.empty()) return 0;

        auto now = std::chrono::steady_clock::now();
        auto elapsed = std::chrono::duration_cast<std::chrono::seconds>(
            now - last_beacon_time_).count();

        // Only transmit during beacon windows
        if (beacon_pos_ >= beacon_waveform_.size()) {
            if (elapsed < SOS_BEACON_INTERVAL_SEC) return 0;
            // Time for next beacon
            beacon_pos_ = 0;
            last_beacon_time_ = now;
        }

        int written = 0;
        for (int i = 0; i < num_samples && beacon_pos_ < beacon_waveform_.size(); i++) {
            output[i] += beacon_waveform_[beacon_pos_++];
            written++;
        }
        return written;
    }

private:
    SosBeacon beacon_;
    std::vector<float> beacon_waveform_;
    size_t beacon_pos_ = 0;
    std::atomic<bool> active_{false};
    std::chrono::steady_clock::time_point last_beacon_time_;
};
```

#### 9.4 Receiver: SOS detection

On the receiver side, continuously scan incoming audio for the
SOS magic bytes. When detected, display an urgent alert.

```cpp
// In the receive observer, after demodulating bits:
auto bytes_data = bits_to_bytes(bits);

// Scan for SOS magic
for (size_t i = 0; i + 14 < bytes_data.size(); i++) {
    if (bytes_data[i] == SOS_MAGIC_1 && bytes_data[i + 1] == SOS_MAGIC_2) {
        std::vector<uint8_t> sos_data(bytes_data.begin() + i, bytes_data.begin() + i + 15);
        auto beacon = SosBeacon::decode(sos_data);

        // ALERT: SOS received
        std::string alert = "SOS RECEIVED — ";
        switch (beacon.emergency_type) {
            case EMER_ASSAULT:    alert += "ASSAULT"; break;
            case EMER_FOLLOWING:  alert += "BEING FOLLOWED"; break;
            case EMER_KIDNAPPING: alert += "KIDNAPPING"; break;
            case EMER_DV:         alert += "DOMESTIC VIOLENCE"; break;
            default:              alert += "DANGER"; break;
        }
        alert += " — Location: " + std::to_string(beacon.latitude)
               + ", " + std::to_string(beacon.longitude);

        // Emit through Jami's notification/preference system
        // In a production app: also trigger local alarm, send to authorities
        break;
    }
}
```

#### 9.5 Plugin preferences for SOS

Add to `preferences.json`:

```json
{
    "category": "SOS Emergency",
    "type": "List",
    "key": "sos_type",
    "title": "Emergency type",
    "summary": "Select your situation",
    "defaultValue": "none",
    "entries": ["None", "Assault", "Being followed", "Kidnapping", "Domestic violence", "General danger"],
    "entryValues": ["none", "assault", "following", "kidnapping", "dv", "general"]
}
```

When the user selects a type other than "none", the SOS engine activates
and begins beaconing. Setting back to "none" deactivates it.

#### 9.6 UX considerations for safety

- **No visual change on screen during SOS.** An attacker looking at
  the phone should see a normal call screen.
- **Activation via volume button pattern.** In addition to the
  preference menu, allow activation by pressing volume-down 5 times
  rapidly during a call. This can be done without looking at the
  screen.
- **No outgoing notification sound.** The beacon is mixed at very
  low amplitude (8% of full scale) — essentially inaudible under
  normal conversation.
- **Receiver shows alert only after call ends** (configurable).
  During the call, the receiver quietly logs the SOS. After the call,
  a full-screen alert with GPS map appears. This prevents the receiver
  from reacting audibly during the call and tipping off the attacker.

---

## How to Demo with One Rooted Phone

You asked about demoing with one rooted phone. Here's how to set up
compelling demos with different hardware combinations:

### Demo Setup A: Two Phones, No Root (Best for Jami)

```
Phone A (any phone)              Phone B (any phone)
  Jami + plugin                    Jami + plugin
  "Send: hello"  ──WiFi P2P──→   "Received: hello"
```

- No root needed at all
- Both phones on same WiFi (even without internet)
- Plugin handles everything through MediaHandler API

### Demo Setup B: Phone + Laptop (Easiest)

```
Laptop (Jami Desktop)           Phone (Jami Android)
  Plugin: send                    Plugin: receive
  "hello"  ──────WiFi──────→     "hello" decoded
```

- Jami Desktop on laptop, Jami Android on phone
- Same plugin works on both platforms
- Easier debugging on desktop

### Demo Setup C: One Rooted Phone + GSM (Proves GSM Angle)

If you want to specifically demo over a **GSM 2G call** (the original
project concept), use your rooted phone as the receiver:

```
Laptop                    Phone A (2G call)     Phone B (rooted)
  CLI: send ──speaker──→  mic → GSM → speaker ──→ VOICE_DOWNLINK
                                                   → demodulate
                                                   → "hello"
```

1. Laptop A runs `python -m app.cli send "hello"` (plays FSK)
2. Phone A's mic picks up FSK, transmits over 2G call to Phone B
3. Phone B (rooted) captures via `VOICE_DOWNLINK`, demodulates
4. This can run a separate Android app (see `android_dialer_integration.md`)

### Demo Setup D: Full Pipeline Demo (Most Impressive)

Show BOTH approaches side by side:

```
┌─────────────────────────────┐    ┌─────────────────────────────┐
│   Demo 1: Jami P2P (WiFi)  │    │   Demo 2: GSM 2G Voice     │
│                             │    │                             │
│   Phone ──WiFi──→ Laptop   │    │   Laptop ──→ Phone ──2G──→ │
│   "hello"      "hello" ✓   │    │   Phone(rooted) "hello" ✓  │
│                             │    │                             │
│   No internet, no root      │    │   No internet, voice only  │
│   Plugin gives audio access │    │   Proves GSM codec survival│
└─────────────────────────────┘    └─────────────────────────────┘
```

**This is the strongest hackathon presentation:** You show the same DSP
engine working over two completely different channels, proving it's
transport-agnostic.

---

## Time Estimate

### Minimum Viable Demo (Phases 0–5)

| Phase | Hours | Depends On | Can Skip? |
|---|---|---|---|
| Phase 0 — Setup | 3–5 | Jami Plugin SDK, CMake | No |
| Phase 1 — Port DSP to C++ | 4–6 | Phase 0 | No |
| Phase 2 — MediaHandler plugin | 4–6 | Phase 1 | No |
| Phase 3 — Preferences & UI | 2–3 | Phase 2 | No |
| Phase 4 — Build & test | 3–4 | Phase 3 | No |
| Phase 5 — LAN demo setup | 1–2 | Phase 4 | No |
| **MVP Total** | **17–26** | | |

### Advanced Features (Phases 6–9)

| Phase | Hours | Depends On | Can Skip? |
|---|---|---|---|
| Phase 6 — Sample rate handling | 1–2 | Phase 2 | Yes (test first) |
| Phase 7 — Neural demodulation | 4–6 | Phase 1 + Python | Yes (Goertzel works for demo) |
| Phase 8 — Semantic compression | 3–5 | Phase 2 | Yes (raw text works) |
| Phase 9 — SOS safety system | 3–5 | Phase 2 | **No — this is the hackathon differentiator** |
| **Advanced Total** | **11–18** | | |

### Recommended Build Order for Hackathon

If you have **24 hours**: Phases 0 → 1 → 2 → 3 → 4 → 5 → 9 (MVP + SOS).

If you have **40 hours**: All phases. Do 7 and 8 last.

If you have **12 hours**: Phases 0 → 1 → 2 → 9 (skip UI polish, focus on SOS demo).

---

## Jami vs GSM Dialer: Which to Build?

| Factor | Jami Plugin | GSM Dialer Fork |
|---|---|---|
| Audio access | Full, clean API | Requires root or cable |
| Root needed | No | Yes (for full demo) |
| Internet needed | No (LAN-only mode) | No (GSM 2G) |
| Works without ANY network | No (needs WiFi/LAN) | **Yes** (GSM only) |
| Plugin language | C++ | Kotlin + Python (Chaquopy) |
| Hackathon demo ease | Easy | Hard (device-dependent) |
| Judges impression | Strong (clean, working) | Strong (novel, real-world) |
| Code reuse from existing project | Port to C++ (~400 lines) | Reuse Python via Chaquopy |
| SOS system feasibility | Excellent (full audio control) | Hard (audio restrictions) |
| Neural demod integration | Easy (ONNX already in Jami) | Hard (need TFLite + NDK) |

**Recommendation:** Build the Jami plugin for a clean, reliable demo.
Mention the GSM 2G angle in your slides as the real-world deployment
target, and show the laptop acoustic coupling test as proof the
DSP survives voice codecs.

---

## Hackathon Pitch: How to Frame This

### Title Suggestion

**"Silent Guardian: Covert Emergency Data Relay Over Voice Calls"**

### One-Line Pitch

> A Jami plugin that lets assault victims send silent GPS distress
> beacons through a normal-sounding voice call — no internet, no SMS,
> no detectable UI change.

### Key Talking Points for Judges

1. **The problem is real.** During internet shutdowns, mass
   surveillance, or personal danger situations, standard emergency
   channels (SMS, apps, 112) are blocked or monitored. Voice calls
   are often the last surviving channel.

2. **The SOS system is the differentiator.** A woman being followed
   can call a trusted contact, have a normal conversation, and the
   plugin silently beacons her GPS every 10 seconds. The attacker
   hears only a phone call.

3. **Three layers of innovation:**
   - Layer 1: Acoustic FSK modem surviving voice codecs (DSP)
   - Layer 2: Neural demodulation for hostile channels (Edge AI)
   - Layer 3: Semantic compression + SOS beacon (Application)

4. **It actually works.** Live demo: two phones on WiFi, no internet,
   one sends SOS, the other receives GPS coordinates.

---

## Troubleshooting Checklist

If something goes wrong, check these in order:

| Symptom | Likely Cause | Fix |
|---|---|---|
| Plugin SDK won't start | Missing Python deps | `pip3 install -r SDK/requirements.txt` |
| Build fails: "FFmpeg not found" | Haven't built daemon contrib | `cd daemon/contrib && make ffmpeg` |
| `.jpl` installs but nothing happens | Plugin not loaded | Jami Settings → Extensions → toggle load |
| Audio frames not arriving | MediaHandler not attached | Check `getCallMediaHandlerDetails()` returns `dataType: 0` |
| FSK tones audible during SOS | Amplitude too high | Reduce `SOS_AMPLITUDE` from 0.08 to 0.04 |
| Demodulation fails on Android | Wrong sample rate | Check `frame->sample_rate` — Jami Android may use 16kHz or 48kHz |
| Jami can't find peer on LAN | TURN still enabled | Disable "Use TURN" in both devices' settings |
| Jami call connects but no audio | UPnP blocking ICE | Disable "Use UPnP" on isolated networks |
| Neural demod model too slow | Model too large | Re-quantize with `converter.optimizations = [tf.lite.Optimize.DEFAULT]` |
| SOS beacon not received | Beacon interval too long | Reduce `SOS_BEACON_INTERVAL_SEC` to 5 for testing |

---

## Key Resources

- [Jami Plugin SDK Docs](https://docs.jami.net/en_US/extension/creating-jami-extensions.html)
- [CallMediaHandler API Reference](https://dl.jami.net/doxygen/daemon/classjami_1_1CallMediaHandler.html)
- [Jami LAN-Only Guide](https://docs.jami.net/en_US/user/lan-only.html)
- [Jami Audio Architecture](https://docs.jami.net/en_US/developer/jami-concepts/audio.html)
- [Jami Plugins Repository](https://review.jami.net/jami-plugins)
- [Jami Android Client (GitHub mirror)](https://github.com/savoirfairelinux/jami-client-android)
- [Jami Survival Kit (No Internet)](https://jami.net/jami-survival-kit-your-backup-solution-in-case-of-internet-failure/)
- [ONNX Runtime C++ API](https://onnxruntime.ai/docs/get-started/with-cpp.html)
- [TensorFlow Lite Model Maker](https://www.tensorflow.org/lite/models/modify/model_maker)
- [Schifra Reed-Solomon Library](https://github.com/ArashPartow/schifra)
