/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_processor_win32.h"
#include "print_zimf_job.h"

MPP_IMPORT void *MPP_CALL GetProcessHeap(void);
MPP_IMPORT void *MPP_CALL HeapAlloc(void *, uint32_t, size_t);
MPP_IMPORT int MPP_CALL HeapFree(void *, uint32_t, void *);
MPP_IMPORT uint32_t MPP_CALL GetLastError(void);
MPP_IMPORT void MPP_CALL SetLastError(uint32_t);
MPP_IMPORT void MPP_CALL AcquireSRWLockExclusive(void *);
MPP_IMPORT void MPP_CALL ReleaseSRWLockExclusive(void *);
MPP_IMPORT int MPP_CALL SleepConditionVariableSRW(void *, void *, uint32_t, uint32_t);
MPP_IMPORT void MPP_CALL WakeAllConditionVariable(void *);

MPP_IMPORT int MPP_CALL OpenPrinterW(const uint16_t *, void **, void *);
MPP_IMPORT uint32_t MPP_CALL StartDocPrinterW(void *, uint32_t, const void *);
MPP_IMPORT int MPP_CALL ReadPrinter(void *, void *, uint32_t, uint32_t *);
MPP_IMPORT int MPP_CALL WritePrinter(void *, const void *, uint32_t, uint32_t *);
MPP_IMPORT int MPP_CALL EndDocPrinter(void *);
MPP_IMPORT int MPP_CALL AbortPrinter(void *);
MPP_IMPORT int MPP_CALL ClosePrinter(void *);

enum {
    MPP_INVALID_FUNCTION = 1, MPP_INVALID_HANDLE = 6, MPP_NO_MEMORY = 8,
    MPP_BAD_DATA = 13, MPP_WRITE_FAULT = 29, MPP_READ_FAULT = 30, MPP_UNSUPPORTED = 50,
    MPP_INVALID_PARAMETER = 87, MPP_INSUFFICIENT_BUFFER = 122, MPP_INVALID_LEVEL = 124,
    MPP_BUSY = 170, MPP_MORE_DATA = 234, MPP_CANCELLED = 995,
    MPP_INVALID_DATATYPE = 1804, MPP_PAUSE = 1, MPP_RESUME = 2, MPP_CANCEL = 3,
    MPP_BLOCK = 64 * 1024
};

static const uint16_t raw[] = {'R', 'A', 'W', 0};
static const uint16_t imf[] = {'I', 'M', 'F', 0};
static const uint16_t port_suffix[] = {',', ' ', 'P', 'o', 'r', 't'};
static const uint16_t job_suffix[] = {',', ' ', 'J', 'o', 'b', ' '};

struct processor {
    struct processor *next;
    void *changed;
    uint32_t is_imf, job_id, running, finished, paused, cancelled;
    const uint16_t *port, *title, *output;
    uint16_t strings[];
};

/* The lock also covers admission and retirement so a concurrent spooler
   control call cannot dereference a handle that Close has just released. */
static void *registry_lock;
static struct processor *processors;

static struct processor **find_handle(void *handle) {
    struct processor **entry = &processors;
    while (*entry && *entry != handle) entry = &(*entry)->next;
    return entry;
}

struct source {
    struct processor *processor;
    void *handle;
    uint32_t error;
};

static int fail(uint32_t error) {
    SetLastError(error);
    return 0;
}

static uint32_t last_error(uint32_t fallback) {
    uint32_t error = GetLastError();
    return error ? error : fallback;
}

static void *allocate(void *context, uint32_t bytes) {
    (void)context;
    return HeapAlloc(GetProcessHeap(), 0, bytes);
}

static void release(void *context, void *p) {
    (void)context;
    if (p) (void)HeapFree(GetProcessHeap(), 0, p);
}

static uint16_t lower(uint16_t c) {
    return c >= 'A' && c <= 'Z' ? (uint16_t)(c + 'a' - 'A') : c;
}

