/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_queue_win32.h"
#include "print_packaging_win32.h"
#include "print_sdd.h"
#include <limits.h>

#if defined(_WIN32)
#define PQ_IMPORT __declspec(dllimport)
#else
#define PQ_IMPORT
#endif

struct pq_driver_info_2 {
    uint32_t version;
    const uint16_t *name, *environment, *driver, *data, *configuration;
};

struct pq_printer_info_2 {
    const uint16_t *server, *name, *share, *port, *driver, *comment, *location;
    const unsigned char *devmode;
    const uint16_t *separator, *processor, *type, *parameters;
    const void *security;
    uint32_t attributes, priority, default_priority, start, end, status, jobs, ppm;
};

struct pq_os_version {
    uint32_t size, major, minor, build, platform;
    uint16_t service_pack[128];
};

_Static_assert(sizeof(struct pq_driver_info_2) == 6 * sizeof(void *), "DRIVER_INFO_2W ABI");
_Static_assert(offsetof(struct pq_driver_info_2, data) == 4 * sizeof(void *), "pDataFile offset");
_Static_assert(sizeof(struct pq_printer_info_2) == (sizeof(void *) == 8 ? 136 : 84), "PRINTER_INFO_2W ABI");
_Static_assert(offsetof(struct pq_printer_info_2, devmode) == 7 * sizeof(void *), "pDevMode offset");
_Static_assert(sizeof(struct pq_os_version) == 276, "OSVERSIONINFOW ABI");

PQ_IMPORT int PQ_CALL GetPrinterDriverW(void *, const uint16_t *, uint32_t,
                                        unsigned char *, uint32_t, uint32_t *);
PQ_IMPORT int PQ_CALL GetPrinterW(void *, uint32_t, unsigned char *, uint32_t, uint32_t *);
PQ_IMPORT uint32_t PQ_CALL GetPrinterDataA(void *, const char *, uint32_t *, unsigned char *,
                                           uint32_t, uint32_t *);
PQ_IMPORT void *PQ_CALL GetProcessHeap(void);
PQ_IMPORT void *PQ_CALL HeapAlloc(void *, uint32_t, size_t);
PQ_IMPORT int PQ_CALL HeapFree(void *, uint32_t, void *);
PQ_IMPORT void *PQ_CALL CreateFileW(const uint16_t *, uint32_t, uint32_t, void *, uint32_t,
                                    uint32_t, void *);
PQ_IMPORT int PQ_CALL GetFileSizeEx(void *, int64_t *);
PQ_IMPORT int PQ_CALL ReadFile(void *, void *, uint32_t, uint32_t *, void *);
PQ_IMPORT int PQ_CALL CloseHandle(void *);
PQ_IMPORT int PQ_CALL GetLocaleInfoW(uint32_t, uint32_t, uint16_t *, int);
PQ_IMPORT int PQ_CALL GetVersionExW(struct pq_os_version *);
PQ_IMPORT uint32_t PQ_CALL GetCurrentProcessId(void);
PQ_IMPORT uint32_t PQ_CALL GetLastError(void);
PQ_IMPORT void PQ_CALL SetLastError(uint32_t);
PQ_IMPORT int PQ_CALL OpenPrinterW(const uint16_t *, void **, void *);
PQ_IMPORT int PQ_CALL ClosePrinter(void *);

enum {
    PQ_INFO_LIMIT = 1024 * 1024, PQ_DATA_LIMIT = 1024 * 1024, PQ_PATH_MAX = 32768,
    PQ_ERROR_INSUFFICIENT_BUFFER = 122, PQ_REG_DWORD = 4,
    PQ_DM_OUT_BUFFER = 2, PQ_DM_IN_BUFFER = 8,
    PQ_FILE_SHARE_READ = 1, PQ_OPEN_EXISTING = 3, PQ_FILE_ATTRIBUTE_NORMAL = 0x80,
    PQ_LOCALE_USER_DEFAULT = 0x400, PQ_LOCALE_RETURN_NUMBER = 0x20000000,
    PQ_LOCALE_ICOUNTRY = 5, PQ_LOCALE_IMEASURE = 13
};

