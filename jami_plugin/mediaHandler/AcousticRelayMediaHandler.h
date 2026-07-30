#pragma once

#include "plugin/mediahandler.h"
#include "plugin/streamdata.h"
#include "../acoustic_relay/fsk.h"
#include "../acoustic_relay/framing.h"
#include "../acoustic_relay/fec.h"
#include "../acoustic_relay/bitops.h"
#include <mutex>
#include <queue>
#include <string>
#include <algorithm>
#include <cstdio>

extern "C" {
#include <libavutil/frame.h>
}

class AcousticRelayObserver : public jami::Observer<AVFrame*> {
public:
    enum class Mode { IDLE, SENDING, RECEIVING };

    // Base is Observer<AVFrame*>::update(Observable<AVFrame*>*, const AVFrame*&) —
    // i.e. AVFrame* const&, not AVFrame* by value; `override` requires the exact match.
    void update(jami::Observable<AVFrame*>* /*obs*/, AVFrame* const& frame) override {
        if (!frame || frame->nb_samples == 0) return;

        std::lock_guard<std::mutex> lock(mutex_);

        // fsk.h hardcodes SAMPLE_RATE=48000. The daemon's internal audio format
        // starts at 16000 Hz mono (AudioFormat::DEFAULT() in audio_format.h) and
        // gets renegotiated to the capture device's rate, clamped to [16000,
        // 48000] (audiolayer.cpp) — 48000 is common but never guaranteed. A
        // mismatch here means SAMPLES_PER_BIT/Goertzel math silently demodulates
        // garbage with no error signal, so fail loud instead per this project's
        // "fail loud, never silently deliver corrupted data" convention.
        if (!checkedFormat_) {
            checkedFormat_ = true;
            formatOk_ = (frame->sample_rate == SAMPLE_RATE)
                        && (frame->format == AV_SAMPLE_FMT_FLTP || frame->format == AV_SAMPLE_FMT_S16);
            if (!formatOk_) {
                std::fprintf(stderr,
                    "AcousticRelay: ERROR: unsupported audio format — got sample_rate=%d format=%d, "
                    "expected sample_rate=%d format=FLTP(%d)/S16(%d). Refusing to modulate/demodulate.\n",
                    frame->sample_rate, frame->format, SAMPLE_RATE,
                    (int) AV_SAMPLE_FMT_FLTP, (int) AV_SAMPLE_FMT_S16);
            }
        }
        if (!formatOk_) return;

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
            }
        }

        if (send_pos_ >= send_buffer_.size()) {
            mode_ = Mode::IDLE;
            send_buffer_.clear();
        }
    }

    void collectSamples(AVFrame* frame) {
        // Accumulate incoming audio samples for demodulation
        int nb_samples = frame->nb_samples;

        if (frame->format == AV_SAMPLE_FMT_FLTP) {
            float* data = reinterpret_cast<float*>(frame->data[0]);
            for (int i = 0; i < nb_samples; i++) {
                recv_buffer_.push_back(data[i]);
            }
        } else if (frame->format == AV_SAMPLE_FMT_S16) {
            int16_t* data = reinterpret_cast<int16_t*>(frame->data[0]);
            for (int i = 0; i < nb_samples; i++) {
                recv_buffer_.push_back(static_cast<float>(data[i]) / 32768.0f);
            }
        }
    }

    std::mutex mutex_;
    Mode mode_ = Mode::IDLE;
    bool checkedFormat_ = false;
    bool formatOk_ = false;

    // Sending state
    std::vector<float> send_buffer_;
    size_t send_pos_ = 0;

    // Receiving state
    std::vector<float> recv_buffer_;
};