static int equal(const uint16_t *a, const uint16_t *b, uint32_t n) {
    for (uint32_t i = 0; i < n; i++)
        if (lower(a[i]) != lower(b[i])) return 0;
    return 1;
}

static uint32_t length(const uint16_t *s) {
    if (!s) return 0;
    for (uint32_t i = 0; i < 32767; i++)
        if (!s[i]) return i;
    return UINT32_MAX;
}

static uint32_t type(const uint16_t *s) {
    if (length(s) != 3) return 0;
    if (equal(s, raw, 3)) return 1;
    return equal(s, imf, 3) ? 2 : 0;
}

static const uint16_t *store(uint16_t **cursor, const uint16_t *s, uint32_t n) {
    if (!s) return NULL;
    uint16_t *where = *cursor;
    for (uint32_t i = 0; i <= n; i++) where[i] = s[i];
    *cursor += n + 1;
    return where;
}

static int job_name(const uint16_t *name, uint32_t job_id) {
    uint32_t n = length(name);
    if (n <= 7 || n == UINT32_MAX) return 0;
    uint32_t position = n;
    while (position && name[position - 1] >= '0' && name[position - 1] <= '9')
        position--;
    if (position <= 6 || position == n || n - position > 10 ||
        !equal(name + position - 6, job_suffix, 6))
        return 0;
    uint32_t value = 0;
    for (; position < n; position++) {
        uint32_t digit = name[position] - '0';
        if (value > (UINT32_MAX - digit) / 10) return 0;
        value = value * 10 + digit;
    }
    return value == job_id;
}

void *MPP_CALL OpenPrintProcessor(const uint16_t *port, const struct mpp_open_data *data) {
    uint32_t n = length(port);
    if (!data || !data->job_id || n <= 6 || n == UINT32_MAX ||
        !equal(port + n - 6, port_suffix, 6)) {
        fail(MPP_INVALID_PARAMETER);
        return NULL;
    }
    uint32_t datatype = type(data->datatype);
    if (!datatype) {
        fail(MPP_INVALID_DATATYPE);
        return NULL;
    }
    uint32_t title = length(data->document), output = length(data->output);
    if (title == UINT32_MAX || output == UINT32_MAX) {
        fail(MPP_INVALID_PARAMETER);
        return NULL;
    }
    struct processor *p = allocate(NULL, sizeof(*p) + 2 * (n + title + output + 3));
    if (!p) {
        fail(MPP_NO_MEMORY);
        return NULL;
    }
    *p = (struct processor){.job_id = data->job_id, .is_imf = datatype == 2};
    uint16_t *cursor = p->strings;
    p->port = store(&cursor, port, n);
    p->title = store(&cursor, data->document, title);
    p->output = store(&cursor, data->output, output);
    AcquireSRWLockExclusive(&registry_lock);
    p->next = processors;
    processors = p;
    ReleaseSRWLockExclusive(&registry_lock);
    return p;
}

int MPP_CALL ClosePrintProcessor(void *handle) {
    AcquireSRWLockExclusive(&registry_lock);
    struct processor **entry = find_handle(handle), *p = *entry;
    uint32_t error = !p ? MPP_INVALID_HANDLE : p->running ? MPP_BUSY : 0;
    if (!error) *entry = p->next;
    ReleaseSRWLockExclusive(&registry_lock);
    if (error) return fail(error);
    release(NULL, p);
    return 1;
}

int MPP_CALL ControlPrintProcessor(void *handle, uint32_t command) {
    AcquireSRWLockExclusive(&registry_lock);
    struct processor *p = *find_handle(handle);
    uint32_t error = !p ? MPP_INVALID_HANDLE :
        command < MPP_PAUSE || command > MPP_CANCEL ? MPP_INVALID_PARAMETER : 0;
    if (!error) {
        if (command == MPP_CANCEL) p->cancelled = 1;
        p->paused = command == MPP_PAUSE && !p->cancelled;
        if (!p->paused) WakeAllConditionVariable(&p->changed);
    }
    ReleaseSRWLockExclusive(&registry_lock);
    return error ? fail(error) : 1;
}

