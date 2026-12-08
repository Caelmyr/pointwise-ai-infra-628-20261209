#include "receipt.h"

void packed_reduce(const uint8_t *cells, uint32_t count, uint32_t route,
                   uint32_t limit, uint8_t *out) {
    struct extremes result = {0};
    for (uint32_t i = 0; i < count; ++i) {
        fold(&result, load_sample(cells + 2 * i));
    }
    receipt(out, route, limit, result);
}

void packed_frame(const uint8_t *cells, const uint8_t *table,
                  uint32_t count, uint8_t *out) {
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t offset = load32(table);
        uint32_t width = load32(table + 4);
        packed_reduce(cells ? cells + offset : cells, width,
                      load32(table + 8), load32(table + 12), out);
        table += 16;
        out += RECEIPT_SIZE;
    }
}
