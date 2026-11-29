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
            uint32_t input_size = input[68] + ((uint32_t)input[69] << 8) +
                                  input[70] + ((uint32_t)input[71] << 8);
            if (working &&
                default_mode(&queue, NULL, working, (uint32_t)capacity) == 1 &&
                gm_merge_public_w(working, (uint32_t)capacity, input, input_size,
                                  &queue.config.validation)) {
                for (int32_t i = 0; i < capacity; ++i)
                    output[i] = working[i];
                result = 1;
            }
            if (working)
                (void)HeapFree(GetProcessHeap(), 0, working);
        }
    }
    close_queue(&queue);
    return result > 0 ? result : -1;
}