static uint32_t gate(struct processor *p) {
    uint32_t error = 0;
    AcquireSRWLockExclusive(&registry_lock);
    while (p->paused && !p->cancelled) {
        if (!SleepConditionVariableSRW(&p->changed, &registry_lock, UINT32_MAX, 0)) {
            error = last_error(MPP_INVALID_FUNCTION);
            break;
        }
    }
    if (p->cancelled) error = MPP_CANCELLED;
    ReleaseSRWLockExclusive(&registry_lock);
    return error;
}

static uint32_t read_source(void *context, unsigned char *buffer, uint32_t capacity, uint32_t *got) {
    struct source *source = context;
    source->error = gate(source->processor);
    if (source->error) return PZ_ABORTED;
    if (!ReadPrinter(source->handle, buffer, capacity, got) || *got > capacity) {
        source->error = last_error(MPP_READ_FAULT);
        return PZ_CALLBACK;
    }
    return PZ_OK;
}

static uint32_t send(struct processor *p, void *port, const unsigned char *data, uint32_t bytes) {
    while (bytes) {
        uint32_t error = gate(p);
        if (error) return error;
        uint32_t wanted = bytes < MPP_BLOCK ? bytes : MPP_BLOCK, done = 0;
        if (!WritePrinter(port, data, wanted, &done)) return last_error(MPP_WRITE_FAULT);
        if (!done || done > wanted) return MPP_WRITE_FAULT;
        data += done;
        bytes -= done;
    }
    return 0;
}

static uint32_t convert(struct source *source, unsigned char *buffer, uint32_t *count) {
    struct pz_allocator allocator = {NULL, allocate, release};
    uint32_t rc = pz_build_m1136_job_reader(&allocator, read_source, source,
        buffer, PJ_MAX_OUTPUT, count);
    if (source->error) return source->error;
    if (rc == PZ_MEMORY) return MPP_NO_MEMORY;
    if (rc == PZ_LIMIT || rc == PZ_UNSUPPORTED) return MPP_UNSUPPORTED;
    return rc == PZ_OK ? 0 : MPP_BAD_DATA;
}

static uint32_t raw_prefix(struct source *source, unsigned char *buffer, uint32_t *count) {
    while (*count < 4) {
        uint32_t got = 0;
        if (read_source(source, buffer + *count, MPP_BLOCK - *count, &got))
            return source->error;
        if (!got) break;
        *count += got;
    }
    if (*count >= 4 && buffer[0] == 'Z' && buffer[1] == 'I' &&
        buffer[2] == 'M' && buffer[3] == 'F')
        return MPP_INVALID_DATATYPE;
    return 0;
}

static uint32_t print_job(struct processor *p, const uint16_t *name) {
    struct source source = {.processor = p};
    uint32_t error = gate(p);
    if (error) return error;
    if (!OpenPrinterW(name, &source.handle, NULL)) return last_error(MPP_READ_FAULT);
    unsigned char *buffer = allocate(NULL, p->is_imf ? PJ_MAX_OUTPUT : MPP_BLOCK);
    uint32_t count = 0;
    void *port = NULL;
    if (!buffer) error = MPP_NO_MEMORY;
    else if (p->is_imf) error = convert(&source, buffer, &count);
    else error = raw_prefix(&source, buffer, &count);

    if (!error) error = gate(p);
    if (!error && !OpenPrinterW(p->port, &port, NULL)) error = last_error(MPP_WRITE_FAULT);
    struct mpp_doc_info info = {p->title, p->output, raw};
    uint32_t started = 0;
    if (!error) {
        error = gate(p);
        if (!error) {
            started = StartDocPrinterW(port, 1, &info) != 0;
            if (!started) error = last_error(MPP_WRITE_FAULT);
        }
    }
    while (!error && count) {
        error = send(p, port, buffer, count);
        if (p->is_imf || error) break;
        if (read_source(&source, buffer, MPP_BLOCK, &count)) error = source.error;
    }
    if (started) {
        if (!error) error = gate(p);
        if (!error && !EndDocPrinter(port)) error = last_error(MPP_WRITE_FAULT);
        if (error) (void)AbortPrinter(port);
    }
    if (port) (void)ClosePrinter(port);
    (void)ClosePrinter(source.handle);
    release(NULL, buffer);
    return error;
}

