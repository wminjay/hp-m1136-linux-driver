/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_processor_win32.h"
#include "print_ddi_internal.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const uint16_t port[] = {'U', 'S', 'B', '0', '0', '1', ',', ' ', 'P', 'o', 'r', 't', 0};
static const uint16_t job[] = {'M', '1', '1', '3', '6', ',', ' ', 'J', 'o', 'b', ' ', '4', '2', 0};
static const uint16_t title[] = {'T', 'e', 's', 't', 0};
static const uint16_t imf[] = {'i', 'm', 'F', 0};
static const uint16_t raw[] = {'R', 'A', 'W', 0};

static struct {
    const unsigned char *input;
    unsigned char wire[200000];
    uint32_t input_size, offset, written, read_size, write_size;
    uint32_t error, allocations, outstanding, fail_allocation, read_calls, fail_read;
    unsigned source_opens, port_opens, source_closes, port_closes, starts, ends, aborts, wakes;
    unsigned fail_port, fail_start, fail_end, fail_write, zero_write, cancel_write, cancel_pause;
    void *processor;
} state;
static unsigned queue_mode;

static int same(const uint16_t *a, const uint16_t *b) {
    for (unsigned i = 0; ; i++) {
        if (a[i] != b[i]) return 0;
        if (!a[i]) return 1;
    }
}

void *GetProcessHeap(void) {return (void *)1;}
void *HeapAlloc(void *heap, uint32_t flags, size_t bytes) {
    assert(heap == (void *)1 && !flags);
    if (++state.allocations == state.fail_allocation) return NULL;
    void *memory = malloc(bytes);
    assert(memory);
    state.outstanding++;
    return memory;
}
int HeapFree(void *heap, uint32_t flags, void *memory) {
    assert(heap == (void *)1 && !flags && memory && state.outstanding);
    state.outstanding--;
    free(memory);
    return 1;
}

void SetLastError(uint32_t error) {state.error = error;}
uint32_t GetLastError(void) {return state.error;}

void AcquireSRWLockExclusive(void *address) {
    void **lock = address;
    assert(!*lock);
    *lock = (void *)1;
}
void ReleaseSRWLockExclusive(void *address) {
    void **lock = address;
    assert(*lock == (void *)1);
    *lock = NULL;
}
void WakeAllConditionVariable(void *address) {
    (void)address;
    state.wakes++;
}
int SleepConditionVariableSRW(void *condition, void *lock, uint32_t timeout, uint32_t flags) {
    (void)condition;
    assert(timeout == UINT32_MAX && !flags);
    ReleaseSRWLockExclusive(lock);
    assert(!ClosePrintProcessor(state.processor) && state.error == 170);
    assert(!PrintDocumentOnPrintProcessor(state.processor, job) && state.error == 170);
    assert(ControlPrintProcessor(state.processor, state.cancel_pause ? 3 : 2));
    AcquireSRWLockExclusive(lock);
    return 1;
}

int OpenPrinterW(const uint16_t *name, void **handle, void *defaults) {
    assert(!defaults);
    if (same(name, job)) {
        state.source_opens++;
        *handle = (void *)2;
    } else {
        assert(same(name, port));
        if (state.fail_port) {
            SetLastError(5);
            return 0;
        }
        state.port_opens++;
        *handle = (void *)3;
    }
    return 1;
}
uint32_t StartDocPrinterW(void *port_handle, uint32_t level, const void *doc) {
    const struct mpp_doc_info *info = doc;
    assert(port_handle == (void *)3 && level == 1 && same(info->document, title) &&
        same(info->datatype, raw) && !info->output);
    state.starts++;
    if (state.fail_start) {
        SetLastError(112);
        return 0;
    }
    return 42;
}
int ReadPrinter(void *source, void *buffer, uint32_t capacity, uint32_t *count) {
    assert(source == (void *)2 && capacity && capacity <= 65536);
    if (++state.read_calls == state.fail_read) {
        SetLastError(21);
        return 0;
    }
    uint32_t n = state.input_size - state.offset;
    if (n > capacity) n = capacity;
    if (n > state.read_size) n = state.read_size;
    memcpy(buffer, state.input + state.offset, n);
    state.offset += n;
    *count = n;
    return 1;
}
int WritePrinter(void *port_handle, const void *buffer, uint32_t count, uint32_t *written) {
    assert(port_handle == (void *)3 && count && count <= 65536);
    if (state.fail_write) {
        SetLastError(23);
        return 0;
    }
    uint32_t n = count < state.write_size ? count : state.write_size;
    if (state.zero_write) n = 0;
    assert(n <= sizeof(state.wire) - state.written);
    memcpy(state.wire + state.written, buffer, n);
    state.written += n;
    *written = n;
    if (state.cancel_write) assert(ControlPrintProcessor(state.processor, 3));
    return 1;
}
int EndDocPrinter(void *port_handle) {
    assert(port_handle == (void *)3);
    state.ends++;
    if (state.fail_end) {
        SetLastError(1117);
        return 0;
    }
    return 1;
}
int AbortPrinter(void *port_handle) {
    assert(port_handle == (void *)3);
    state.aborts++;
    SetLastError(55);
    return 0;
}
int ClosePrinter(void *handle) {
    if (handle == (void *)3) state.port_closes++;
    else {
        assert(handle == (void *)2);
        state.source_closes++;
    }
    SetLastError(56);
    return 1;
}

