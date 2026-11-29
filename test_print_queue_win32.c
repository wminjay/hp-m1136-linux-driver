/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_queue_win32.h"
#include "print_packaging_win32.h"
#include "print_ddi_internal.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct driver_info {
    uint32_t version;
    const uint16_t *name, *environment, *driver, *data, *configuration;
};

struct printer_info {
    const uint16_t *server, *name, *share, *port, *driver, *comment, *location;
    const unsigned char *devmode;
    const uint16_t *separator, *processor, *type, *parameters;
    const void *security;
    uint32_t attributes, priority, default_priority, start, end, status, jobs, ppm;
};

enum { MODE_BYTES = 1040 };
static unsigned char stored[MODE_BYTES];
static const char *file_contents;
static uint32_t file_bytes, cursor, last_error;
static unsigned allocations, queries, opens, closes, overrides;
static int printer, file_handle, heap;
static int relative, short_read, torn_file, bad_pointer, grows, stored_enabled, bad_data_type;
static const char driver_path[] = "C:\\lab\\m1136.dll";
static const char data_path[] = "C:\\lab\\hpm1130sd.sdd";
static const char model_name[] = "HP LaserJet Professional M1136 MFP";

const struct pd_services *pd_default_services(void) { return NULL; }

void *GetProcessHeap(void) { return &heap; }

void *HeapAlloc(void *handle, uint32_t flags, size_t bytes) {
    assert(handle == &heap && bytes && (flags == 0 || flags == 8));
    void *allocation = flags ? calloc(1, bytes) : malloc(bytes);
    assert(allocation);
    ++allocations;
    return allocation;
}

int HeapFree(void *handle, uint32_t flags, void *pointer) {
    assert(handle == &heap && !flags && pointer && allocations);
    --allocations;
    free(pointer);
    return 1;
}

void *LocalAlloc(uint32_t flags, size_t bytes) {
    assert(flags == 0x40);
    return HeapAlloc(&heap, 8, bytes);
}

void *LocalFree(void *pointer) {
    assert(HeapFree(&heap, 0, pointer));
    return NULL;
}

uint32_t GetLastError(void) { return last_error; }

static uint16_t *copy_wide(unsigned char *bytes, const char *text) {
    uint16_t *wide = (void *)bytes;
    for (size_t i = 0; i <= strlen(text); ++i)
        wide[i] = (unsigned char)text[i];
    return wide;
}

int GetPrinterDriverW(void *handle, const uint16_t *environment, uint32_t level,
                      unsigned char *data, uint32_t capacity, uint32_t *needed) {
    assert(handle == &printer && !environment && level == 2);
    ++queries;
    *needed = sizeof(struct driver_info) + 320;
    if (grows && !capacity)
        *needed -= 16;
    if (capacity < *needed) {
        last_error = 122;
        return 0;
    }
    struct driver_info *driver = (void *)data;
    unsigned char *text = data + sizeof(*driver);
    *driver = (struct driver_info){
        .version = 3, .name = copy_wide(text, model_name),
        .driver = copy_wide(text + 128, driver_path),
        .data = bad_pointer ? (const uint16_t *)(uintptr_t)2 :
                copy_wide(text + 208, relative ? "hpm1130sd.sdd" : data_path),
    };
    return 1;
}

int GetPrinterW(void *handle, uint32_t level, unsigned char *data,
                uint32_t capacity, uint32_t *needed) {
    assert(handle == &printer && level == 2);
    ++queries;
    *needed = sizeof(struct printer_info) + 128 + (stored_enabled ? sizeof(stored) : 0);
    if (capacity < *needed) {
        last_error = 122;
        return 0;
    }
    struct printer_info *info = (void *)data;
    unsigned char *text = data + sizeof(*info);
    *info = (struct printer_info){
        .name = copy_wide(text, "Laboratory queue"),
        .devmode = stored_enabled ? text + 128 : NULL,
    };
    if (stored_enabled)
        memcpy(text + 128, stored, sizeof(stored));
    return 1;
}

uint32_t GetPrinterDataA(void *handle, const char *name, uint32_t *type,
                         unsigned char *out, uint32_t capacity, uint32_t *needed) {
    assert(handle == &printer && capacity == 4);
    ++overrides;
    if (strcmp(name, "CourierDark"))
        return 2;
    *type = bad_data_type ? 1 : 4;
    *needed = 4;
    uint32_t value = 1;
    memcpy(out, &value, 4);
    return 0;
}