struct pq_buffer {
    unsigned char *data;
    uint32_t size;
};

struct pq_state {
    struct pq_buffer driver, printer, sdd;
    struct psdd_config config;
    const unsigned char *stored_mode;
    uint32_t stored_bytes;
    char queue_name[512], model_name[512];
};

static void discard(struct pq_buffer *buffer) {
    if (buffer->data)
        (void)HeapFree(GetProcessHeap(), 0, buffer->data);
}

static void close_queue(struct pq_state *queue) {
    discard(&queue->sdd);
    discard(&queue->printer);
    discard(&queue->driver);
}

static int read_info(void *handle, struct pq_buffer *out,
                     int (PQ_CALL *query)(void *, uint32_t, unsigned char *, uint32_t, uint32_t *),
                     uint32_t minimum) {
    uint32_t needed = 0;
    if (query(handle, 2, NULL, 0, &needed) || GetLastError() != PQ_ERROR_INSUFFICIENT_BUFFER)
        return 0;
    /* Queue metadata can change between the sizing call and the read. */
    for (unsigned attempt = 0; attempt < 3; ++attempt) {
        if (needed < minimum || needed > PQ_INFO_LIMIT)
            return 0;
        struct pq_buffer buffer = {HeapAlloc(GetProcessHeap(), 0, needed), needed};
        if (!buffer.data)
            return 0;
        if (query(handle, 2, buffer.data, buffer.size, &needed)) {
            if (needed < minimum || needed > buffer.size) {
                discard(&buffer);
                return 0;
            }
            buffer.size = needed;
            *out = buffer;
            return 1;
        }
        uint32_t error = GetLastError();
        discard(&buffer);
        if (error != PQ_ERROR_INSUFFICIENT_BUFFER || needed <= buffer.size)
            return 0;
    }
    return 0;
}

static int PQ_CALL driver_info(void *handle, uint32_t level, unsigned char *data,
                                 uint32_t capacity, uint32_t *needed) {
    return GetPrinterDriverW(handle, NULL, level, data, capacity, needed);
}

static uint32_t remaining(const struct pq_buffer *buffer, const void *pointer) {
    uintptr_t start = (uintptr_t)buffer->data, address = (uintptr_t)pointer;
    if (!pointer || address < start || address - start >= buffer->size)
        return 0;
    return buffer->size - (uint32_t)(address - start);
}

static uint32_t wide_length(const struct pq_buffer *buffer, const uint16_t *value) {
    uint32_t words = remaining(buffer, value) / sizeof(*value);
    if ((uintptr_t)value % _Alignof(uint16_t))
        return 0;
    for (uint32_t i = 0; i < words; ++i)
        if (!value[i])
            return i + 1;
    return 0;
}

static int separator(uint16_t c) {
    return c == '\\' || c == '/';
}

static int drive_path(const uint16_t *path, uint32_t words) {
    if (words >= 8 && path[0] == '\\' && path[1] == '\\' &&
        path[2] == '?' && path[3] == '\\') {
        path += 4;
        words -= 4;
    }
    if (words < 4)
        return 0;
    uint16_t drive = path[0];
    return ((drive >= 'a' && drive <= 'z') || (drive >= 'A' && drive <= 'Z')) &&
           path[1] == ':' && separator(path[2]);
}

