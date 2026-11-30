/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#include "print_zimf_job.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef TEST_PRINT_PROCESSOR
void check_print_processor(const unsigned char *, uint32_t, const unsigned char *, uint32_t);
void check_print_processor_bad_document(const unsigned char *, uint32_t);
#endif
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

static void put16(unsigned char *p, uint32_t v) {
    p[0] = (unsigned char)v;
    p[1] = (unsigned char)(v >> 8);
}

static void put32(unsigned char *p, uint32_t v) {
    put16(p, v);
    put16(p + 2, v >> 16);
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

static void check_field_rejection(unsigned char *field, uint32_t value, uint32_t rc) {
    uint32_t used = 123, saved = word(field);
    put32(field, value);
    memset(output, 0x5a, sizeof(output));
    uint32_t actual = pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used);
    if (actual != rc)
        fprintf(stderr, "Unexpected result at byte %zu: expected %u, got %u\n",
            (size_t)(field - wire), rc, actual);
    assert(actual == rc);
    assert(!used && !outstanding);
    for (size_t i = 0; i < sizeof(output); i++) assert(output[i] == 0x5a);
    put32(field, saved);
}

static unsigned char *record_mode(uint32_t kind, uint32_t ordinal) {
    unsigned char *packet = record(kind, ordinal);
    struct pz_record rec = {
        packet, word(packet + 4), word(packet + 4), 0, word(packet + 12), kind, 0, 1
    };
    const unsigned char *tags;
    uint32_t count;
    struct pz_tag mode;
    assert(pz_vector(&rec, 0, &tags, &count) == PZ_OK);
    assert(pz_tag_find(tags, count, 3, &mode) == PZ_OK);
    return (unsigned char *)mode.data;
}

static unsigned char *page_mode(uint32_t page) {
    return record_mode(13, page);
}

static void check_index_rejections(void) {
    unsigned char *index = record(12, 0);
    unsigned char *tags = index + word(index + 32);
    unsigned char *offsets = tags + 8;
    unsigned char *pairs = offsets + 68;
    check_field_rejection(tags + 4, word(tags + 4) ^ 1, PZ_FORMAT);
    check_field_rejection(offsets, word(offsets) + 1, PZ_FORMAT);
    check_field_rejection(offsets + 4 + 13 * 4, 0, PZ_FORMAT);
    check_field_rejection(pairs, word(pairs) - 8, PZ_FORMAT);
    check_field_rejection(pairs + 4, word(pairs + 12), PZ_FORMAT);
    check_field_rejection(pairs + 16, 0, PZ_FORMAT);
    check_field_rejection(pairs, (word(pairs) & ~(511u << 16)) | (2u << 16), PZ_FORMAT);
#ifdef TEST_PRINT_PROCESSOR
    uint32_t saved = word(pairs + 8);
    put32(pairs + 8, 0);
    check_print_processor_bad_document(wire, wire_bytes);
    put32(pairs + 8, saved);
#endif
}

static void mixed_patch(unsigned char *pixels, unsigned char *bits,
    uint32_t height, uint32_t stride, uint32_t bit_stride, int bottom_up) {
    static const unsigned char bgr[][3] = {
        {128, 128, 128}, {255, 0, 0}, {0, 255, 0}, {0, 0, 255},
        {7, 7, 7}, {8, 8, 8}, {0, 0, 0}, {255, 255, 255}
    };
    static const unsigned char golden[][4] = {
        {0x57, 0x15, 0xf7, 0xf0},
        {0xaf, 0xab, 0xff, 0xf0},
        {0x5d, 0x55, 0xff, 0xf0},
        {0xaf, 0xaf, 0xff, 0xf0}
    };
    for (uint32_t y = 0; y < 4; y++) {
        uint32_t row = bottom_up ? height - 1 - y : y;
        for (size_t i = 0; i < sizeof(bgr) / sizeof(*bgr); i++)
            for (uint32_t x = 0; x < 4; x++)
                memcpy(pixels + row * stride + (4 * i + x) * 3, bgr[i], 3);
        memcpy(bits + y * bit_stride, golden[y], sizeof(golden[y]));
    }
}

