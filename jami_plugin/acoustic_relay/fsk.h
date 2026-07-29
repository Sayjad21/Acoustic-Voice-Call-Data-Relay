#pragma once
#include <vector>
#include <cmath>
#include <cstdint>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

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
