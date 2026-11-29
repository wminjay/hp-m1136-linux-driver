/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_packaging_win32.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { PUBLIC_BYTES = 220, PRIVATE_BYTES = 820, MODE_BYTES = 1040 };
static unsigned char fallback[MODE_BYTES];
static unsigned char *local_block, *output_block;
static unsigned queries, fills, begins, ends, conversions, releases;
static int fail_local, fail_heap, fail_free, fail_defaults, fail_begin;
static const uint16_t *expected_device;
static struct pc_source settings;
static int heap;

static uint32_t read_u16(const unsigned char *p) {
    return p[0] | (uint32_t)p[1] << 8;
}

static void put_u16(unsigned char *p, uint32_t value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}

void *LocalAlloc(uint32_t flags, size_t size) {
    assert(flags == 0x40 && size == PM_SCRATCH_BYTES && !local_block);
    if (!fail_local)
        local_block = calloc(1, size);
    return local_block;
}

void *LocalFree(void *block) {
    assert(block == local_block && block);
    free(block);
    local_block = NULL;
    return NULL;
}

void *GetProcessHeap(void) { return &heap; }

void *HeapAlloc(void *handle, uint32_t flags, size_t size) {
    assert(handle == &heap && flags == 8 && !output_block);
    assert(size == MODE_BYTES + PC_IMAGE_BYTES);
    if (!fail_heap)
        output_block = calloc(1, size);
    return output_block;
}

int HeapFree(void *handle, uint32_t flags, void *block) {
    assert(handle == &heap && !flags && block == output_block && block);
    ++releases;
    if (fail_free)
        return 0;
    free(block);
    output_block = NULL;
    return 1;
}

int MultiByteToWideChar(uint32_t page, uint32_t flags, const char *source,
                        int size, uint16_t *target, int capacity) {
    assert(!page && !flags && size == -1 && capacity == 32);
    ++conversions;
    size_t length = strlen(source) + 1;
    assert(length <= (size_t)capacity);
    for (size_t i = 0; i < length; ++i)
        target[i] = (unsigned char)source[i];
    return (int)length;
}

int WideCharToMultiByte(uint32_t page, uint32_t flags, const uint16_t *source,
                        int size, char *target, int capacity, const char *substitute,
                        int *used) {
    assert(!page && !flags && size == -1 && capacity == 32 && !substitute && !used);
    ++conversions;
    int i = 0;
    do {
        assert(i < capacity && source[i] <= 255);
        target[i] = (char)source[i];
    } while (source[i++]);
    return i;
}

uint32_t gm_confirm(const unsigned char *mode, uint32_t bytes, uint32_t layout) {
    assert(layout == PP_UNICODE && bytes == MODE_BYTES);
    return mode[72] == 0x36;
}

uint32_t pc_build(unsigned char *mode, uint32_t bytes, const struct pc_source *source) {
    assert(source == &settings && bytes == PM_SCRATCH_BYTES && local_block == mode);
    assert(read_u16(mode + 36) == PUBLIC_BYTES - 64);
    assert(read_u16(mode + 38) == PRIVATE_BYTES);
    assert(!strcmp((const char *)mode, "Lab") && !strcmp((const char *)mode + 70, "A4"));
    unsigned char *extension = mode + MODE_BYTES - 64;
    put_u16(extension + 4, PC_IMAGE_BYTES);
    extension[PC_IMAGE_BYTES - 1] = 0x5a;
    return 1;
}

static int32_t defaults(void *context, const uint16_t *device, unsigned char *out,
                        uint32_t capacity) {
    assert(context == fallback && device == expected_device);
    if (!out) {
        assert(!capacity);
        ++queries;
        return MODE_BYTES;
    }
    assert(capacity == MODE_BYTES);
    ++fills;
    if (fail_defaults)
        return -1;
    memcpy(out, fallback, capacity);
    return 1;
}

static uint32_t begin(void *context) {
    assert(context == fallback);
    ++begins;
    return !fail_begin;
}

static void end(void *context) {
    assert(context == fallback && !local_block);
    ++ends;
}

