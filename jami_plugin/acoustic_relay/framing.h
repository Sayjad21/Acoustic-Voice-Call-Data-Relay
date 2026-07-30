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
