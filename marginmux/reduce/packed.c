#include "receipt.h"

#include <stddef.h>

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

/*
 * Merged frame entry point.
 *
 * Performs request inspection, reference/value budget charging, span
 * geometry validation, strided signed-sample gathering in logical order and
 * receipt serialization in a single native pass.  The ordering of the checks
 * mirrors marginmux.layout.contracts.requests_for exactly:
 *   1. request bounds and threshold            -> status 3 (REQUEST)
 *   2. cumulative referenced-span-row budget  -> status 5 (BUDGET)
 *   3. per-span geometry                       -> status 4 (GEOMETRY)
 *   4. cumulative logical-value budget         -> status 5 (BUDGET)
 *
 * On rejection no receipt is considered committed by the caller; the output
 * buffer may contain partial records and is discarded.  Returns 0 on success
 * and the Status code (3..5) on rejection, with *reject_index set to the
 * first rejected request row (0xffffffff is never used here).
 */
#define MM_MAX_REFERENCES 262144u
#define MM_MAX_VALUES 8388608u

static inline int32_t mm_load_i32(const uint8_t *p) {
    return (int32_t)load32(p);
}

static inline int mm_geometry_valid(uint32_t offset, uint32_t count,
                                    int32_t stride, uint32_t arena_size) {
    if (count == 0) {
        return 1;
    }
    if (count > 1 && stride > -2 && stride < 2) {
        return 0;
    }
    int64_t last = (int64_t)offset + (int64_t)(count - 1) * (int64_t)stride;
    int64_t first = (int64_t)offset;
    int64_t low = first < last ? first : last;
    int64_t high = first > last ? first : last;
    return low >= 0 && high + 2 <= (int64_t)arena_size;
}

uint32_t mm_scan_reduce(const uint8_t *restrict request_table,
                        uint32_t request_count,
                        const uint8_t *restrict span_table,
                        uint32_t span_count,
                        const uint8_t *restrict arena,
                        uint32_t arena_size,
                        uint8_t *restrict out,
                        uint32_t out_cap,
                        uint32_t *restrict reject_index) {
    if (out_cap < (uint32_t)((size_t)request_count * RECEIPT_SIZE)) {
        *reject_index = UINT32_MAX;
        return 1u;
    }

    uint64_t references = 0;
    uint64_t values = 0;

    for (uint32_t i = 0; i < request_count; ++i) {
        const uint8_t *request = request_table + (size_t)i * 16u;
        uint32_t route = load32(request);
        uint32_t first = load32(request + 4);
        uint32_t length = load32(request + 8);
        uint32_t limit = load32(request + 12);

        if (first > span_count || length > span_count - first ||
            limit > 65535u) {
            *reject_index = i;
            return 3u;
        }

        references += length;
        if (references > MM_MAX_REFERENCES) {
            *reject_index = i;
            return 5u;
        }

        struct extremes result = {0};

        for (uint32_t j = 0; j < length; ++j) {
            const uint8_t *span =
                span_table + (size_t)(first + j) * 12u;
            uint32_t offset = load32(span);
            uint32_t width = load32(span + 4);
            int32_t stride = mm_load_i32(span + 8);

            if (!mm_geometry_valid(offset, width, stride, arena_size)) {
                *reject_index = i;
                return 4u;
            }

            values += width;
            if (values > MM_MAX_VALUES) {
                *reject_index = i;
                return 5u;
            }

            if (width == 0) {
                continue;
            }

            for (uint32_t k = 0; k < width; ++k) {
                int64_t position =
                    (int64_t)offset + (int64_t)k * (int64_t)stride;
                fold(&result, load_sample(arena + (size_t)position));
            }
        }

        receipt(out + (size_t)i * RECEIPT_SIZE, route, limit, result);
    }

    return 0u;
}
