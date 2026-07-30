#pragma once

#include <string>
#include <vector>
#include <unordered_map>
#include <cstdint>
#include <algorithm>

namespace semantic {

// Magic byte to indicate this is a semantically compressed message
constexpr uint8_t SEMANTIC_MAGIC_BYTE = 0xAA;

struct DictionaryEntry {
    uint8_t opcode;
    std::string phrase;
};

// Standard predefined SOS Dictionary (Opcodes 0x01 to 0x0A)
inline const std::vector<DictionaryEntry> SOS_DICTIONARY = {
    {0x01, "SOS - MEDICAL EMERGENCY"},
    {0x02, "SOS - NEED EVACUATION"},
    {0x03, "SOS - UNDER ATTACK"},
    {0x04, "SOS - NO FOOD OR WATER"},
    {0x05, "SOS - TRAPPED"},
    {0x06, "SOS - LOST"},
    {0x07, "STATUS - ALL SAFE"},
    {0x08, "STATUS - INTERNET DOWN"},
    {0x09, "STATUS - MOVING TO RENDEZVOUS"},
    {0x0A, "ACKNOWLEDGE"}
};

// Compress a string. If it perfectly matches a dictionary phrase, it emits:
// [SEMANTIC_MAGIC_BYTE, opcode]
// Otherwise, it emits raw ASCII bytes.
inline std::vector<uint8_t> compress(const std::string& message) {
    for (const auto& entry : SOS_DICTIONARY) {
        if (message == entry.phrase) {
            return {SEMANTIC_MAGIC_BYTE, entry.opcode};
        }
    }
    
    // Fallback to raw bytes
    std::vector<uint8_t> out(message.begin(), message.end());
    return out;
}

// Decompress a byte payload back to a string.
inline std::string decompress(const std::vector<uint8_t>& payload) {
    if (payload.size() == 2 && payload[0] == SEMANTIC_MAGIC_BYTE) {
        uint8_t opcode = payload[1];
        for (const auto& entry : SOS_DICTIONARY) {
            if (entry.opcode == opcode) {
                return entry.phrase;
            }
        }
        return "UNKNOWN_OPCODE";
    }
    
    // Fallback to raw string
    return std::string(payload.begin(), payload.end());
}

} // namespace semantic