static void *open_data_file(const struct pq_buffer *buffer, const struct pq_driver_info_2 *info) {
    const uint16_t *path = info->data;
    uint32_t words = wide_length(buffer, path);
    if (words < 2 || words > PQ_PATH_MAX)
        return NULL;
    uint16_t *joined = NULL;
    if (!drive_path(path, words)) {
        for (uint32_t i = 0; i + 1 < words; ++i)
            if (separator(path[i]) || path[i] == ':')
                return NULL;
        if (path[0] == '.' && (words == 2 || (words == 3 && path[1] == '.')))
            return NULL;
        uint32_t directory = wide_length(buffer, info->driver);
        if (!drive_path(info->driver, directory))
            return NULL;
        while (directory && !separator(info->driver[directory - 1]))
            --directory;
        if (directory > PQ_PATH_MAX - words)
            return NULL;
        joined = HeapAlloc(GetProcessHeap(), 0, (directory + words) * sizeof(*joined));
        if (!joined)
            return NULL;
        for (uint32_t i = 0; i < directory; ++i)
            joined[i] = info->driver[i];
        for (uint32_t i = 0; i < words; ++i)
            joined[directory + i] = path[i];
        path = joined;
    }
    void *file = CreateFileW(path, UINT32_C(0x80000000), PQ_FILE_SHARE_READ, NULL,
                             PQ_OPEN_EXISTING, PQ_FILE_ATTRIBUTE_NORMAL, NULL);
    if (joined)
        (void)HeapFree(GetProcessHeap(), 0, joined);
    return file == (void *)(intptr_t)-1 ? NULL : file;
}

static int load_sdd(struct pq_state *queue, const struct pq_driver_info_2 *info) {
    void *file = open_data_file(&queue->driver, info);
    if (!file)
        return 0;
    int64_t file_size = 0;
    int ok = 0;
    if (GetFileSizeEx(file, &file_size) && file_size > 0 && file_size <= PQ_DATA_LIMIT) {
        queue->sdd.size = (uint32_t)file_size;
        queue->sdd.data = HeapAlloc(GetProcessHeap(), 0, queue->sdd.size);
        if (queue->sdd.data) {
            uint32_t pos = 0;
            while (pos < queue->sdd.size) {
                uint32_t got = 0, left = queue->sdd.size - pos;
                if (!ReadFile(file, queue->sdd.data + pos, left, &got, NULL) ||
                    !got || got > left)
                    break;
                pos += got;
            }
            uint32_t extra = 0;
            unsigned char byte;
            ok = pos == queue->sdd.size &&
                 ReadFile(file, &byte, 1, &extra, NULL) && !extra;
        }
    }
    int closed = CloseHandle(file);
    return ok && closed;
}

static uint32_t name_ansi(const struct pq_buffer *buffer, const uint16_t *value,
                          char *out, uint32_t capacity) {
    uint32_t words = wide_length(buffer, value);
    if (words < 2)
        return 0;
    return pm_win32_text(NULL, 0, (const unsigned char *)value, words * sizeof(*value),
                          (unsigned char *)out, capacity);
}

static int32_t signed_word(uint32_t value) {
    return value <= INT32_MAX ? (int32_t)value :
           (int32_t)((int64_t)value - INT64_C(4294967296));
}

static int32_t locale(uint32_t field, int32_t fallback) {
    uint16_t value[2];
    if (GetLocaleInfoW(PQ_LOCALE_USER_DEFAULT, PQ_LOCALE_RETURN_NUMBER | field, value, 2) != 2)
        return fallback;
    return signed_word(value[0] | (uint32_t)value[1] << 16);
}

static void load_overrides(void *handle, struct dp_source *device) {
    static const char *const names[] = {"DuplexMode", "AutoDuplex", "ManualDuplex", "CourierDark"};
    int32_t *const outputs[] = {
        &device->duplex_mode, &device->auto_duplex, &device->manual_duplex, &device->courier_dark
    };
    for (unsigned i = 0; i < sizeof(names) / sizeof(*names); ++i) {
        uint32_t value, bytes = 0, type = 0;
        if (!GetPrinterDataA(handle, names[i], &type, (unsigned char *)&value,
                             sizeof(value), &bytes) && type == PQ_REG_DWORD && bytes == sizeof(value)) {
            *outputs[i] = signed_word(value);
            device->data_present |= UINT32_C(1) << i;
        }
    }
}

