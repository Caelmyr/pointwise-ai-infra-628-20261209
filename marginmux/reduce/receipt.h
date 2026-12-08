#ifndef MARGINMUX_RECEIPT_H
#define MARGINMUX_RECEIPT_H

#include <stdint.h>

#define RECEIPT_SIZE 28u

struct extremes {
    uint32_t count;
    int32_t low;
    int32_t high;
    uint32_t low_at;
    uint32_t high_at;
};

static inline uint32_t load32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
        ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static inline int32_t load_sample(const uint8_t *p) {
    int32_t bits = (int32_t)p[0] + 256 * (int32_t)p[1];
    return (bits ^ 32768) - 32768;
}

static inline int64_t load_stride(const uint8_t *p) {
    uint32_t bits = load32(p);
    return (int64_t)(bits ^ UINT32_C(0x80000000)) - INT64_C(2147483648);
}

static inline void store16(uint8_t *p, uint32_t bits) {
    p[0] = (uint8_t)bits;
    p[1] = (uint8_t)(bits >> 8);
}

static inline void store32(uint8_t *p, uint32_t bits) {
    store16(p, bits);
    store16(p + 2, bits >> 16);
}

static inline void fold(struct extremes *result, int32_t value) {
    if (value < result->low || result->count == 0) {
        result->low = value;
        result->low_at = result->count;
    }
    if (value > result->high || result->count == 0) {
        result->high = value;
        result->high_at = result->count;
    }
    result->count++;
}

static inline void receipt(uint8_t *out, uint32_t route, uint32_t limit, struct extremes r) {
    uint32_t width = (uint32_t)(r.high - r.low);
    uint32_t decision = r.count == 0 ? 0 : width >= limit ? 2 : 1;
    store32(out, route);
    store32(out + 4, r.count);
    store16(out + 8, (uint32_t)r.low);
    store16(out + 10, (uint32_t)r.high);
    store32(out + 12, width);
    store32(out + 16, r.count ? r.low_at : UINT32_MAX);
    store32(out + 20, r.count ? r.high_at : UINT32_MAX);
    store32(out + 24, decision);
}

#endif
