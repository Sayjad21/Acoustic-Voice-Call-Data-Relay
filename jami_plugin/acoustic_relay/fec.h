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