static uint32_t big_word(const unsigned char *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static uint32_t drop_reference_ret(uint32_t bytes, uint32_t page_index) {
    uint32_t at = sizeof("\033E\033%-12345X@PJL ENTER LANGUAGE=ZJS\nJZJZ") - 1;
    while (at + 16 <= bytes) {
        uint32_t length = big_word(expected + at);
        assert(length >= 16 && length <= bytes - at);
        if (big_word(expected + at + 4) == 2 && page_index-- == 0) {
            assert(length == 184 && big_word(expected + at + 8) == 14);
            uint32_t item = at + 16 + 12 * 12;
            assert(expected[item + 5] == 22 && big_word(expected + item + 8) == 1);
            memmove(expected + item, expected + item + 12, bytes - item - 12);
            expected[at + 3] -= 12;
            expected[at + 11]--;
            expected[at + 13] -= 12;
            return bytes - 12;
        }
        at += length;
    }
    abort();
}

static void check_collated_job(unsigned char *mode, uint32_t mode_bytes) {
    struct pd_services services = {.allocate = allocate, .release = release, .write = write_wire};
    unsigned char raster[32 * 3];
    struct pd_surface surface = {.sizlBitmap = {32, 1}, .iBitmapFormat = 5,
        .cjBits = sizeof(raster), .pvBits = raster, .pvScan0 = raster, .lDelta = sizeof(raster)};
    unsigned char bits[3][4] = {{0x80}, {0x40}, {0x20}};
    struct pj_page pages[6];
    wire_bytes = 0;
    put16(mode + 78, 9);
    put16(mode + 88, 7);
    put16(mode + 100, 1);
    struct pd_document *document = pd_doc_start(&services, NULL, mode, mode_bytes, NULL, NULL, &surface);
    assert(document && pd_doc_ready(document));
    for (uint32_t page = 0; page < 3; page++) {
        assert(pd_doc_page_start(document, &surface));
        memset(raster + page * 3, 0, 3);
        assert(pd_doc_send(document, &surface));
        pages[page] = (struct pj_page){
            {bits[page], 4, 32, 1, 128, PJ_TWO_LINE_TP}, 32, 600, 600, 9, 7, 0, 0
        };
        pages[page + 3] = pages[page];
    }
    assert(pd_doc_finish(document, 0, &surface));
    pd_doc_delete(document);
    assert(!outstanding);

    uint32_t expected_bytes, used;
    assert(pj_build_job(pages, 6, 1, expected, sizeof(expected), &expected_bytes,
        scratch, sizeof(scratch)) == PJ_OK);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, expected_bytes, &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    memset(output, 0x5a, sizeof(output));
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, expected_bytes - 1, &used) == PZ_LIMIT);
    assert(!used && !outstanding);
    for (size_t i = 0; i < sizeof(output); i++) assert(output[i] == 0x5a);
    check_field_rejection(page_mode(1) + 100, 0, PZ_UNSUPPORTED);
    check_field_rejection(page_mode(2) + 100, 2, PZ_UNSUPPORTED);
    check_index_rejections();
#ifdef TEST_PRINT_PROCESSOR
    check_print_processor(wire, wire_bytes, expected, expected_bytes);
#endif

    for (uint32_t page = 0; page < 3; page++)
        put16(page_mode(page) + 86, 999);
    put16(record_mode(1, 0) + 86, 999);
    memset(output, 0x5a, sizeof(output));
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_LIMIT);
    assert(!used && !outstanding);
    for (size_t i = 0; i < sizeof(output); i++) assert(output[i] == 0x5a);
    puts("Collated 3 pages x 2 sets in order; mixed flags, invalid flags and excess sets rejected");
}

int main(void) {
    enum {PUBLIC = 220, PRIVATE = 0x334};
    unsigned char mode[PUBLIC + PRIVATE] = {0};
    put16(mode + 68, PUBLIC);
    put16(mode + 70, PRIVATE);
    put32(mode + 72, 0x0200b703);
    put16(mode + 76, 1);
    put16(mode + 78, 9);
    put16(mode + 86, 2);
    put16(mode + 88, 7);
    put16(mode + 90, 600);
    put16(mode + 94, 1);
    put16(mode + 96, 600);
    put32(mode + 196, 1);
    put32(mode + PUBLIC, 0x4d444453);
    put32(mode + PUBLIC + 0x174, PRIVATE);
    mode[PUBLIC + 0x180] = 4;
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
        if (!i) {
            put16(mode + 78, 1);
            put16(mode + 88, 4);
            mode[PUBLIC + 0x180] = 12;
            assert(pd_doc_reset(document, mode, sizeof(mode)));
        }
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

    for (unsigned i = 0; i < 2; i++) {
        pages[i].bitmap.stripe_height = 128;
        pages[i].bitmap.codec = PJ_TWO_LINE_TP;
        pages[i].resolution_x = pages[i].resolution_y = 600;
        pages[i].paper = i ? 2 : 9;
        pages[i].source = i ? 2 : 7;
        pages[i].media = 0;
        pages[i].toner_save = i;
    }
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected), &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    unsigned char *mode1 = page_mode(0), *mode2 = page_mode(1);
    unsigned char *start_mode = record_mode(1, 0), *reset_mode = record_mode(5, 0);
    check_field_rejection(start_mode + 68, word(start_mode + 68) ^ 1, PZ_FORMAT);
    check_field_rejection(reset_mode + PUBLIC + 0x174, 0x200, PZ_FORMAT);
    check_field_rejection(mode2 + 196, 265, PZ_FORMAT);
#ifdef TEST_PRINT_PROCESSOR
    put32(mode2 + 196, 265);
    check_print_processor_bad_document(wire, wire_bytes);
    put32(mode2 + 196, 1);
