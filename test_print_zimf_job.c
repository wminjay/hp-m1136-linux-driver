/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#include "print_zimf_job.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char wire[512 * 1024], output[65536], expected[65536], scratch[131072];
static uint32_t wire_bytes, allocations, outstanding, fail_at;

static void *allocate(void *context, uint32_t bytes) {
    (void)context;
    if (++allocations == fail_at) return NULL;
    void *p = malloc(bytes);
    assert(p);
    outstanding++;
    return p;
}

static void release(void *context, void *p) {
    (void)context;
    assert(p && outstanding);
    outstanding--;
    free(p);
}

static uint32_t write_wire(void *context, void *printer, const unsigned char *bytes,
    uint32_t count, uint32_t *used) {
    (void)context;
    (void)printer;
    assert(wire_bytes + count <= sizeof(wire));
    memcpy(wire + wire_bytes, bytes, count);
    wire_bytes += count;
    *used = count;
    return 1;
}

static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static unsigned char *record(uint32_t kind, uint32_t ordinal) {
    for (uint32_t at = 4; at < wire_bytes; at += word(wire + at + 4))
        if (word(wire + at + 16) == kind && !ordinal--) return wire + at;
    abort();
}

static const struct pz_allocator allocator = {NULL, allocate, release};
static const struct pz_job_page settings[] = {
    {600, 600, 9, 7, 1, 0, 17, PJ_TWO_LINE_TP},
    {1200, 600, 1, 1, 2, 1, 23, PJ_TWO_LINE_AT16}
};

static void check_failure(uint32_t bytes, uint32_t pages, uint32_t capacity, uint32_t wanted) {
    uint32_t used = 123;
    memset(output, 0x5a, sizeof(output));
    assert(pz_build_job(&allocator, wire, bytes, settings, pages, 2, output, capacity, &used) == wanted);
    assert(!used && !outstanding);
    for (size_t i = 0; i < sizeof(output); i++) assert(output[i] == 0x5a);
}

int main(void) {
    unsigned char mode[72] = {0};
    mode[68] = sizeof(mode);
    struct pd_services services = {.allocate = allocate, .release = release, .write = write_wire};
    struct pd_surface surface = {0};
    struct pd_document *document = pd_doc_start(&services, NULL, mode, sizeof(mode), NULL, NULL, &surface);
    assert(document && pd_doc_ready(document));
    struct pj_page pages[2];
    static unsigned char packed[2][40 * 98], raster[1025 * 98];
    const uint32_t widths[] = {259, 320}, strides[] = {781, 1025};
    const uint32_t height = 98;
    for (unsigned i = 0; i < 2; i++) {
        uint32_t width = widths[i], stride = strides[i], bit_stride = (width + 31) / 32 * 4;
        surface.sizlBitmap = (struct pd_size){(int32_t)width, (int32_t)height};
        surface.iBitmapFormat = 5;
        surface.cjBits = height * stride;
        surface.pvBits = raster;
        surface.pvScan0 = raster + (i ? (height - 1) * stride : 0);
        surface.lDelta = i ? -(int32_t)stride : (int32_t)stride;
        assert(pd_doc_page_start(document, &surface));
        for (uint32_t y = 0; y < height; y++) {
            unsigned char *row = raster + (i ? height - y - 1 : y) * stride;
            memset(row + 3 * width, 87, stride - width * 3);
            for (uint32_t x = 0; x < width; x++) {
                int black = (x * 29 + y * 13 + x * y) % 17 < 7;
                memset(row + x * 3, black ? 0 : 255, 3);
                if (black) packed[i][y * bit_stride + x / 8] |= 0x80 >> (x % 8);
            }
        }
        assert(pd_doc_send(document, &surface));
        pages[i] = (struct pj_page){
            {packed[i], bit_stride * height, bit_stride * 8, height, settings[i].stripe_height, settings[i].codec},
            width, settings[i].resolution_x, settings[i].resolution_y, settings[i].paper,
            settings[i].source, settings[i].media, settings[i].toner_save
        };
        if (!i) assert(pd_doc_reset(document, mode, sizeof(mode)));
    }
    assert(pd_doc_finish(document, 0, &surface));
    pd_doc_delete(document);
    assert(!outstanding);

    uint32_t expected_bytes, used;
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected), &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    allocations = 0;
    assert(pz_build_job(&allocator, wire, wire_bytes, settings, 2, 2, output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    uint32_t total_allocations = allocations;
    for (uint32_t i = 1; i <= total_allocations; i++) {
        fail_at = i;
        allocations = 0;
        check_failure(wire_bytes, 2, sizeof(output), PZ_MEMORY);
    }
    fail_at = 0;

    check_failure(wire_bytes - 1, 2, sizeof(output), PZ_TRUNCATED);
    check_failure(wire_bytes + 1, 2, sizeof(output), PZ_FORMAT);
    check_failure(wire_bytes, 1, sizeof(output), PZ_FORMAT);
    check_failure(wire_bytes, 2, 64, PZ_LIMIT);

    unsigned char *first = record(9, 0), *second = record(9, 1);
    first[104 + 44 + 2] ^= 1;
    check_failure(wire_bytes, 2, sizeof(output), PZ_UNSUPPORTED);
    first[104 + 44 + 2] ^= 1;
    unsigned char *pixel = first + 228 + 65536;
    *pixel ^= 255;
    check_failure(wire_bytes, 2, sizeof(output), PZ_UNSUPPORTED);
    *pixel ^= 255;
    pixel = second + 228;
    unsigned char old = *pixel;
    *pixel = 127;
    check_failure(wire_bytes, 2, sizeof(output), PZ_UNSUPPORTED);
    *pixel = old;
    second[16] = 10;
    check_failure(wire_bytes, 2, sizeof(output), PZ_UNSUPPORTED);
    second[16] = 9;
    record(12, 0)[20] = 1;
    check_failure(wire_bytes, 2, sizeof(output), PZ_FORMAT);
    record(12, 0)[20] = 2;

    used = 777;
    assert(pz_build_job(&allocator, wire, wire_bytes, settings, 2, 2, wire, sizeof(output), &used) == PZ_ARGUMENT);
    assert(used == 777);
    printf("2 pages, %u output bytes, %u allocation failures, 10 rejection checks\n",
        expected_bytes, total_allocations);
    return 0;
}