static void stored_default(struct pq_state *queue, const unsigned char *mode, uint32_t capacity) {
    if (remaining(&queue->printer, mode) < 72)
        return;
    uint32_t bytes = mode[68] + ((uint32_t)mode[69] << 8) +
                     mode[70] + ((uint32_t)mode[71] << 8);
    if (bytes == capacity && bytes <= remaining(&queue->printer, mode) &&
        gm_confirm(mode, bytes, PP_UNICODE)) {
        queue->stored_mode = mode;
        queue->stored_bytes = bytes;
    }
}

static int open_queue(void *handle, struct pq_state *queue) {
    if (!handle ||
        !read_info(handle, &queue->driver, driver_info, sizeof(struct pq_driver_info_2)) ||
        !read_info(handle, &queue->printer, GetPrinterW, sizeof(struct pq_printer_info_2)))
        return 0;
    const struct pq_driver_info_2 *driver = (const void *)queue->driver.data;
    const struct pq_printer_info_2 *printer = (const void *)queue->printer.data;
    if (!load_sdd(queue, driver))
        return 0;
    uint32_t queue_bytes = name_ansi(&queue->printer, printer->name, queue->queue_name,
                                     sizeof(queue->queue_name));
    uint32_t model_bytes = name_ansi(&queue->driver, driver->name, queue->model_name,
                                     sizeof(queue->model_name));
    if (!queue_bytes || !model_bytes)
        return 0;
    struct pq_os_version version = {.size = sizeof(version)};
    uint32_t version_present = GetVersionExW(&version) != 0;
    const struct gs_source environment = {
        .version_present = version_present, .os_major = version.major,
        .os_platform = version.platform, .driver_version = 0x600,
        .printer_name = queue->queue_name, .printer_name_bytes = queue_bytes,
        .device_name = queue->model_name, .device_name_bytes = model_bytes,
        .timeout = 15, .retry = 45,
    };
    const struct psdd_source source = {
        .data = (const char *)queue->sdd.data, .bytes = queue->sdd.size,
        .model = queue->model_name, .country = locale(PQ_LOCALE_ICOUNTRY, 0),
        .measure = locale(PQ_LOCALE_IMEASURE, 1),
    };
    if (!psdd_resolve(&queue->config, &source, &environment))
        return 0;
    queue->config.page.version_present = version_present;
    queue->config.page.version[0] = version.major;
    queue->config.page.version[1] = version.minor;
    queue->config.page.version[2] = version.build;
    queue->config.page.version[3] = version.platform;
    queue->config.page.process_id = GetCurrentProcessId();
    load_overrides(handle, &queue->config.device);
    int32_t capacity = psdd_defaults_w(&queue->config, NULL, NULL, 0);
    if (capacity > 0)
        stored_default(queue, printer->devmode, (uint32_t)capacity);
    return capacity > 0;
}

static int32_t default_mode(void *context, const uint16_t *device,
                            unsigned char *out, uint32_t capacity) {
    (void)device;
    const struct pq_state *queue = context;
    if (queue->stored_mode) {
        if (!out)
            return (int32_t)queue->stored_bytes;
        if (capacity < queue->stored_bytes)
            return 0;
        for (uint32_t i = 0; i < queue->stored_bytes; ++i)
            out[i] = queue->stored_mode[i];
        return 1;
    }
    const struct pm_services text = {.text = pm_win32_text};
    return psdd_defaults_w(&queue->config, &text, out, capacity);
}

/* The Windows configuration module asks for a count first, then uses the
   same selector with a buffer sized to hold that many fixed-size entries. */
