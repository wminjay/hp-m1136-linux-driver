/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_queue_win32.h"
#include "print_packaging_win32.h"
#include "print_ddi_internal.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef TEST_PRINT_SHEETS
#include "print_document_ui_win32.h"
#endif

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
static unsigned printer_opens, printer_closes;
static int printer, file_handle, heap;
static int fail_mode_allocation;
static int relative, short_read, torn_file, bad_pointer, grows, stored_enabled, bad_data_type;
static const char driver_path[] = "C:\\lab\\m1136.dll";
static const char data_path[] = "C:\\lab\\hpm1130sd.sdd";
static const char model_name[] = "HP LaserJet Professional M1136 MFP";

const struct pd_services *pd_default_services(void) { return NULL; }

void *GetProcessHeap(void) { return &heap; }

void *HeapAlloc(void *handle, uint32_t flags, size_t bytes) {
    assert(handle == &heap && bytes && (flags == 0 || flags == 8));
    if (fail_mode_allocation && bytes == MODE_BYTES) return NULL;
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
void SetLastError(uint32_t error) { last_error = error; }

static const uint16_t convert_queue[] = {'Q', 0x4e2d, 0};

int OpenPrinterW(const uint16_t *name, void **handle, void *defaults) {
    assert(name && handle && !defaults);
    if (name[0] != convert_queue[0]) {
        last_error = 5;
        return 0;
    }
    assert(name[1] == convert_queue[1] && !name[2]);
    *handle = &printer;
    printer_opens++;
    return 1;
}

int ClosePrinter(void *handle) {
    assert(handle == &printer);
    printer_closes++;
    last_error = 56;
    return 1;
}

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

static int label_is(const uint16_t *label, const char *text, uint32_t capacity) {
    uint32_t i = 0;
    while (i < capacity && text[i] && label[i] == (unsigned char)text[i]) i++;
    if (i == capacity || text[i]) return 0;
    for (; i < capacity; i++)
        if (label[i]) return 0;
    return 1;
}

static void check_conversion(void) {
    unsigned char base[MODE_BYTES], output[MODE_BYTES + 1], input[MODE_BYTES];
    int32_t needed = 0;
    assert(!DrvConvertDevMode(convert_queue, NULL, NULL, &needed, 4));
    assert(last_error == 122 && needed == MODE_BYTES && printer_opens == printer_closes);
    assert(DrvDocumentProperties(NULL, &printer, NULL, base, NULL, 2) == 1);
    memset(output, 0x5a, sizeof(output));
    needed = sizeof(output);
    assert(DrvConvertDevMode(convert_queue, NULL, output, &needed, 4));
    assert(needed == MODE_BYTES && output[MODE_BYTES] == 0x5a && !memcmp(base, output, MODE_BYTES));

    unsigned char legacy[166] = {0};
    write_word(legacy + 64, 0x320);
    write_word(legacy + 66, 0x400);
    write_word(legacy + 68, sizeof(legacy));
    write_word(legacy + 72, 0x102);
    write_word(legacy + 78, 1);
    write_word(legacy + 86, 4);
    assert(DrvConvertDevMode(convert_queue, legacy, output, &needed, 1));
    assert(word(output + 68) == 220 && word(output + 78) == 1 && word(output + 86) == 4);
    assert(word(output + 80) == 2794 && word(output + 82) == 2159);
    assert(gm_confirm(output, MODE_BYTES, PP_UNICODE));
    memset(output, 0xbb, MODE_BYTES);
    assert(DrvConvertDevMode(convert_queue, legacy, output, &needed, 2));
    assert(word(output + 64) == word(base + 64) && word(output + 78) == 1);

    memcpy(input, base, MODE_BYTES);
    input[220 + 0x180] ^= 0x0c;
    input[220 + 0x138] ^= 0x55;
    assert(gm_sign(input, MODE_BYTES, PP_UNICODE));
    assert(DrvConvertDevMode(convert_queue, input, output, &needed, 1));
    assert((output[220 + 0x180] & 0x0c) == (input[220 + 0x180] & 0x0c));
    assert(output[220 + 0x138] == base[220 + 0x138] && gm_confirm(output, MODE_BYTES, PP_UNICODE));
    assert(DrvConvertDevMode(convert_queue, input, input, &needed, 1));
    assert(!memcmp(input, output, MODE_BYTES));
    input[220 + 0x170] ^= 1;
    assert(DrvConvertDevMode(convert_queue, input, output, &needed, 1));
    assert((output[220 + 0x180] & 0x0c) == (base[220 + 0x180] & 0x0c));

    needed = 75;
    memset(output, 0x5a, sizeof(output));
    assert(!DrvConvertDevMode(convert_queue, NULL, output, &needed, 4));
    assert(last_error == 122 && needed == MODE_BYTES);
    for (size_t i = 0; i < sizeof(output); i++) assert(output[i] == 0x5a);
    assert(!DrvConvertDevMode(convert_queue, legacy, output, &needed, 1) && last_error == 87);
    memcpy(output, base, MODE_BYTES);
    write_word(output + 66, 0x500);
    assert(!DrvConvertDevMode(convert_queue, legacy, output, &needed, 1) && last_error == 50);
    assert(word(output + 66) == 0x500);
    memcpy(output, base, MODE_BYTES);
    write_word(legacy + 68, 76);
    assert(!DrvConvertDevMode(convert_queue, legacy, output, &needed, 1) && last_error == 87);
    assert(!memcmp(output, base, MODE_BYTES));

    fail_mode_allocation = 1;
    assert(!DrvConvertDevMode(convert_queue, NULL, output, &needed, 4) && last_error == 8);
    fail_mode_allocation = 0;
    assert(!memcmp(output, base, MODE_BYTES));
    assert(!DrvConvertDevMode(convert_queue + 2, NULL, output, &needed, 4) && last_error == 87);
    const uint16_t other[] = {'X', 0};
    assert(!DrvConvertDevMode(other, NULL, output, &needed, 4) && last_error == 5);
    assert(!DrvConvertDevMode(convert_queue, NULL, output, &needed, 3) && last_error == 87);
    assert(!DrvConvertDevMode(convert_queue, NULL, output, NULL, 4) && last_error == 87);
    short_read = 1;
    assert(!DrvConvertDevMode(convert_queue, NULL, output, &needed, 4) && last_error == 13);
    short_read = 0;
    memcpy(stored, base, MODE_BYTES);
    write_word(stored + 86, 6);
    assert(gm_sign(stored, MODE_BYTES, PP_UNICODE));
    assert(DrvConvertDevMode(convert_queue, NULL, output, &needed, 4));
    assert(!memcmp(output, stored, MODE_BYTES));
    assert(printer_opens == printer_closes && !allocations && opens == closes);
    puts("18 DrvConvertDevMode size, copy, migration and error cases passed");
}

static void check_capabilities(void) {
    struct {int32_t width, height;} sizes[18];
    uint16_t papers[18], labels[18][64], bins[5], bin_labels[5][24], media_names[12][64];
    uint32_t media[12], resolutions[2], nup = 0;
    unsigned char mode[MODE_BYTES];
    assert(DrvDocumentProperties(NULL, &printer, NULL, mode, NULL, 2) == 1);
    uint32_t fields = word(mode + 72) | word(mode + 74) << 16;
    assert(DrvDeviceCapabilities(NULL, NULL, 2, NULL, NULL) == UINT32_MAX);
    assert(DrvDeviceCapabilities(&printer, NULL, 1, NULL, NULL) == fields);
    assert(DrvDeviceCapabilities(&printer, NULL, 8, NULL, NULL) == 220);
    assert(DrvDeviceCapabilities(&printer, NULL, 9, NULL, NULL) == 0x334);
    assert(DrvDeviceCapabilities(&printer, NULL, 10, NULL, NULL) == 0x401);
    assert(DrvDeviceCapabilities(&printer, NULL, 11, NULL, NULL) == 0x600);
    assert(DrvDeviceCapabilities(&printer, NULL, 18, NULL, NULL) == 999);
    assert(DrvDeviceCapabilities(&printer, NULL, 17, NULL, NULL) == 270);
    mode[220 + 0x180] |= 2;
    assert(gm_sign(mode, MODE_BYTES, PP_UNICODE));
    assert(DrvDeviceCapabilities(&printer, NULL, 17, NULL, mode) == 90);
    assert(DrvDeviceCapabilities(&printer, NULL, 22, NULL, NULL) == 1);
    const uint16_t no_support[] = {7, 32};
    for (size_t i = 0; i < sizeof(no_support) / sizeof(*no_support); i++)
        assert(!DrvDeviceCapabilities(&printer, NULL, no_support[i], NULL, NULL));
    assert(DrvDeviceCapabilities(&printer, NULL, 33, &nup, NULL) == 1 && nup == 1);
    assert(DrvDeviceCapabilities(&printer, NULL, 2, NULL, NULL) == 18);
    assert(DrvDeviceCapabilities(&printer, NULL, 2, papers, NULL) == 18);
    assert(DrvDeviceCapabilities(&printer, NULL, 3, sizes, NULL) == 18);
    assert(DrvDeviceCapabilities(&printer, NULL, 16, labels, NULL) == 18);
    assert(papers[0] == 1 && sizes[0].width == 2159 && sizes[0].height == 2794);
    assert(label_is(labels[0], "Letter", 64));
    assert(papers[2] == 9 && sizes[2].width == 2100 && sizes[2].height == 2970);
    assert(label_is(labels[2], "A4", 64));
    assert(papers[13] == 20 && sizes[13].width == 1046 && sizes[13].height == 2413);
    uint32_t bin_count = DrvDeviceCapabilities(&printer, NULL, 6, NULL, NULL);
    assert((bin_count == 2 || bin_count == 5) &&
           DrvDeviceCapabilities(&printer, NULL, 6, bins, NULL) == bin_count &&
           DrvDeviceCapabilities(&printer, NULL, 12, bin_labels, NULL) == bin_count);
    assert(bins[0] == 7 && bins[1] == 4 && label_is(bin_labels[0], "Auto Select", 24) &&
           label_is(bin_labels[1], "Manual Feed", 24));
    uint32_t media_count = DrvDeviceCapabilities(&printer, NULL, 35, NULL, NULL);
    assert((media_count == 1 || media_count == 12) &&
           DrvDeviceCapabilities(&printer, NULL, 35, media, NULL) == media_count &&
           DrvDeviceCapabilities(&printer, NULL, 34, media_names, NULL) == media_count);
    assert(media[0] == 1 && label_is(media_names[0], "Plain Paper", 64));
    assert(DrvDeviceCapabilities(&printer, NULL, 13, resolutions, NULL) == 1);
    assert(resolutions[0] == 600 && resolutions[1] == 600);
    assert(DrvDeviceCapabilities(&printer, NULL, 0xffff, NULL, NULL) == UINT32_MAX);

    /* The name list is published as a unit even when the last label fails. */
    static const char missing_last[] = "[DefaultPrinter]\nPapers=1,9\nFields=1,2\n"
                                      "Resolution=600\n[PaperName]\n1=Letter\n";
    const char *saved_contents = file_contents;
    uint32_t saved_bytes = file_bytes;
    file_contents = missing_last;
    file_bytes = sizeof(missing_last) - 1;
    memset(labels, 0x45, sizeof(labels));
    assert(DrvDeviceCapabilities(&printer, NULL, 16, labels, NULL) == UINT32_MAX);
    for (size_t i = 0; i < sizeof(labels); i++)
        assert(((const unsigned char *)labels)[i] == 0x45);
    file_contents = saved_contents;
    file_bytes = saved_bytes;
    assert(!allocations && opens == closes);
}

static void compare_original_capabilities(const char *path) {
    FILE *file = fopen(path, "rb");
    assert(file);
    unsigned char expected[2304], actual[2304];
    for (size_t i = 0; i < 6; i++) {
        uint32_t header[3];
        assert(fread(header, sizeof(header), 1, file) == 1);
        assert(header[0] <= UINT16_MAX && header[2] <= sizeof(expected));
        assert(fread(expected, 1, header[2], file) == header[2]);
        assert(DrvDeviceCapabilities(&printer, NULL, (uint16_t)header[0], NULL, NULL) == header[1]);
        assert(DrvDeviceCapabilities(&printer, NULL, (uint16_t)header[0], actual, NULL) == header[1]);
        if (memcmp(expected, actual, header[2]))
            fprintf(stderr, "Original capability %u payload differs\n", header[0]);
        assert(!memcmp(expected, actual, header[2]));
    }
    assert(fgetc(file) == EOF && feof(file) && !fclose(file));
    assert(!allocations && opens == closes);
    puts("Six Win32 list selectors matched the original GC payload");
}

#ifdef TEST_PRINT_SHEETS
static struct pui_page *sheet_page;
static int reject_page, messages;

int GetModuleHandleExW(uint32_t flags, const uint16_t *address, void **instance) {
    assert(flags == 6 && address && instance);
    *instance = (void *)(uintptr_t)1;
    return 1;
}

int MessageBoxW(void *window, const uint16_t *message, const uint16_t *title, uint32_t flags) {
    (void)window;
    assert(message && title && flags == 0x30);
    messages++;
    return 1;
}

static intptr_t PQ_CALL add_page(void *handle, uint32_t operation, intptr_t data, intptr_t extra) {
    assert(handle == (void *)(uintptr_t)2 && operation == 3 && extra);
    int32_t *added = (void *)extra;
    if (reject_page) {
        *added = -1;
        return 0;
    }
    sheet_page = (void *)data;
    assert(sheet_page && sheet_page->size == sizeof(*sheet_page));
    assert(sheet_page->instance && sheet_page->items && (sheet_page->count == 7 || sheet_page->count == 8));
    assert(sheet_page->pages == (void *)(uintptr_t)4);
    *added = 1;
    return 3;
}

static void check_sheets(void) {
    struct pui_document doc = {.size = sizeof(doc), .printer = &printer};
    assert(DrvDocumentPropertySheets(NULL, (intptr_t)&doc) == MODE_BYTES);
    assert(doc.output_bytes == MODE_BYTES);
    unsigned char mode[MODE_BYTES], original[MODE_BYTES];
    doc.output = mode;
    doc.mode = 2;
    doc.output_bytes = 0;
    assert(DrvDocumentPropertySheets(NULL, (intptr_t)&doc) == 1);
    assert(word(mode + 78) == 9 && gm_confirm(mode, sizeof(mode), PP_UNICODE));
    int media_supported = DrvDeviceCapabilities(&printer, NULL, 6, NULL, NULL) == 2;
    assert(((word(mode + 74) & 0x200) != 0) == media_supported);
    memcpy(original, mode, MODE_BYTES);
    doc.input = original;
    doc.mode = 10;
    original[220 + 0x180] |= 8;
    assert(gm_sign(original, MODE_BYTES, PP_UNICODE));
    assert(DrvDocumentPropertySheets(NULL, (intptr_t)&doc) == 1 && (mode[220 + 0x180] & 8));
    if (media_supported) {
        write_word(original + 72, word(original + 72) & ~0x8000u);
        write_word(original + 74, word(original + 74) & ~0x0200u);
        assert(gm_sign(original, MODE_BYTES, PP_UNICODE));
        memcpy(stored, original, MODE_BYTES);
        assert(DrvDocumentPropertySheets(NULL, (intptr_t)&doc) == 1 && !(word(mode + 74) & 0x200));
    }

    struct pui_info info = {.size = sizeof(info), .version = 0x100, .flags = 1,
        .sheet = (void *)(uintptr_t)2, .compose = add_page};
    struct pui_header header = {.size = sizeof(header)};
    info.reason = 1;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&header) == 1);
    assert(header.title && (header.flags & 2));
    doc.mode = 14;
    info.reason = 0;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&doc) == 1);
    assert(info.data && allocations == 1 && sheet_page->flags == 1);
    struct pui_option *items = sheet_page->items;
    assert(items[0].type->count == 18 && items[0].selected.index == 2);
    assert(items[1].type->count >= 2 && items[1].selected.index == 0);
    assert(items[2].type->kind == 2 && items[2].type->choices[1].parameter == 999);
    assert(items[3].selected.index == 1);
    assert(items[4].type->count == 2 && items[4].selected.index == 0);
    assert(items[5].type->count == 2 && items[5].selected.index == 1);
    assert(items[6].type->count == 2 && items[6].selected.index == 0);
    assert(sheet_page->count == 7 + media_supported);
    if (media_supported) {
        assert(items[7].type->count == 12 && !items[7].selected.index);
        assert(label_is(items[7].type->choices[3].name, "Heavy (111-130 g/m2)", 64));
        items[7].selected.index = 3;
    }

    memset(mode, 0x5a, MODE_BYTES);
    items[0].selected.index = 0; /* Letter */
    items[1].selected.index = 1; /* Manual feed */
    items[2].selected.index = 0;
    items[3].selected.index = 1;
    items[4].selected.index = 1;
    items[5].selected.index = 0;
    items[6].selected.index = 1;
    struct pui_callback event = {.size = sizeof(event), .reason = 6,
        .items = items, .count = sheet_page->count, .data = sheet_page->data};
    assert(sheet_page->callback(&event) == 3 && messages == 1 && mode[0] == 0x5a);
    items[2].selected.index = 7;
    assert(sheet_page->callback(&event) == 4 && event.result == 1 && mode[0] == 0x5a);
    struct pui_result result = {.size = sizeof(result), .page = (void *)(uintptr_t)9, .result = 1};
    info.reason = 3;
    assert(!DrvDocumentPropertySheets(&info, (intptr_t)&result) && mode[0] == 0x5a);
    result.page = (void *)(uintptr_t)3;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&result) == 1 && info.result == 1);
    assert(word(mode + 76) == 2 && word(mode + 78) == 1 &&
        word(mode + 80) == 2794 && word(mode + 82) == 2159);
    assert(word(mode + 86) == 7 && word(mode + 88) == 4 && (mode[220 + 0x180] & 12) == 8);
    assert((word(mode + 72) & 0x8000) && word(mode + 100) == 1);
    if (media_supported) assert(word(mode + 196) == 262 && !word(mode + 198));
    assert(gm_confirm(mode, sizeof(mode), PP_UNICODE));
    unsigned char merged[MODE_BYTES];
    assert(DrvDocumentProperties(NULL, &printer, NULL, merged, mode, 10) == 1);
    assert((merged[220 + 0x180] & 12) == 8 && word(merged + 100) == 1 &&
        gm_confirm(merged, sizeof(merged), PP_UNICODE));
    merged[220 + 0x170] ^= 1;
    assert(DrvDocumentProperties(NULL, &printer, NULL, merged, merged, 10) == 1);
    assert((merged[220 + 0x180] & 4) && gm_confirm(merged, sizeof(merged), PP_UNICODE));
    struct pm_create_dc create = {.mode = mode};
    unsigned char *packed = NULL;
    assert(DrvDocumentEvent(&printer, NULL, PM_CREATE_DC_PRE, sizeof(create), &create, 0, &packed));
    struct pd_config config;
    assert(packed && pd_parse_devmode(packed, 220 + 820 + PC_IMAGE_BYTES, 0, &config));
    assert(config.copies == 7 && word(packed + 78) == 1 && word(packed + 88) == 4);
    assert(word(packed + 76) == 2 && config.width > config.height);
    assert((word(packed + 72) & 0x8000) && word(packed + 100) == 1);
    if (media_supported) assert(word(packed + 196) == 262 && !word(packed + 198));
    assert((packed[220 + 0x180] & 12) == 8);
    assert(DrvDocumentEvent(NULL, NULL, PM_CREATE_DC_POST, sizeof(packed), &packed, 0, NULL));
    info.reason = 2;
    assert(DrvDocumentPropertySheets(&info, 0) == 1 && !info.data && !allocations);

    memset(mode, 0x5a, MODE_BYTES);
    doc.mode = 6;
    info.reason = 0;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&doc) == 1);
    event.items = sheet_page->items;
    event.data = sheet_page->data;
    assert(sheet_page->callback(&event) == 4);
    result.result = 0;
    info.reason = 3;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&result) == 1 && !info.result);
    for (size_t i = 0; i < MODE_BYTES; i++) assert(mode[i] == 0x5a);
    info.reason = 2;
    assert(DrvDocumentPropertySheets(&info, 1) == 1 && !allocations);

    doc.mode = 0x26;
    info.reason = 0;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&doc) == 1 && !sheet_page->flags);
    for (unsigned i = 0; i < sheet_page->count; i++) assert(sheet_page->items[i].flags & 0x20);
    event.items = sheet_page->items;
    event.data = sheet_page->data;
    assert(sheet_page->callback(&event) == 4);
    result.result = 1;
    info.reason = 3;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&result) == 1 && mode[0] == 0x5a);
    info.reason = 2;
    assert(DrvDocumentPropertySheets(&info, 1) == 1 && !allocations);

    reject_page = 1;
    info.reason = 0;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&doc) == -1 && !info.data && !allocations);
    reject_page = 0;
    doc.mode = 0x40000006;
    assert(DrvDocumentPropertySheets(&info, (intptr_t)&doc) == -1 && !info.data && !allocations);
    puts("Document sheets exercised direct calls, apply, cancel, read-only and retirement");
}
#endif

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
    assert(argc == 2 || argc == 3);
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
    bad_pointer = 0;
    check_capabilities();
    check_conversion();
#ifdef TEST_PRINT_SHEETS
    check_sheets();
#endif
    if (argc == 3) compare_original_capabilities(argv[2]);
    free(bytes);
    printf("Win32 queue model passed (%u metadata calls, %u closed files, %u queue value reads)\n",
           queries, closes, overrides);
    return 0;
}