uint32_t GetPrinterDataA(void *printer, const char *name, uint32_t *type,
    unsigned char *data, uint32_t bytes, uint32_t *needed) {
    assert(printer == (void *)4 && !strcmp(name, "RawMode") && bytes == 4);
    if (queue_mode != 4) return 2;
    *type = 4;
    *needed = 4;
    memset(data, 0, 4);
    data[0] = 1;
    return 0;
}

int GetPrinterW(void *printer, uint32_t level, unsigned char *data, uint32_t bytes, uint32_t *needed) {
    assert(printer == (void *)4 && level == 2);
    static const uint16_t name[] = {'M', '1', '1', '3', '6', 'I', 'm', 'f', 0};
    uint32_t header = sizeof(void *) == 8 ? 136 : 84;
    *needed = header + sizeof(name) + sizeof(imf);
    if (!data) {
        assert(!bytes);
        SetLastError(122);
        return 0;
    }
    assert(bytes == *needed);
    memset(data, 0, bytes);
    unsigned char *processor = data + header, *datatype = processor + sizeof(name);
    memcpy(processor, name, sizeof(name));
    memcpy(datatype, queue_mode == 2 ? raw : imf, sizeof(imf));
    if (queue_mode == 1) processor[0] = 'N';
    if (queue_mode == 3) processor = data + bytes;
    memcpy(data + 9 * sizeof(void *), &processor, sizeof(processor));
    memcpy(data + 10 * sizeof(void *), &datatype, sizeof(datatype));
    return 1;
}

void *EngCreatePalette(uint32_t mode, uint32_t count, const uint32_t *colors,
    uint32_t r, uint32_t g, uint32_t b) {
    (void)mode; (void)count; (void)colors; (void)r; (void)g; (void)b;
    abort();
}
void *EngCreateBitmap(struct pd_size size, int32_t stride, uint32_t format, uint32_t flags, void *data) {
    (void)size; (void)stride; (void)format; (void)flags; (void)data;
    abort();
}
int EngAssociateSurface(void *surface, void *handle, uint32_t flags) {
    (void)surface; (void)handle; (void)flags;
    abort();
}
int EngDeletePalette(void *palette) {(void)palette; abort();}
int EngDeleteSurface(void *surface) {(void)surface; abort();}
int EngCheckAbort(const struct pd_surface *surface) {(void)surface; abort();}

static void init(const uint16_t *datatype, const unsigned char *input, uint32_t size) {
    struct mpp_open_data data = {.datatype = datatype, .document = title, .job_id = 42};
    memset(&state, 0, sizeof(state));
    state.input = input;
    state.input_size = size;
    state.read_size = 257;
    state.write_size = 19;
    state.processor = OpenPrintProcessor(port, &data);
    assert(state.processor);
}

static void expect(uint32_t error, uint32_t starts, uint32_t ends, uint32_t aborts) {
    int ok = PrintDocumentOnPrintProcessor(state.processor, job);
    assert(ok == !error && (!error || state.error == error));
    assert(state.starts == starts && state.ends == ends && state.aborts == aborts);
    assert(state.source_opens == state.source_closes && state.port_opens == state.port_closes);
    assert(!PrintDocumentOnPrintProcessor(state.processor, job) && state.error == 1);
    assert(ClosePrintProcessor(state.processor) && !state.outstanding);
}

void check_print_processor_bad_document(const unsigned char *input, uint32_t bytes) {
    init(imf, input, bytes);
    expect(13, 0, 0, 0);
    assert(state.source_opens == 1 && state.read_calls > 1);
    assert(!state.port_opens && !state.written);
}