enum {
    PQ_DC_FIELDS = 1, PQ_DC_PAPERS = 2, PQ_DC_PAPERSIZE = 3,
    PQ_DC_BINS = 6, PQ_DC_DUPLEX = 7, PQ_DC_SIZE = 8, PQ_DC_EXTRA = 9,
    PQ_DC_VERSION = 10, PQ_DC_DRIVER = 11, PQ_DC_BINNAMES = 12,
    PQ_DC_ENUMRESOLUTIONS = 13, PQ_DC_PAPERNAMES = 16, PQ_DC_ORIENTATION = 17,
    PQ_DC_COPIES = 18, PQ_DC_COLLATE = 22, PQ_DC_COLORDEVICE = 32,
    PQ_DC_NUP = 33, PQ_DC_MEDIATYPENAMES = 34, PQ_DC_MEDIATYPES = 35
};

static uint32_t little(const unsigned char *p, uint32_t bytes) {
    uint32_t value = 0;
    for (uint32_t i = 0; i < bytes; i++) value |= (uint32_t)p[i] << (8 * i);
    return value;
}

static void write_little(unsigned char *p, uint32_t bytes, uint32_t value) {
    for (uint32_t i = 0; i < bytes; i++) p[i] = (unsigned char)(value >> (8 * i));
}

enum {
    PQ_CDM_CONVERT = 1, PQ_CDM_CONVERT351 = 2, PQ_CDM_DRIVER_DEFAULT = 4,
    PQ_ERROR_INVALID_PARAMETER = 87, PQ_ERROR_NOT_ENOUGH_MEMORY = 8,
    PQ_ERROR_NOT_SUPPORTED = 50, PQ_ERROR_INVALID_DATA = 13
};

static void migrate_private(unsigned char *target, const unsigned char *input,
                            uint32_t input_size, uint32_t input_extra) {
    uint32_t target_size = little(target + 68, 2), target_extra = little(target + 70, 2);
    if (input_extra != target_extra || input_extra < 0x182 ||
        !gm_confirm(input, input_size + input_extra, PP_UNICODE))
        return;
    const unsigned char *from = input + input_size;
    unsigned char *to = target + target_size;
    if (little(from + 4, 4) != little(to + 4, 4) ||
        little(from + 8, 4) != little(to + 8, 4) ||
        little(from + 0x174, 4) != input_extra)
        return;

    /* Private layouts also carry queue-specific state. Carry over the
       device options implemented by this print path. */
    const unsigned char preferences = 0x0c; /* RET and toner save. */
    to[0x180] = (unsigned char)((to[0x180] & ~preferences) | (from[0x180] & preferences));
}

static uint32_t convert_mode(struct pq_state *queue, const unsigned char *input,
                             unsigned char *output, int32_t *needed, uint32_t operation) {
    int32_t size = default_mode(queue, NULL, NULL, 0);
    if (size < 76) return PQ_ERROR_INVALID_DATA;
    if (!output || *needed < size) {
        *needed = size;
        return PQ_ERROR_INSUFFICIENT_BUFFER;
    }
    unsigned char *working = HeapAlloc(GetProcessHeap(), 0, (uint32_t)size);
    if (!working) return PQ_ERROR_NOT_ENOUGH_MEMORY;
    uint32_t error = PQ_ERROR_INVALID_DATA;
    if (default_mode(queue, NULL, working, (uint32_t)size) != 1) goto finish;

    if (operation == PQ_CDM_CONVERT) {
        uint32_t public_size = little(output + 68, 2), extra = little(output + 70, 2);
        if (public_size < 76 || public_size + extra > (uint32_t)*needed ||
            !little(output + 64, 2)) {
            error = PQ_ERROR_INVALID_PARAMETER;
            goto finish;
        }
        if (little(output + 64, 4) != little(working + 64, 4) ||
            little(output + 68, 4) != little(working + 68, 4)) {
            error = PQ_ERROR_NOT_SUPPORTED;
            goto finish;
        }
    }
    if (operation != PQ_CDM_DRIVER_DEFAULT) {
        uint32_t input_size = little(input + 68, 2), input_extra = little(input + 70, 2);
        uint32_t version = little(input + 64, 2);
        if (input_size < 76 || version < 0x300 || version > 0x600) {
            error = PQ_ERROR_INVALID_PARAMETER;
            goto finish;
        }
        migrate_private(working, input, input_size, input_extra);
        if (!gm_merge_public_w(working, (uint32_t)size, input, input_size + input_extra,
                               &queue->config.validation)) {
            error = PQ_ERROR_INVALID_PARAMETER;
            goto finish;
        }
    }
    for (int32_t i = 0; i < size; i++) output[i] = working[i];
    *needed = size;
    error = 0;
finish:
    (void)HeapFree(GetProcessHeap(), 0, working);
    return error;
}