static void check_output(const unsigned char *mode) {
    assert(mode == output_block && mode && !local_block);
    assert(read_u16(mode + 68) == PUBLIC_BYTES);
    assert(read_u16(mode + 70) == PRIVATE_BYTES + PC_IMAGE_BYTES);
    assert(read_u16(mode + PUBLIC_BYTES + 0x174) == PRIVATE_BYTES);
    assert(mode[MODE_BYTES + PC_IMAGE_BYTES - 1] == 0x5a);
}

int main(void) {
    const uint16_t device[] = {'L', 'a', 'b', 0};
    const struct pm_win32_printer printer = {fallback, &settings, defaults, begin, end};
    fallback[0] = 'L';
    fallback[2] = 'a';
    fallback[4] = 'b';
    fallback[102] = 'A';
    fallback[104] = '4';
    put_u16(fallback + 64, 0x400);
    put_u16(fallback + 68, PUBLIC_BYTES);
    put_u16(fallback + 70, PRIVATE_BYTES);
    fallback[72] = 0x36;

    unsigned char supplied[MODE_BYTES];
    memcpy(supplied, fallback, sizeof(supplied));
    supplied[62] = 'x';
    supplied[164] = 'y';
    struct pm_create_dc create = {NULL, device, supplied, 1};
    unsigned char marker;
    unsigned char *out = &marker;
    const uint32_t create_bytes = sizeof(create);
    assert(pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes, &create, &out));
    assert(!supplied[62] && !supplied[164] && !queries && !fills);
    check_output(out);

    unsigned char *same_output = out;
    assert(!pm_win32_document_event(NULL, PM_CREATE_DC_POST, sizeof(out) - 1, &out, NULL));
    assert(out == same_output && output_block == same_output && !releases);
    fail_free = 1;
    assert(pm_win32_document_event(NULL, PM_CREATE_DC_POST, sizeof(out), &out, NULL));
    assert(out == same_output && output_block == same_output && releases == 1);
    fail_free = 0;
    assert(pm_win32_document_event(NULL, PM_CREATE_DC_POST, sizeof(out), &out, NULL));
    assert(out == same_output && !output_block && releases == 2);

    out = &marker;
    create.reserved = device;
    assert(!pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes, &create, &out));
    assert(out == &marker && begins == 1 && !queries);

    /* A short Create record follows the original default path without reading
       any record members, including the reserved flag or device pointer. */
    assert(pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes - 1, &create, &out));
    check_output(out);
    assert(pm_win32_document_event(NULL, PM_RESET_DC_POST, sizeof(out), &out, NULL));
    assert(queries == 1 && fills == 1 && releases == 3);

    create.reserved = NULL;
    create.mode = NULL;
    expected_device = device;
    assert(pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes, &create, &out));
    check_output(out);
    assert(pm_win32_document_event(NULL, PM_CREATE_DC_POST, sizeof(out), &out, NULL));

    unsigned char *mode = supplied;
    expected_device = NULL;
    assert(pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    check_output(out);
    assert(pm_win32_document_event(NULL, PM_RESET_DC_POST, sizeof(out), &out, NULL));

    mode = (unsigned char *)(uintptr_t)2;
    out = &marker;
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    assert(!pm_win32_document_event(NULL, PM_RESET_DC_POST, sizeof(mode), &mode, NULL));
    assert(pm_win32_document_event(NULL, PM_RESET_DC_POST, 0, NULL, NULL));
    assert(!pm_win32_document_event(&printer, 5, 0, NULL, &out));
    assert(out == &marker && queries == 2 && fills == 2 && begins == 4 && ends == 4);

    mode = NULL;
    fail_defaults = 1;
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    fail_defaults = 0;
    fail_begin = 1;
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    fail_begin = 0;
    fail_local = 1;
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    fail_local = 0;
    fail_heap = 1;
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode), &mode, &out));
    assert(!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(mode) - 1, &mode, &out));
    assert(!pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes, NULL, &out));
    assert(!pm_win32_document_event(&printer, PM_CREATE_DC_PRE, create_bytes, &create, NULL));
    assert(out == &marker && !local_block && !output_block);
    assert(queries == 6 && fills == 6 && begins == 7 && ends == 6);
    assert(conversions == 18 && releases == 5);
    puts("Win32 event routing, conversion, ownership and failure paths passed");
    return 0;
}
