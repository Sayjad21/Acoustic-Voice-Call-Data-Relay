#pragma once
#include <vector>
#include <cstdint>
extern "C" {
#include <correct.h>
}

// 255 total bytes per block, 32 parity bytes (corrects up to 16 errors)
constexpr size_t RS_BLOCK_SIZE = 255;
constexpr size_t RS_MESSAGE_SIZE = 223;
constexpr size_t RS_PARITY_SIZE = 32;

class ReedSolomonFEC {
public:
    ReedSolomonFEC() {
        rs_ = correct_reed_solomon_create(correct_rs_primitive_polynomial_ccsds, 1, 1, RS_PARITY_SIZE);
    }
    ~ReedSolomonFEC() {
        if (rs_) correct_reed_solomon_destroy(rs_);
    }

    std::vector<uint8_t> encode(const std::vector<uint8_t>& data) {
        if (data.size() > RS_MESSAGE_SIZE) {
            // Should split into blocks, but for MVP we assume 1 block fits
            return data; 
        }
        std::vector<uint8_t> encoded(data.size() + RS_PARITY_SIZE, 0);
        ssize_t bytes_written = correct_reed_solomon_encode(rs_, data.data(), data.size(), encoded.data());
        if (bytes_written < 0) return data;
        return encoded;
    }

    std::vector<uint8_t> decode(const std::vector<uint8_t>& encoded_data) {
        std::vector<uint8_t> decoded(encoded_data.size(), 0);
        ssize_t bytes_written = correct_reed_solomon_decode(rs_, encoded_data.data(), encoded_data.size(), decoded.data());
        if (bytes_written < 0) {
            // Decoding failed
            return {};
        }
        decoded.resize(bytes_written);
        return decoded;
    }

private:
    correct_reed_solomon* rs_ = nullptr;
};

// Global instance for convenience
inline ReedSolomonFEC& get_fec() {
    static ReedSolomonFEC fec;
    return fec;
}

inline std::vector<uint8_t> fec_encode(const std::vector<uint8_t>& data) {
    return get_fec().encode(data);
}

inline std::vector<uint8_t> fec_decode(const std::vector<uint8_t>& data) {
    return get_fec().decode(data);
}