int pq_copy_document_mode(void *handle, const unsigned char *input,
                          unsigned char *output, int32_t capacity) {
    struct pq_state queue = {0};
    uint32_t error = PQ_ERROR_INVALID_DATA;
    if (open_queue(handle, &queue))
        error = convert_mode(&queue, input, output, &capacity,
            input ? PQ_CDM_CONVERT351 : PQ_CDM_DRIVER_DEFAULT);
    close_queue(&queue);
    return !error;
}

int PQ_CALL DrvConvertDevMode(const uint16_t *printer, const unsigned char *input,
                             unsigned char *output, int32_t *needed, uint32_t operation) {
    if (!printer || !*printer || !needed ||
        (operation != PQ_CDM_DRIVER_DEFAULT &&
         ((operation != PQ_CDM_CONVERT && operation != PQ_CDM_CONVERT351) || !input))) {
        SetLastError(PQ_ERROR_INVALID_PARAMETER);
        return 0;
    }
    void *handle = NULL;
    if (!OpenPrinterW(printer, &handle, NULL)) return 0;
    struct pq_state queue = {0};
    uint32_t error = PQ_ERROR_INVALID_DATA;
    if (open_queue(handle, &queue))
        error = convert_mode(&queue, input, output, needed, operation);
    close_queue(&queue);
    (void)ClosePrinter(handle);
    if (error) SetLastError(error);
    return !error;
}

static uint32_t landscape_angle(const unsigned char *mode) {
    uint32_t size = little(mode + 68, 2), extra = little(mode + 70, 2);
    if (size >= 76 && extra > 0x180 && little(mode + size, 4) == 0x4d444453 &&
        (mode[size + 0x180] & 2))
        return 90;
    return 270;
}

static uint32_t mode_capability(struct pq_state *queue, uint16_t capability,
                               const unsigned char *input) {
    int32_t size = default_mode(queue, NULL, NULL, 0);
    if (size < 76) return UINT32_MAX;
    unsigned char *mode = HeapAlloc(GetProcessHeap(), 0, (uint32_t)size);
    if (!mode) return UINT32_MAX;
    uint32_t result = UINT32_MAX;
    if (default_mode(queue, NULL, mode, (uint32_t)size) == 1) {
        static const uint8_t offsets[] = {68, 70, 64, 66};
        uint32_t fields = little(mode + 72, 4);
        if (capability == PQ_DC_FIELDS) {
            result = fields | (queue->config.default_media && little(mode + 68, 2) >= 200
                ? 0x02000000u : 0);
            if (queue->config.collate_supported && little(mode + 68, 2) >= 102)
                result |= 0x8000;
        }
        else if (capability == PQ_DC_COPIES) result = fields & 0x100 ? 999 : UINT32_MAX;
        else if (capability == PQ_DC_ORIENTATION)
            result = fields & 1 ? landscape_angle(input ? input : mode) : 0;
        else result = little(mode + offsets[capability - PQ_DC_SIZE], 2);
    }
    (void)HeapFree(GetProcessHeap(), 0, mode);
    return result;
}