int MPP_CALL PrintDocumentOnPrintProcessor(void *handle, const uint16_t *name) {
    AcquireSRWLockExclusive(&registry_lock);
    struct processor *p = *find_handle(handle);
    uint32_t error = !p ? MPP_INVALID_HANDLE : p->running ? MPP_BUSY :
        p->finished ? MPP_INVALID_FUNCTION :
        !job_name(name, p->job_id) ? MPP_INVALID_PARAMETER : 0;
    if (!error) p->running = 1;
    ReleaseSRWLockExclusive(&registry_lock);
    if (error) return fail(error);

    error = print_job(p, name);

    AcquireSRWLockExclusive(&registry_lock);
    p->running = 0;
    p->finished = 1;
    ReleaseSRWLockExclusive(&registry_lock);
    return error ? fail(error) : 1;
}

int MPP_CALL EnumPrintProcessorDatatypesW(const uint16_t *server, const uint16_t *processor,
    uint32_t level, unsigned char *data, uint32_t bytes, uint32_t *needed, uint32_t *returned) {
    (void)server;
    (void)processor;
    if (!needed || !returned) return fail(MPP_INVALID_PARAMETER);
    *needed = *returned = 0;
    if (level != 1) return fail(MPP_INVALID_LEVEL);
    *needed = 2 * sizeof(uint16_t *) + sizeof(raw) + sizeof(imf);
    if (bytes < *needed) return fail(MPP_INSUFFICIENT_BUFFER);
    if (!data) return fail(MPP_INVALID_PARAMETER);
    const uint16_t **entries = (const uint16_t **)data;
    uint16_t *cursor = (uint16_t *)(data + 2 * sizeof(*entries));
    entries[0] = store(&cursor, raw, 3);
    entries[1] = store(&cursor, imf, 3);
    *returned = 2;
    return 1;
}

uint32_t MPP_CALL GetPrintProcessorCapabilities(const uint16_t *datatype, uint32_t attributes,
    unsigned char *data, uint32_t bytes, uint32_t *needed) {
    enum { CAPS_1_BYTES = 16, CAPS_2_BYTES = 36, NORMAL_PRINT = 0 };
    (void)attributes;
    if (!needed) return MPP_INVALID_PARAMETER;
    uint32_t kind = type(datatype);
    /* Windows selects the largest structure that fits and reports the current
       structure's size when the buffer cannot hold either level. */
    uint32_t level = bytes >= CAPS_2_BYTES ? 2 : 1;
    uint32_t length = bytes >= CAPS_1_BYTES && level == 1 ? CAPS_1_BYTES : CAPS_2_BYTES;
    *needed = length;
    if (!kind) return MPP_INVALID_DATATYPE;
    if (bytes < CAPS_1_BYTES) return MPP_MORE_DATA;
    if (!data) return MPP_INVALID_PARAMETER;
    /* One page per side in document order. The level-two feature flags are
       zero because this processor does not provide those operations. */
    const uint32_t caps[CAPS_2_BYTES / 4] = {level, 1, NORMAL_PRINT, kind == 2 ? INT16_MAX : 1};
    for (uint32_t i = 0; i < length; i++)
        data[i] = (unsigned char)(caps[i / 4] >> (8 * (i % 4)));
    return 0;
}