void check_print_processor(const unsigned char *input, uint32_t bytes,
    const unsigned char *expected, uint32_t expected_bytes) {
    union {uint16_t *align; unsigned char bytes[64];} entries;
    uint32_t needed, returned;
    assert(!EnumPrintProcessorDatatypesW(NULL, NULL, 1, NULL, 0, &needed, &returned));
    assert(state.error == 122 && !returned && needed == 2 * sizeof(void *) + 16);
    assert(EnumPrintProcessorDatatypesW(NULL, NULL, 1, entries.bytes, sizeof(entries), &needed, &returned));
    const uint16_t *types[2];
    memcpy(types, entries.bytes, sizeof(types));
    assert(returned == 2 && same(types[0], raw) && types[1][0] == 'I' && types[1][1] == 'M');
    assert(GetPrintProcessorCapabilities(imf, 0, NULL, 0, &needed) == 234 && needed == 36);
    for (uint32_t size = 0; size <= sizeof(entries.bytes); ++size) {
        const uint16_t *const datatypes[] = {raw, imf};
        for (unsigned i = 0; i < sizeof(datatypes) / sizeof(*datatypes); ++i) {
            const uint32_t status = size < 16 ? 234 : 0;
            const uint32_t length = size >= 16 && size < 36 ? 16 : 36;
            const unsigned char expected_caps[36] = {
                size >= 36 ? 2 : 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0,
                i ? 255 : 1, i ? 127 : 0,
            };
            memset(entries.bytes, 0xa5, sizeof(entries.bytes));
            assert(GetPrintProcessorCapabilities(datatypes[i], UINT32_MAX, entries.bytes, size,
                                                 &needed) == status && needed == length);
            const uint32_t written = status ? 0 : needed;
            assert(!memcmp(entries.bytes, expected_caps, written));
            for (uint32_t j = written; j < sizeof(entries.bytes); ++j)
                assert(entries.bytes[j] == 0xa5);
        }
    }
    memset(entries.bytes, 0xa5, sizeof(entries.bytes));
    assert(GetPrintProcessorCapabilities(imf, 0, NULL, 16, &needed) == 87 && needed == 16);
    assert(GetPrintProcessorCapabilities(imf, 0, entries.bytes, 36, NULL) == 87);
    assert(GetPrintProcessorCapabilities(title, 0, entries.bytes, 36, &needed) == 1804 && needed == 36);
    assert(GetPrintProcessorCapabilities(NULL, 0, entries.bytes, 36, &needed) == 1804 && needed == 36);
    for (unsigned i = 0; i < sizeof(entries.bytes); ++i)
        assert(entries.bytes[i] == 0xa5);

    init(imf, input, bytes);
    assert(!PrintDocumentOnPrintProcessor(state.processor, title) && state.error == 87);
    assert(ControlPrintProcessor(state.processor, 1));
    expect(0, 1, 1, 0);
    assert(state.wakes == 1 && state.written == expected_bytes && !memcmp(state.wire, expected, expected_bytes));
    init(imf, input, bytes - 1);
    expect(13, 0, 0, 0);
    assert(!state.port_opens);
    init(imf, input, bytes);
    state.fail_read = 2;
    expect(21, 0, 0, 0);
    init(imf, input, bytes);
    state.fail_allocation = 3;
    expect(8, 0, 0, 0);
    init(imf, input, bytes);
    state.cancel_pause = 1;
    assert(ControlPrintProcessor(state.processor, 1));
    expect(995, 0, 0, 0);
    assert(!state.source_opens && state.wakes == 1);
    init(imf, input, bytes);
    state.cancel_write = 1;
    expect(995, 1, 0, 1);
    assert(state.written == 19);
    init(raw, input, bytes);
    state.read_size = 1;
    expect(1804, 0, 0, 0);
    assert(!state.port_opens);
    static const unsigned char payload[] = {27, 'E', 0, 255, 19, 23, 11};
    init(raw, payload, sizeof(payload));
    state.read_size = 1;
    state.write_size = 2;
    expect(0, 1, 1, 0);
    assert(state.written == sizeof(payload) && !memcmp(state.wire, payload, sizeof(payload)));
    init(raw, payload, sizeof(payload));
    state.fail_port = 1;
    expect(5, 0, 0, 0);
    init(raw, payload, sizeof(payload));
    state.fail_start = 1;
    expect(112, 1, 0, 0);
    init(raw, payload, sizeof(payload));
    state.zero_write = 1;
    expect(29, 1, 0, 1);
    init(raw, payload, sizeof(payload));
    state.fail_write = 1;
    expect(23, 1, 0, 1);
    init(raw, payload, sizeof(payload));
    state.fail_end = 1;
    expect(1117, 1, 1, 1);
    init(raw, payload, sizeof(payload));
    state.fail_read = 2;
    expect(21, 1, 0, 1);
    puts("14 RAW/IMF print processor job scenarios passed");
    const struct pd_services *services = pd_default_services();
    assert(services->begin_document(NULL, (void *)4));
    for (queue_mode = 1; queue_mode <= 4; queue_mode++) {
        assert(!services->begin_document(NULL, (void *)4) && state.error == 50);
        assert(!state.outstanding);
    }
    puts("5 independent DDI queue routing checks passed");
}