void *CreateFileW(const uint16_t *path, uint32_t access, uint32_t share,
                  void *security, uint32_t disposition, uint32_t attributes, void *template) {
    assert(access == 0x80000000 && share == 1 && !security && disposition == 3 &&
           attributes == 0x80 && !template);
    for (size_t i = 0; i < sizeof(data_path); ++i)
        assert(path[i] == (unsigned char)data_path[i]);
    ++opens;
    cursor = 0;
    return &file_handle;
}

int GetFileSizeEx(void *handle, int64_t *size) {
    assert(handle == &file_handle);
    *size = file_bytes + short_read;
    return 1;
}

int ReadFile(void *handle, void *out, uint32_t request, uint32_t *count, void *overlapped) {
    assert(handle == &file_handle && !overlapped && request && cursor <= file_bytes);
    uint32_t available = file_bytes - cursor;
    *count = request < available ? request : available;
    if (*count > 53)
        *count = 53;
    memcpy(out, file_contents + cursor, *count);
    cursor += *count;
    if (!*count && torn_file)
        *count = 1;
    return 1;
}

int CloseHandle(void *handle) {
    assert(handle == &file_handle);
    ++closes;
    return 1;
}

struct os_version {
    uint32_t size, major, minor, build, platform;
    uint16_t service_pack[128];
};

int GetVersionExW(struct os_version *version) {
    assert(version->size == sizeof(*version));
    version->major = 10;
    version->build = 19041;
    version->platform = 2;
    return 1;
}

int GetLocaleInfoW(uint32_t locale, uint32_t field, uint16_t *out, int words) {
    assert(locale == 0x400 && words == 2);
    assert(field == 0x20000005 || field == 0x2000000d);
    out[0] = field == 0x20000005 ? 86 : 0;
    out[1] = 0;
    return 2;
}

uint32_t GetCurrentProcessId(void) { return 1136; }

int MultiByteToWideChar(uint32_t page, uint32_t flags, const char *source,
                        int size, uint16_t *target, int capacity) {
    assert(!page && !flags && size == -1);
    size_t bytes = strlen(source) + 1;
    if (bytes > (size_t)capacity)
        return 0;
    for (size_t i = 0; i < bytes; ++i)
        target[i] = (unsigned char)source[i];
    return (int)bytes;
}

int WideCharToMultiByte(uint32_t page, uint32_t flags, const uint16_t *source,
                        int size, char *target, int capacity, const char *substitute,
                        int *used) {
    assert(!page && !flags && size == -1 && !substitute && !used);
    for (int i = 0; i < capacity; ++i) {
        assert(source[i] < 128);
        target[i] = (char)source[i];
        if (!source[i])
            return i + 1;
    }
    return 0;
}

static uint32_t word(const unsigned char *p) { return p[0] | (uint32_t)p[1] << 8; }

static void write_word(unsigned char *p, uint32_t value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}