static int paper_dimensions(struct psdd_source *source, int32_t id, unsigned char *entry) {
    struct pp_paper paper;
    if (!psdd_paper_size(source, id, &paper) || paper.id != id ||
        paper.width <= 0 || paper.height <= 0 || (paper.unit != 2 && paper.unit != 4))
        return 0;
    uint64_t width = (uint32_t)paper.width, height = (uint32_t)paper.height;
    if (paper.unit == 4) {
        width = (width * 254 + 50) / 100;
        height = (height * 254 + 50) / 100;
    }
    if (width > INT32_MAX || height > INT32_MAX) return 0;
    write_little(entry, 4, (uint32_t)width);
    write_little(entry + 4, 4, (uint32_t)height);
    return 1;
}

static int option_label(const struct psdd_source *source, const char *section, int32_t id,
                        unsigned char *entry, uint32_t bytes) {
    struct psdd_value name = psdd_numbered_value(source, section, id);
    char local[64];
    if (!name.bytes || name.bytes >= sizeof(local)) return 0;
    for (size_t i = 0; i < name.bytes; i++) local[i] = name.data[i];
    local[name.bytes] = 0;
    return pm_win32_text(NULL, 1, (const unsigned char *)local, (uint32_t)name.bytes + 1,
                         entry, bytes / 2) != 0;
}

static uint32_t list_capability(struct psdd_config *config, uint16_t capability, void *output) {
    const int32_t *values = config->papers;
    uint32_t count = config->base.paper_count, entry_bytes = 2;
    const char *names = NULL;
    switch (capability) {
    case PQ_DC_PAPERS: break;
    case PQ_DC_PAPERSIZE: entry_bytes = 8; break;
    case PQ_DC_PAPERNAMES: entry_bytes = 128; names = "PaperName"; break;
    case PQ_DC_BINS:
    case PQ_DC_BINNAMES:
        values = config->bins;
        count = config->base.bin_count;
        if (capability == PQ_DC_BINNAMES) {
            entry_bytes = 48;
            names = "BinName";
        }
        break;
    case PQ_DC_ENUMRESOLUTIONS:
        count = config->base.resolution_count;
        entry_bytes = 8;
        break;
    case PQ_DC_MEDIATYPES:
    case PQ_DC_MEDIATYPENAMES:
        values = config->media;
        count = config->validation.media_count;
        entry_bytes = 4;
        if (capability == PQ_DC_MEDIATYPENAMES) {
            entry_bytes = 128;
            names = "MediaName";
        }
        break;
    case PQ_DC_NUP: {
        if (output) write_little(output, 4, 1);
        return 1;
    }
    default:
        return UINT32_MAX;
    }
    if (!output || !count) return count;
    uint32_t bytes = count * entry_bytes;
    unsigned char *staged = HeapAlloc(GetProcessHeap(), 8, bytes);
    if (!staged) return UINT32_MAX;
    uint32_t result = count;
    for (uint32_t i = 0; i < count; i++) {
        unsigned char *entry = staged + i * entry_bytes;
        if (names) {
            if (!option_label(&config->source, names, values[i], entry, entry_bytes)) {
                result = UINT32_MAX;
                break;
            }
        } else if (capability == PQ_DC_PAPERSIZE) {
            if (!paper_dimensions(&config->source, values[i], entry)) {
                result = UINT32_MAX;
                break;
            }
        } else if (capability == PQ_DC_ENUMRESOLUTIONS) {
            write_little(entry, 4, (uint32_t)config->resolutions[i].x);
            write_little(entry + 4, 4, (uint32_t)config->resolutions[i].y);
        } else {
            write_little(entry, entry_bytes, (uint32_t)values[i]);
        }
    }
    if (result != UINT32_MAX)
        for (uint32_t i = 0; i < bytes; i++) ((unsigned char *)output)[i] = staged[i];
    (void)HeapFree(GetProcessHeap(), 0, staged);
    return result;
}

