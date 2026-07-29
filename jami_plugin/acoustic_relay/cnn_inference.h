#pragma once

#include <vector>
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace cnn {

// 1D Convolution over single-channel data
inline std::vector<float> conv1d(const std::vector<float>& input, const std::vector<float>& weights, int kernel_size, int stride = 1) {
    if (weights.size() != static_cast<size_t>(kernel_size)) {
        throw std::invalid_argument("Weights size must match kernel_size");
    }
    
    int out_len = (input.size() - kernel_size) / stride + 1;
    if (out_len <= 0) return {};
    
    std::vector<float> output(out_len, 0.0f);
    
    for (int i = 0; i < out_len; ++i) {
        float sum = 0.0f;
        for (int k = 0; k < kernel_size; ++k) {
            sum += input[i * stride + k] * weights[k];
        }
        output[i] = sum;
    }
    
    return output;
}

// ReLU Activation
inline std::vector<float> relu(const std::vector<float>& input) {
    std::vector<float> output(input.size());
    for (size_t i = 0; i < input.size(); ++i) {
        output[i] = std::max(0.0f, input[i]);
    }
    return output;
}

// 1D Max Pooling
inline std::vector<float> maxpool1d(const std::vector<float>& input, int pool_size, int stride) {
    int out_len = (input.size() - pool_size) / stride + 1;
    if (out_len <= 0) return {};
    
    std::vector<float> output(out_len, 0.0f);
    
    for (int i = 0; i < out_len; ++i) {
        float max_val = -1e9f;
        for (int p = 0; p < pool_size; ++p) {
            max_val = std::max(max_val, input[i * stride + p]);
        }
        output[i] = max_val;
    }
    
    return output;
}

// Dense (Fully Connected) Layer
inline std::vector<float> dense(const std::vector<float>& input, const std::vector<float>& weights, const std::vector<float>& bias, int out_features) {
    int in_features = input.size();
    if (weights.size() != static_cast<size_t>(in_features * out_features) || bias.size() != static_cast<size_t>(out_features)) {
        throw std::invalid_argument("Weights/bias dimension mismatch in dense layer");
    }
    
    std::vector<float> output(out_features, 0.0f);
    
    for (int o = 0; o < out_features; ++o) {
        float sum = bias[o];
        for (int i = 0; i < in_features; ++i) {
            sum += input[i] * weights[o * in_features + i];
        }
        output[o] = sum;
    }
    
    return output;
}

// Softmax Activation
inline std::vector<float> softmax(const std::vector<float>& input) {
    std::vector<float> output(input.size());
    float max_val = *std::max_element(input.begin(), input.end());
    float sum = 0.0f;
    for (size_t i = 0; i < input.size(); ++i) {
        output[i] = std::exp(input[i] - max_val);
        sum += output[i];
    }
    for (size_t i = 0; i < output.size(); ++i) {
        output[i] /= sum;
    }
    return output;
}

// Helper to generate mathematical filters for the Analytical CNN
inline std::vector<float> generate_gabor_weights(int kernel_size, float freq, float sample_rate, bool is_cosine) {
    std::vector<float> weights(kernel_size);
    const float PI = 3.14159265358979323846f;
    for (int i = 0; i < kernel_size; ++i) {
        float t = static_cast<float>(i) / sample_rate;
        if (is_cosine) {
            weights[i] = std::cos(2.0f * PI * freq * t);
        } else {
            weights[i] = std::sin(2.0f * PI * freq * t);
        }
    }
    return weights;
}

// Analytical Inference Engine (Hardcoded mathematically perfect weights)
inline std::vector<uint8_t> demodulate_fsk_cnn(const std::vector<float>& audio_buffer) {
    const float SAMPLE_RATE = 48000.0f;
    const float BAUD_RATE = 300.0f;
    const float MARK_FREQ = 1200.0f;
    const float SPACE_FREQ = 2200.0f;
    const int kernel_size = static_cast<int>(SAMPLE_RATE / BAUD_RATE); // 160
    
    if (audio_buffer.size() < static_cast<size_t>(kernel_size)) return {};

    // 1. Generate Analytical Weights (Gabor / DFT basis)
    auto mark_cos = generate_gabor_weights(kernel_size, MARK_FREQ, SAMPLE_RATE, true);
    auto mark_sin = generate_gabor_weights(kernel_size, MARK_FREQ, SAMPLE_RATE, false);
    auto space_cos = generate_gabor_weights(kernel_size, SPACE_FREQ, SAMPLE_RATE, true);
    auto space_sin = generate_gabor_weights(kernel_size, SPACE_FREQ, SAMPLE_RATE, false);
    
    // 2. Convolution (stride = kernel_size to jump symbol by symbol)
    auto c_mc = conv1d(audio_buffer, mark_cos, kernel_size, kernel_size);
    auto c_ms = conv1d(audio_buffer, mark_sin, kernel_size, kernel_size);
    auto c_sc = conv1d(audio_buffer, space_cos, kernel_size, kernel_size);
    auto c_ss = conv1d(audio_buffer, space_sin, kernel_size, kernel_size);
    
    // 3. Magnitude Calculation (equivalent to specialized Dense + Activation layers)
    std::vector<uint8_t> bits;
    for (size_t i = 0; i < c_mc.size(); ++i) {
        float mark_mag = std::sqrt(c_mc[i]*c_mc[i] + c_ms[i]*c_ms[i]);
        float space_mag = std::sqrt(c_sc[i]*c_sc[i] + c_ss[i]*c_ss[i]);
        
        // 1 if mark > space, 0 otherwise
        bits.push_back(mark_mag > space_mag ? 1 : 0);
    }
    
    return bits;
}

} // namespace cnn