static void verify_event(unsigned char *input, int expect_dark, int reset) {
    struct pm_create_dc create = {.mode = input};
    unsigned char *packed = NULL;
    assert(DrvDocumentEvent(&printer, NULL, reset ? PM_RESET_DC_PRE : PM_CREATE_DC_PRE,
                            reset ? sizeof(input) : sizeof(create),
                            reset ? (void *)&input : (void *)&create, 0, &packed));
    assert(packed && allocations == 1 && opens == closes);
    assert(word(packed + 68) == 220 && word(packed + 70) == 820 + PC_IMAGE_BYTES);
    assert(!!(packed[220 + 0xa2] & 0x40) == expect_dark);
    struct pd_config pdev;
    assert(pd_parse_devmode(packed, 1040 + PC_IMAGE_BYTES, 0, &pdev));
    assert(pdev.caps.ulLogPixelsX == 600 && pdev.caps.ulLogPixelsY == 600);
    assert(pdev.caps.ulHorzSize && pdev.caps.ulVertSize);
    unsigned before = queries;
    assert(DrvDocumentEvent(NULL, NULL, reset ? PM_RESET_DC_POST : PM_CREATE_DC_POST,
                            sizeof(packed), &packed, 0, NULL));
    assert(queries == before && allocations == 0);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *sdd = fopen(argv[1], "rb");
    assert(sdd && fseek(sdd, 0, SEEK_END) == 0);
    long length = ftell(sdd);
    assert(length > 0 && length < 1024 * 1024);
    rewind(sdd);
    char *bytes = malloc((size_t)length);
    assert(bytes && fread(bytes, 1, (size_t)length, sdd) == (size_t)length);
    assert(!fclose(sdd));
    file_contents = bytes;
    file_bytes = (uint32_t)length;
    static const uint16_t print_name[] = {'Q', 0};
    assert(DrvPrinterEvent(print_name, 3, 0, 0));
    assert(!DrvPrinterEvent(print_name + 1, 3, 0, 0));
    assert(!DrvPrinterEvent(NULL, 3, 0, 0));

    assert(DrvDocumentProperties(NULL, NULL, NULL, NULL, NULL, 0) == -1);
    assert(DrvDocumentProperties(NULL, &printer, NULL, NULL, NULL, 4) == -1);
    assert(!queries);
    grows = 1;
    relative = 1;
    assert(DrvDocumentProperties(NULL, &printer, NULL, NULL, NULL, 0) == MODE_BYTES);
    assert(queries == 5 && opens == 1 && opens == closes && overrides == 4);
    assert(!allocations);
    assert(DrvDocumentProperties(NULL, &printer, NULL, stored, NULL, 2) == 1);
    assert(gm_confirm(stored, sizeof(stored), PP_UNICODE));
    assert(word(stored + 78) == 9);
    unsigned char merged[MODE_BYTES];
    unsigned char public_input[92] = {0};
    write_word(public_input + 68, sizeof(public_input));
    write_word(public_input + 72, 0x503); /* Paper, orientation, copies, unsupported DPI. */
    write_word(public_input + 76, 2);
    write_word(public_input + 78, 1);
    write_word(public_input + 86, 3);
    write_word(public_input + 90, 1200);
    assert(DrvDocumentProperties(NULL, &printer, NULL, merged, public_input, 10) == 1);
    assert(gm_confirm(merged, sizeof(merged), PP_UNICODE));
    assert(word(merged + 76) == 2 && word(merged + 78) == 1);
    assert(word(merged + 80) == 2794 && word(merged + 82) == 2159);
    assert(word(merged + 86) == 3 && word(merged + 90) == 600);

    write_word(merged + 72, 0x101);
    write_word(merged + 76, 9);
    write_word(merged + 86, 1000);
    assert(DrvDocumentProperties(NULL, &printer, NULL, merged, merged, 10) == 1);
    assert(word(merged + 76) == 1 && word(merged + 86) == 1);
    assert(word(merged + 78) == 9 && gm_confirm(merged, sizeof(merged), PP_UNICODE));

    write_word(public_input + 68, 84);
    memset(merged, 0xab, sizeof(merged));
    assert(DrvDocumentProperties(NULL, &printer, NULL, merged, public_input, 10) == -1);
    for (unsigned i = 0; i < sizeof(merged); ++i)
        assert(merged[i] == 0xab);
    assert(!allocations);
    verify_event(NULL, 1, 0);
    verify_event(stored, 1, 1);
    relative = 0;
    bad_data_type = 1;
    verify_event(NULL, 0, 0);

    /* A signed queue default survives a fresh call, with no retained handle. */
    stored_enabled = 1;
    stored[76] = 2;
    unsigned char mode[MODE_BYTES];
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == 1);
    assert(!memcmp(stored, mode, sizeof(mode)));
    stored[220 + 0x170] ^= 1;
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == 1);
    assert(mode[76] == 1 && gm_confirm(mode, sizeof(mode), PP_UNICODE));

    short_read = 1;
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == -1);
    short_read = 0;
    torn_file = 1;
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == -1);
    torn_file = 0;
    bad_pointer = 1;
    unsigned last_open = opens;
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == -1);
    assert(opens == last_open);
    assert(!allocations && opens == closes);
    free(bytes);
    printf("Win32 queue model passed (%u metadata calls, %u closed files, %u queue value reads)\n",
           queries, closes, overrides);
    return 0;
}