#endif
    check_field_rejection(mode2 + 86, 0x00040003, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 94, 0x02580002, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 196, 0x10001, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 78, 500, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 78, 256, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 76, 0x00090003, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + 90, 1200, PZ_UNSUPPORTED);
    check_field_rejection(mode1 + PUBLIC + 0x174, 0x200, PZ_FORMAT);
    check_field_rejection(mode2 + PUBLIC + 0x140, 2, PZ_UNSUPPORTED);
    printf("2 mode-derived pages, %u output bytes, 9 mode rejection checks\n", expected_bytes);
    put32(mode2 + PUBLIC + 0x40, 1);
    memcpy(reset_mode, mode2, sizeof(mode));
    pages[1].resolution_y = 400;
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected), &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    puts("SD Y resolution override matched on page 2");
    static const uint16_t formats[][2] = {
        {9, 9}, {1, 2}, {5, 3}, {7, 1}, {11, 25}, {13, 96},
        {20, 81}, {27, 27}, {28, 91}, {34, 100}, {37, 96}, {43, 71},
        {70, 24}, {82, 72}, {257, 17}, {258, 10}, {263, 89}, {264, 34}
    };
    for (size_t i = 0; i < sizeof(formats) / sizeof(formats[0]); i++) {
        put16(mode1 + 78, formats[i][0]);
        memcpy(start_mode, mode1, sizeof(mode));
        pages[0].paper = formats[i][1];
        assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
            &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
        assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
        assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    }
    puts("18 HPM1130SD.SDD paper IDs mapped to M1136 PPD codes");

    static const uint16_t media_types[] = {258, 282, 262, 283, 2, 265, 513, 267, 514, 515, 512};
    for (size_t i = 0; i < sizeof(media_types) / sizeof(*media_types); i++) {
        put32(mode2 + 196, media_types[i]);
        memcpy(reset_mode, mode2, sizeof(mode));
        pages[1].media = media_types[i];
        assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
            &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
        assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
        assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    }
    put32(mode2 + 72, word(mode2 + 72) & ~0x02000000u);
    memcpy(reset_mode, mode2, sizeof(mode));
    pages[1].media = 0;
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
        &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    put32(mode2 + 196, 265);
    put32(mode2 + 72, word(mode2 + 72) | 0x02000000);
    pages[1].media = 265;
    puts("11 media IDs matched per-page ZJS, field-absent fallback kept plain");

    mode2[PUBLIC + 0x180] &= (unsigned char)~4u;
    memcpy(reset_mode, mode2, sizeof(mode));
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
        &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    expected_bytes = drop_reference_ret(expected_bytes, 1);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, expected_bytes, &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    mode2[PUBLIC + 0x180] |= 4;
    memcpy(reset_mode, mode2, sizeof(mode));
    puts("RET item preserved on page 1 and omitted on page 2 at exact output capacity");

    mixed_patch(first + 228, packed[0], height, strides[0], pages[0].bitmap.width / 8, 0);
    mixed_patch(second + 228, packed[1], height, strides[1], pages[1].bitmap.width / 8, 1);
    check_failure(wire_bytes, 2, sizeof(output), PZ_UNSUPPORTED);
    assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
        &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
    assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    puts("Mixed BGR and threshold boundaries passed with both row directions");

    enum { ROTATED_STRIDE = 16 };
    unsigned char rotated[ROTATED_STRIDE * 320];
    uint32_t width = widths[1], stride = pages[1].bitmap.width / 8;
    put16(mode2 + 76, 2);
    pages[1].width = height;
    pages[1].bitmap.data = rotated;
    pages[1].bitmap.width = ROTATED_STRIDE * 8;
    pages[1].bitmap.height = width;
    pages[1].bitmap.bytes = ROTATED_STRIDE * width;
    for (uint32_t reverse = 0; reverse < 2; reverse++) {
        mode2[PUBLIC + 0x180] = (unsigned char)(12u | reverse * 2);
        memcpy(reset_mode, mode2, sizeof(mode));
        memset(rotated, 0, sizeof(rotated));
        for (uint32_t y = 0; y < width; y++) {
            for (uint32_t x = 0; x < height; x++) {
                uint32_t source_x = reverse ? width - 1 - y : y;
                uint32_t source_y = reverse ? x : height - 1 - x;
                unsigned char source = packed[1][source_y * stride + source_x / 8];
                if ((source << (source_x & 7)) & 0x80)
                    rotated[y * ROTATED_STRIDE + x / 8] |= 0x80 >> (x & 7);
            }
        }
        assert(pj_build_job(pages, 2, 2, expected, sizeof(expected),
            &expected_bytes, scratch, sizeof(scratch)) == PJ_OK);
        allocations = 0;
        assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_OK);
        assert(used == expected_bytes && !memcmp(output, expected, used) && !outstanding);
    }
    uint32_t rotated_allocations = allocations;
    for (uint32_t i = 1; i <= rotated_allocations; i++) {
        fail_at = i;
        allocations = used = 0;
        memset(output, 0x5a, sizeof(output));
        assert(pz_build_m1136_job(&allocator, wire, wire_bytes, output, sizeof(output), &used) == PZ_MEMORY);
        assert(!outstanding && !used && output[0] == 0x5a);
    }
    fail_at = 0;
    printf("Portrait and landscape in one job, both landscape directions, %u allocation failures\n",
        rotated_allocations);
    mode[PUBLIC + 0x180] = 4;
    check_collated_job(mode, sizeof(mode));
    return 0;
}