uint32_t PQ_CALL DrvDeviceCapabilities(void *handle, const uint16_t *device,
                                       uint16_t capability, void *output,
                                       const unsigned char *mode) {
    (void)device;
    struct pq_state queue = {0};
    uint32_t result = UINT32_MAX;
    if (open_queue(handle, &queue)) {
        switch (capability) {
        case PQ_DC_FIELDS:
        case PQ_DC_SIZE:
        case PQ_DC_EXTRA:
        case PQ_DC_VERSION:
        case PQ_DC_DRIVER:
        case PQ_DC_COPIES:
        case PQ_DC_ORIENTATION:
            result = mode_capability(&queue, capability, mode);
            break;
        case PQ_DC_COLLATE:
            result = queue.config.collate_supported;
            break;
        case PQ_DC_DUPLEX:
        case PQ_DC_COLORDEVICE:
            result = 0;
            break;
        default:
            result = list_capability(&queue.config, capability, output);
            break;
        }
    }
    close_queue(&queue);
    return result;
}

int PQ_CALL DrvPrinterEvent(const uint16_t *printer, int32_t event, uint32_t flags,
                            intptr_t parameter) {
    (void)event;
    (void)flags;
    (void)parameter;
    /* Initialization uses the queue's DataFile and follows spooler settings.
       No driver-specific registry data needs to be installed here. */
    return printer && *printer;
}

int32_t PQ_CALL DrvDocumentEvent(void *handle, void *dc, int32_t event,
                                 uint32_t input_bytes, void *input,
                                 uint32_t output_bytes, void *output) {
    (void)dc;
    (void)output_bytes;
    if (event != PM_CREATE_DC_PRE && event != PM_RESET_DC_PRE)
        return pm_win32_document_event(NULL, event, input_bytes, input, output);
    if (!output)
        return 0;
    struct pq_state queue = {0};
    int32_t result = 0;
    if (open_queue(handle, &queue)) {
        const struct pm_win32_printer printer = {
            .context = &queue, .parameters = &queue.config.page, .defaults = default_mode,
        };
        result = pm_win32_document_event(&printer, event, input_bytes, input, output);
    }
    close_queue(&queue);
    return result;
}

int32_t PQ_CALL DrvDocumentProperties(void *window, void *handle, uint16_t *device,
                                      unsigned char *output, unsigned char *input,
                                      uint32_t mode) {
    (void)window;
    (void)device;
    if (mode && (!(mode & PQ_DM_OUT_BUFFER) ||
                 (mode & ~(PQ_DM_OUT_BUFFER | PQ_DM_IN_BUFFER)) ||
                 !output || ((mode & PQ_DM_IN_BUFFER) && !input)))
        return -1;
    struct pq_state queue = {0};
    int32_t result = -1;
    if (open_queue(handle, &queue)) {
        int32_t capacity = default_mode(&queue, NULL, NULL, 0);
        if (capacity > 0 && !mode)
            result = capacity;
        if (capacity > 0 && mode == PQ_DM_OUT_BUFFER)
            result = default_mode(&queue, NULL, output, (uint32_t)capacity);
        if (capacity > 0 && mode == (PQ_DM_OUT_BUFFER | PQ_DM_IN_BUFFER)) {
            unsigned char *working = HeapAlloc(GetProcessHeap(), 0, (uint32_t)capacity);
            if (working && default_mode(&queue, NULL, working, (uint32_t)capacity) == 1) {
                uint32_t public_size = little(input + 68, 2), extra = little(input + 70, 2);
                migrate_private(working, input, public_size, extra);
                if (gm_merge_public_w(working, (uint32_t)capacity, input, public_size + extra,
                                      &queue.config.validation)) {
                    for (int32_t i = 0; i < capacity; ++i)
                        output[i] = working[i];
                    result = 1;
                }
            }
            if (working)
                (void)HeapFree(GetProcessHeap(), 0, working);
        }
    }
    close_queue(&queue);
    return result > 0 ? result : -1;
}
