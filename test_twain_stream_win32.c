/* SPDX-License-Identifier: GPL-2.0-or-later. Actual bound async/channel/lease
 * owner with real pthread Win32 fixtures and a borrowed-page producer stub. */
#define main unused_legacy_async_main
#define GetModuleHandleExW old_GetModuleHandleExW
#define FreeLibrary old_FreeLibrary
#define CreateEventW old_CreateEventW
#define CreateThread old_CreateThread
#define SetEvent old_SetEvent
#define WaitForSingleObject old_WaitForSingleObject
#define CloseHandle old_CloseHandle
#define PostMessageW old_PostMessageW
#include "test_twain_async.c"
#undef main
#undef GetModuleHandleExW
#undef FreeLibrary
#undef CreateEventW
#undef CreateThread
#undef SetEvent
#undef WaitForSingleObject
#undef CloseHandle
#undef PostMessageW
#include "twain_stream_win32.h"
#include <errno.h>
struct native_handle {
    unsigned kind, signal, done, joined, closed;
    pthread_mutex_t mutex;
    pthread_cond_t changed;
    pthread_t thread;
    uint32_t (*entry)(void *);
    void *context;
};
static struct {
    struct tw_source source;
    struct tw_page_slot slots[7];
    struct native_handle *handles[4];
    pthread_mutex_t mutex, heap_mutex;
    pthread_cond_t changed;
    pthread_t main;
    struct {
        void *pointer;
        size_t bytes;
    } heap[24];
    void *critical[2];
    void *fail_pointer;
    unsigned module, module_gets, module_frees, heap_live, heap_frees, heap_attempts, creates, closes, cs_creates,
        cs_frees, posts;
    unsigned count, produced, paused, grant, cancel, producer_done, pixel, method, queued, ready, closed, fail_alloc;
    unsigned fail_event, fail_cs, fail_thread, fail_module, fail_post, provider_error, large;
    unsigned allocation_calls, fail_allocation_at, terminal_cache;
    unsigned fail_set, fail_reset, fail_close, close_attempts, hold_start, allow_start;
    uintptr_t address, session;
    intptr_t generation;
    unsigned char expected[12][24];
    struct tw_palette palettes[12];
} n;
static uint16_t nc(uint32_t dg, uint16_t dat, uint16_t msg, void *data) {
    return tw_source_entry(&n.source, &app, dg, dat, msg, data);
}
static struct timespec until_ms(unsigned ms) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_REALTIME, &t));
    t.tv_sec += ms / 1000;
    t.tv_nsec += (long)(ms % 1000) * 1000000;
    if (t.tv_nsec >= 1000000000L) {
        t.tv_sec++;
        t.tv_nsec -= 1000000000L;
    }
    return t;
}
int InitializeCriticalSectionAndSpinCount(void *p, uint32_t spin) {
    assert(!spin && n.module && pthread_equal(pthread_self(), n.main));
    n.cs_creates++;
    if (n.fail_cs == n.cs_creates)
        return 0;
    pthread_mutex_t *m = malloc(sizeof(*m));
    assert(m);
    pthread_mutexattr_t a;
    assert(!pthread_mutexattr_init(&a));
    assert(!pthread_mutexattr_settype(&a, PTHREAD_MUTEX_RECURSIVE) && !pthread_mutex_init(m, &a) &&
           !pthread_mutexattr_destroy(&a));
    memcpy(p, &m, sizeof(m));
    for (unsigned i = 0; i < 2; i++)
        if (!n.critical[i]) {
            n.critical[i] = p;
            return 1;
        }
    abort();
}
void EnterCriticalSection(void *p) {
    pthread_mutex_t *m;
    memcpy(&m, p, sizeof(m));
    assert(!pthread_mutex_lock(m));
}
void LeaveCriticalSection(void *p) {
    pthread_mutex_t *m;
    memcpy(&m, p, sizeof(m));
    assert(!pthread_mutex_unlock(m));
}
void DeleteCriticalSection(void *p) {
    assert(pthread_equal(pthread_self(), n.main));
    pthread_mutex_t *m;
    memcpy(&m, p, sizeof(m));
    assert(!pthread_mutex_destroy(m));
    free(m);
    for (unsigned i = 0; i < 2; i++)
        if (n.critical[i] == p) {
            n.critical[i] = NULL;
            n.cs_frees++;
            return;
        }
    abort();
}
void *GetProcessHeap(void) { return &n; }
void *HeapAlloc(void *heap, uint32_t flags, size_t bytes) {
    assert(heap == &n && !flags && n.module);
    n.allocation_calls++;
    if (n.fail_alloc || (n.fail_allocation_at && n.allocation_calls == n.fail_allocation_at))
        return NULL;
    void *p = malloc(bytes);
    assert(p);
    assert(!pthread_mutex_lock(&n.heap_mutex));
    for (unsigned i = 0; i < 24; i++)
        if (!n.heap[i].pointer) {
            n.heap[i].pointer = p;
            n.heap[i].bytes = bytes;
            n.heap_live++;
            assert(!pthread_mutex_unlock(&n.heap_mutex));
            return p;
        }
    abort();
}
int HeapFree(void *heap, uint32_t flags, void *p) {
    assert(heap == &n && !flags && n.module);
    assert(!pthread_mutex_lock(&n.heap_mutex));
    n.heap_attempts++;
    if (p == n.fail_pointer) {
        assert(!pthread_mutex_unlock(&n.heap_mutex));
        return 0;
    }
    for (unsigned i = 0; i < 24; i++)
        if (n.heap[i].pointer == p) {
            free(p);
            n.heap[i].pointer = NULL;
            n.heap_live--;
            n.heap_frees++;
            assert(!pthread_mutex_unlock(&n.heap_mutex));
            return 1;
        }
    abort();
}
uint32_t GetTickCount(void) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC, &t));
    return (uint32_t)((uint64_t)t.tv_sec * 1000 + (uint64_t)t.tv_nsec / 1000000);
}
int GetModuleHandleExW(uint32_t flags, const uint16_t *p, void **out) {
    assert(flags == 4 && p && !n.module);
    n.module = 1;
    n.module_gets++;
    n.address = (uintptr_t)p;
    *out = &n.module;
    return 1;
}
int FreeLibrary(void *p) {
    assert(p == &n.module && n.module && !n.source.held && !n.source.pending_count && !n.heap_live &&
           pthread_equal(pthread_self(), n.main));
    n.module_frees++;
    if (n.fail_module)
        return 0;
    n.module = 0;
    return 1;
}
void *CreateEventW(void *security, int manual, int initial, const uint16_t *name) {
    assert(!security && manual && !initial && !name && n.module && pthread_equal(pthread_self(), n.main));
    n.creates++;
    if (n.creates == n.fail_event)
        return NULL;
    struct native_handle *h = calloc(1, sizeof(*h));
    assert(h && n.creates <= 3);
    h->kind = 1;
    assert(!pthread_mutex_init(&h->mutex, NULL) && !pthread_cond_init(&h->changed, NULL));
    n.handles[n.creates - 1] = h;
    return h;
}
static void *native_trampoline(void *p) {
    struct native_handle *h = p;
    assert(!h->entry(h->context));
    assert(!pthread_mutex_lock(&h->mutex));
    h->done = 1;
    assert(!pthread_cond_broadcast(&h->changed) && !pthread_mutex_unlock(&h->mutex));
    return NULL;
}
void *CreateThread(void *security, size_t stack, uint32_t (*entry)(void *), void *context, uint32_t flags,
                   uint32_t *id) {
    assert(!security && stack == 0x100000 && (uintptr_t)entry == n.address && !flags && id && n.module);
    if (n.fail_thread)
        return NULL;
    struct native_handle *h = calloc(1, sizeof(*h));
    assert(h);
    h->kind = 2;
    h->entry = entry;
    h->context = context;
    assert(!pthread_mutex_init(&h->mutex, NULL) && !pthread_cond_init(&h->changed, NULL));
    n.handles[3] = h;
    assert(!pthread_create(&h->thread, NULL, native_trampoline, h));
    *id = 77;
    return h;
}
int SetEvent(void *p) {
    struct native_handle *h = p;
    assert(h && h->kind == 1 && !h->closed);
    if (n.fail_set && h == n.handles[n.fail_set - 1])
        return 0;
    assert(!pthread_mutex_lock(&h->mutex));
    h->signal = 1;
    assert(!pthread_cond_broadcast(&h->changed) && !pthread_mutex_unlock(&h->mutex));
    if (h == n.handles[2]) {
        assert(!pthread_mutex_lock(&n.mutex));
        n.cancel = 1;
        assert(!pthread_cond_broadcast(&n.changed) && !pthread_mutex_unlock(&n.mutex));
    }
    return 1;
}
int ResetEvent(void *p) {
    struct native_handle *h = p;
    assert(h && h->kind == 1 && !h->closed);
    if (n.fail_reset && h == n.handles[0])
        return 0;
    assert(!pthread_mutex_lock(&h->mutex));
    h->signal = 0;
    assert(!pthread_mutex_unlock(&h->mutex));
    return 1;
}
uint32_t WaitForSingleObject(void *p, uint32_t ms) {
    struct native_handle *h = p;
    assert(h && !h->closed);
    assert(!pthread_mutex_lock(&h->mutex));
    struct timespec t = until_ms(ms);
    while (!(h->kind == 1 ? h->signal : h->done)) {
        if (!ms) {
            assert(!pthread_mutex_unlock(&h->mutex));
            return 258;
        }
        int rc = pthread_cond_timedwait(&h->changed, &h->mutex, &t);
        if (rc == ETIMEDOUT) {
            assert(!pthread_mutex_unlock(&h->mutex));
            return 258;
        }
        assert(!rc);
    }
    assert(!pthread_mutex_unlock(&h->mutex));
    return 0;
}
int CloseHandle(void *p) {
    struct native_handle *h = p;
    assert(h && !h->closed && pthread_equal(pthread_self(), n.main));
    n.close_attempts++;
    if (n.fail_close && h == n.handles[n.fail_close - 1])
        return 0;
    if (h->kind == 2) {
        assert(h->done && !h->joined && !pthread_join(h->thread, NULL));
        h->joined = 1;
    }
    assert(!pthread_mutex_destroy(&h->mutex) && !pthread_cond_destroy(&h->changed));
    h->closed = 1;
    n.closes++;
    return 1;
}
int PostMessageW(void *window, uint32_t msg, uintptr_t session, intptr_t generation) {
    assert(window == (void *)(uintptr_t)50 && msg == 0x108a && !pthread_equal(pthread_self(), n.main));
    assert(!pthread_mutex_lock(&n.mutex));
    n.posts++;
    n.session = session;
    n.generation = generation;
    assert(!pthread_cond_broadcast(&n.changed) && !pthread_mutex_unlock(&n.mutex));
    return !n.fail_post;
}
uint16_t capture_win32_acquire_stream(struct tw_source *owner, const struct capture_stream *sink) {
    assert(owner != &n.source && owner->state == 4 && owner->acquiring && !owner->held && !owner->page.data &&
           !owner->page.lease && n.module);
    assert(!pthread_mutex_lock(&n.mutex));
    while (n.hold_start && !n.allow_start && !n.cancel)
        assert(!pthread_cond_wait(&n.changed, &n.mutex));
    assert(!pthread_mutex_unlock(&n.mutex));
    unsigned char *large = n.large ? malloc(TWC_MAX_PAGE / 2) : NULL;
    if (n.large)
        assert(large);
    uint16_t cc = 0;
    sink->event(sink->context, 9, 1);
    for (unsigned i = 0; i < n.count; i++) {
        unsigned stride = n.pixel == 2 ? 12 : 4, logical = n.pixel == 2 ? 9 : n.pixel == 0 ? 1 : 3;
        memset(n.expected[i], 0, sizeof(n.expected[i]));
        for (unsigned y = 0; y < 2; y++)
            for (unsigned x = 0; x < logical; x++)
                n.expected[i][y * stride + x] = n.pixel == 0 ? (unsigned char)((0xe0u >> (i % 3)) & 0xe0u)
                                                             : (unsigned char)(i * 53 + y * 17 + x * 3);
        struct tw_palette *palette = &n.palettes[i];
        palette->count = 256;
        for (unsigned j = 0; j < 256; j++)
            for (unsigned c = 0; c < 3; c++)
                palette->colors[j][c] = (unsigned char)(i * 43 + j + c * 31);
        if (n.pixel == 3) {
            assert(!tw_source_palette8_conversion(owner, palette));
            for (unsigned j = 0; j < 256; j++)
                palette->colors[j][0] ^= 1;
        }
        struct tw_page page = {n.expected[i], NULL, 2 * stride, 3, 2, stride, 150, 150, (uint16_t)n.pixel};
        if (large) {
            memset(large, (int)i + 1, TWC_MAX_PAGE / 2);
            page = (struct tw_page){large, NULL, TWC_MAX_PAGE / 2, 16384, 2048, 16384, 150, 150, 1};
        }
        if(owner->settings_job==TWC_SETTINGS_PREVIEW) {
            owner->preview_region=(struct tw_rect_mils){0,0,20+i,13+i};owner->preview_region_valid=1;
        }
        cc = sink->page(sink->context, &page, n.pixel == 3 ? palette : NULL, i, i, 0);
        if (cc)
            break;
        sink->event(sink->context, 24, 6);
        assert(!pthread_mutex_lock(&n.mutex));
        n.produced = i + 1;
        n.paused = i + 1;
        assert(!pthread_cond_broadcast(&n.changed));
        while (!n.cancel && n.grant < i + 1 && (!n.queued || i + 1 == n.count))
            assert(!pthread_cond_wait(&n.changed, &n.mutex));
        unsigned cancel = n.cancel;
        assert(!pthread_mutex_unlock(&n.mutex));
        if (cancel) {
            cc = TWC_ACQUIRE_CANCEL;
            break;
        }
        if (n.provider_error) {
            cc = TWC_CC_NODS;
            break;
        }
    }
    if (!cc)
        sink->event(sink->context, 12, 8);
    free(large);
    assert(!pthread_mutex_lock(&n.mutex));
    n.producer_done = 1;
    assert(!pthread_cond_broadcast(&n.changed) && !pthread_mutex_unlock(&n.mutex));
    return cc;
}
static void ng(unsigned grant) {
    assert(!pthread_mutex_lock(&n.mutex));
    n.grant = grant;
    n.allow_start = 1;
    assert(!pthread_cond_broadcast(&n.changed) && !pthread_mutex_unlock(&n.mutex));
}
static void na(unsigned page, int done) {
    struct timespec t = until_ms(5000);
    assert(!pthread_mutex_lock(&n.mutex));
    while (done ? !n.producer_done : n.paused < page)
        assert(!pthread_cond_timedwait(&n.changed, &n.mutex, &t));
    assert(!pthread_mutex_unlock(&n.mutex));
}
static uint16_t nnotify(void *ctx, const struct tw_identity *s, const struct tw_identity *a, uint16_t msg) {
    (void)ctx;
    assert(s->id == 77 && a->id == 42 && pthread_equal(pthread_self(), n.main));
    if (msg == 0x101)
        n.ready++;
    else {
        assert(msg == 0x102);
        n.closed++;
    }
    return 0;
}
static void *nallocate(void *ctx, uint32_t bytes) {
    (void)ctx;
    return malloc(bytes);
}
static void *nlock(void *ctx, void *p) {
    (void)ctx;
    return p;
}
static void nunlock(void *ctx, void *p) {
    (void)ctx;
    assert(p);
}
static void nfree(void *ctx, void *p) {
    (void)ctx;
    free(p);
}
static uint16_t nprepare(void *ctx, const char *name, uint16_t *out) {
    (void)ctx;
    (void)name;
    out[0] = 'x';
    out[1] = 0;
    return 0;
}
static uint16_t ntemporary(void *ctx, uint16_t *out) { return nprepare(ctx, "", out); }
static uint16_t nwrite(void *ctx, const uint16_t *path, const struct tw_page *page) {
    (void)ctx;
    assert(path[0] == 'x' && page->data && page->bytes);
    return 0;
}
static void ns(unsigned pixel, unsigned method, unsigned count) {
    memset(&n, 0, sizeof(n));
    n.main = pthread_self();
    f.mode = "positive";
    n.pixel = pixel;
    n.method = method;
    n.count = count;
    assert(!pthread_mutex_init(&n.mutex, NULL) && !pthread_mutex_init(&n.heap_mutex, NULL) &&
           !pthread_cond_init(&n.changed, NULL));
    struct tw_backend b = {NULL, capture_win32_acquire, tw_bound_release, NULL, nallocate, nlock, nunlock, nfree};
    tw_source_initialize(&n.source, &b, (struct tw_profile){(uint16_t)pixel, 150, 150});
    struct tw_event_backend e = {NULL, nnotify, NULL, NULL};
    assert(tw_source_enable_events(&n.source, &e) && tw_source_enable_scan_settings(&n.source));
    assert(tw_source_enable_async(&n.source, tw_bound_async_backend()) &&
           tw_source_enable_page_queue(&n.source, n.slots, 7) &&
           tw_source_enable_stream(&n.source, tw_bound_stream_backend()));
    struct tw_file_backend file = {NULL, nprepare, ntemporary, nwrite};
    assert(tw_source_enable_file_transfer(&n.source, &file));
    assert(!nc(1, TWC_IDENTITY, TWC_OPENDS, &identity));
    n.source.xfer_mech = (uint16_t)method;
    if (pixel == 3)
        n.source.palette_selector = 1002;
    if (method == 1) {
        struct tw_setup_file setup = {.name = "synthetic.bmp", .format = 2};
        assert(!nc(1, TWC_SETUP_FILE, TWC_SET, &setup));
    }
}
static uint16_t ne(void) {
    struct tw_ui ui = {0, 1, (void *)(uintptr_t)50};
    return nc(1, TWC_UI, TWC_ENABLEDS, &ui);
}
static void nw(void) {
    struct {
        void *window;
        uint32_t message;
        uintptr_t session;
        intptr_t generation;
    } message = {NULL, 0x108a, n.source.session_generation, (intptr_t)n.source.async_generation};
    struct tw_event event = {&message, 0x5a5a};
    assert(nc(1, TWC_EVENT, TWC_PROCESSEVENT, &event) == TWC_NOTDSEVENT && event.message == 0x5a5a);
}
static void np(uint16_t msg, unsigned count) {
    struct tw_pending p = {0x4242, 0xa5a5a5a5};
    assert(!nc(1, TWC_PENDING, msg, &p) && p.count == count && p.eoj == 0xa5a5a5a5);
}
static void nx(unsigned i) {
    struct tw_image_info info;
    assert(!nc(2, TWC_IMAGE_INFO, TWC_GET, &info) && info.width == 3 && info.height == 2 &&
           info.pixel_type == (int16_t)n.pixel);
    assert(n.source.page.lease && n.source.page.data != n.expected[i] &&
           !memcmp(n.source.page.data, n.expected[i], n.source.page.bytes));
    if (n.pixel == 3)
        assert(!memcmp(&n.source.palette, &n.palettes[i], sizeof(n.source.palette)));
    if (n.pixel == 3) {
        struct tw_palette8 cache;
        assert(!nc(2, TWC_PALETTE8, TWC_GET, &cache));
        unsigned serial = n.terminal_cache ? n.terminal_cache : n.source.stream_cache_sequence;
        assert(serial && serial <= n.count && cache.count == 256 &&
               cache.colors[0].blue == (unsigned char)((serial - 1) * 43));
    }
    if (n.method == 2) {
        unsigned char data[16384];
        memset(data, 0xa5, sizeof(data));
        struct tw_image_memory x = {0};
        x.memory = (struct tw_memory){9, sizeof(data), data};
        assert(nc(2, TWC_IMAGE_MEMORY, TWC_GET, &x) == TWC_XFERDONE);
        unsigned logical = n.pixel == 0 ? 4 : n.pixel == 2 ? 9 : 3;
        for (unsigned y = 0; y < 2; y++)
            assert(!memcmp(data + y * x.bytes_per_row, n.expected[i] + y * n.source.page.stride, logical));
    } else if (n.method == 0) {
        void *dib = NULL;
        assert(nc(2, TWC_IMAGE_NATIVE, TWC_GET, &dib) == TWC_XFERDONE && dib);
        free(dib);
    } else
        assert(nc(2, TWC_IMAGE_FILE, TWC_GET, NULL) == TWC_XFERDONE);
}
static void cleanup(void) {
    if (!n.source.uncertain)
        assert(!nc(1, TWC_IDENTITY, TWC_CLOSEDS, NULL) && !n.module && !n.heap_live && n.module_frees == 1);
    else {
        unsigned attempts = n.heap_attempts, frees = n.module_frees, closes = n.close_attempts;
        assert(nc(1, TWC_IDENTITY, TWC_CLOSEDS, NULL) == TWC_FAILURE && n.heap_attempts == attempts &&
               n.module_frees == frees && n.close_attempts == closes && n.module);
        ng(12);
        struct native_handle *h = n.handles[3];
        if (h && !h->joined) {
            assert(!pthread_join(h->thread, NULL));
            h->joined = 1;
        }
    }
    for (unsigned i = 0; i < 4; i++)
        if (n.handles[i]) {
            struct native_handle *h = n.handles[i];
            if (!h->closed)
                assert(!pthread_mutex_destroy(&h->mutex) && !pthread_cond_destroy(&h->changed));
            free(h);
        }
    for (unsigned i = 0; i < 2; i++)
        if (n.critical[i]) {
            pthread_mutex_t *m;
            memcpy(&m, n.critical[i], sizeof(m));
            assert(!pthread_mutex_destroy(m));
            free(m);
        }
    for (unsigned i = 0; i < 24; i++)
        free(n.heap[i].pointer);
    assert(!pthread_mutex_destroy(&n.mutex) && !pthread_mutex_destroy(&n.heap_mutex) &&
           !pthread_cond_destroy(&n.changed));
}
int main(int argc, char **argv) {
    assert(argc == 2);
    if(!strncmp(argv[1],"preview-",8)) {
        int cancel=!strcmp(argv[1],"preview-cancel"),error=!strcmp(argv[1],"preview-error");
        ns(!strcmp(argv[1],"preview-rgb")?2:1,2,3);n.provider_error=(unsigned)error;
        n.source.settings_job=TWC_SETTINGS_PREVIEW;n.source.async_generation++;
        if(!cancel)ng(3);
        const struct tw_async_backend *backend=tw_bound_async_backend();
        assert(!backend->start(backend->context,&n.source,(void *)(uintptr_t)50));
        if(cancel)na(1,0);else na(0,1);
        const struct tw_source *snapshot=NULL;
        uint16_t cc=backend->collect(backend->context,cancel?1:2,&snapshot);
        assert(cc==(cancel?TWC_ACQUIRE_CANCEL:error?TWC_CC_NODS:0) && snapshot && !n.module_frees);
        if(cancel || error)assert(!snapshot->page.data && !snapshot->pending_count && !n.heap_live);
        else {
            assert(snapshot->pending_count==2 && n.heap_live==3);
            for(unsigned i=0;i<3;i++) {
                struct tw_page page=i?snapshot->pending_pages[i-1].page:snapshot->page;
                struct tw_rect_mils region;
                assert(!tw_bound_preview_region(&page,&region) && region.right==20+i && region.bottom==13+i);
                assert(page.bytes==2*page.stride && !memcmp(page.data,n.expected[i],page.bytes));
                assert(!tw_bound_release(NULL,&page));
            }
            memset(n.slots,0,sizeof(n.slots));
        }
        assert(!backend->finish(backend->context) && !n.heap_live && !n.module);
        n.source.settings_job=0;cleanup();
        printf("%s native bound stream ownership passed\n",argv[1]);return 0;
    }
    if (!strcmp(argv[1], "matrix")) {
        unsigned flows = 0;
        for (unsigned pixel = 0; pixel < 4; pixel++)
            for (unsigned method = 0; method < 3; method++)
                for (unsigned queued = 0; queued < 2; queued++) {
                    ns(pixel, method, 3);
                    n.queued = queued;
                    assert(!ne());
                    na(queued ? 3 : 1, 0);
                    nw();
                    assert(n.ready == 1);
                    for (unsigned i = 0; i < 3; i++) {
                        if (!queued && i)
                            na(i + 1, 0);
                        nx(i);
                        if (i == 2) {
                            ng(3);
                            na(0, 1);
                        }
                        np(TWC_ENDXFER, i == 2 ? 0 : 65535);
                        if (!queued)
                            ng(i + 1);
                    }
                    assert(!n.heap_live && !n.module && n.heap_frees == 3 && n.closes == 4 && n.cs_frees == 2);
                    cleanup();
                    flows++;
                }
        printf("%u native bound stream ownership flows passed\n", flows);
        return 0;
    }
    ns(!strcmp(argv[1], "cache-error") ? 3 : 1, !strcmp(argv[1], "byte-budget") ? 0 : 2,
       !strcmp(argv[1], "backpressure") ? 12 : 3);
    n.queued = !strcmp(argv[1], "backpressure") || !strcmp(argv[1], "byte-budget") || !strcmp(argv[1], "cache-error");
    if (!strcmp(argv[1], "cache-error")) {
        n.fail_allocation_at = 3;
        n.terminal_cache = 3;
    }
    n.large = !strcmp(argv[1], "byte-budget");
    if (!strncmp(argv[1], "event-fail-", 11))
        n.fail_event = (unsigned)atoi(argv[1] + 11);
    if (!strncmp(argv[1], "critical-fail-", 14))
        n.fail_cs = (unsigned)atoi(argv[1] + 14);
    n.fail_thread = !strcmp(argv[1], "thread-fail");
    n.fail_alloc = !strcmp(argv[1], "heap-fail");
    n.fail_post = !strcmp(argv[1], "post-fail");
    n.fail_module = !strcmp(argv[1], "module-fail");
    n.provider_error = !strcmp(argv[1], "provider-error");
    n.fail_set = !strcmp(argv[1], "signal-changed")  ? 1
                 : !strcmp(argv[1], "signal-space")  ? 2
                 : !strcmp(argv[1], "signal-cancel") ? 3
                                                     : 0;
    n.fail_reset = !strcmp(argv[1], "reset-changed");
    n.hold_start = n.fail_reset;
    n.fail_close = !strcmp(argv[1], "close-changed")  ? 1
                   : !strcmp(argv[1], "close-space")  ? 2
                   : !strcmp(argv[1], "close-cancel") ? 3
                   : !strcmp(argv[1], "close-thread") ? 4
                                                      : 0;
    unsigned startup = n.fail_event || n.fail_cs || n.fail_thread;
    uint16_t enabled = ne();
    if (startup)
        assert(enabled == TWC_FAILURE && !n.source.uncertain && !n.module && !n.heap_live);
    else if (n.fail_reset) {
        struct tw_pending p = {42, 0x12345678};
        assert(!enabled && nc(1, TWC_PENDING, TWC_GET, &p) == TWC_FAILURE && n.source.uncertain && p.count == 42 &&
               p.eoj == 0x12345678);
    } else if (n.fail_set == 1) {
        assert(!enabled);
        na(0, 1);
        nw();
        assert(n.source.uncertain && !n.heap_live);
    } else if (n.fail_alloc || n.fail_post) {
        assert(!enabled);
        na(0, 1);
        nw();
        if (n.fail_post)
            nx(0);
    } else if (n.terminal_cache) {
        na(0, 1);
        assert(!WaitForSingleObject(n.handles[3], 5000));
        nw();
        assert(n.source.async_error == TWC_CC_LOWMEMORY && !n.source.uncertain && n.produced == 2);
        nx(0);
        np(TWC_ENDXFER, 1);
        nx(1);
        np(TWC_ENDXFER, 0);
        assert(!n.module && !n.heap_live && n.heap_frees == 2);
    } else if (!strcmp(argv[1], "backpressure")) {
        na(8, 0);
        nw();
        for (unsigned i = 0; i < 12; i++) {
            nx(i);
            if (i == 11) {
                ng(12);
                na(0, 1);
            }
            np(TWC_ENDXFER, i == 11 ? 0 : 65535);
        }
        assert(!n.heap_live && !n.module && n.heap_frees == 12);
    } else if (n.large) {
        na(2, 0);
        nw();
        assert(!pthread_mutex_lock(&n.heap_mutex));
        assert(n.heap_live == 2);
        assert(!pthread_mutex_unlock(&n.heap_mutex));
        for (unsigned i = 0; i < 3; i++) {
            struct tw_image_info info;
            assert(!nc(2, TWC_IMAGE_INFO, TWC_GET, &info) && info.width == 16384 && info.height == 2048);
            assert(n.source.page.bytes == TWC_MAX_PAGE / 2 && n.source.page.data[0] == i + 1 &&
                   n.source.page.data[n.source.page.bytes - 1] == i + 1);
            void *dib = NULL;
            assert(nc(2, TWC_IMAGE_NATIVE, TWC_GET, &dib) == TWC_XFERDONE && dib);
            free(dib);
            if (i == 2) {
                ng(3);
                na(0, 1);
            }
            np(TWC_ENDXFER, i == 2 ? 0 : 65535);
        }
        assert(!n.heap_live && !n.module && n.heap_frees == 3);
    } else {
        assert(!enabled);
        na(1, 0);
        nw();
        if (n.fail_set == 2) {
            assert(n.source.uncertain && n.heap_live == 1 && n.source.stream_update.has_page);
            cleanup();
            printf("%s native bound stream ownership passed\n", argv[1]);
            return 0;
        }
        if (n.provider_error) {
            ng(1);
            na(0, 1);
            assert(!WaitForSingleObject(n.handles[3], 5000));
        }
        nx(0);
        if (!strcmp(argv[1], "free-fail")) {
            n.fail_pointer = n.source.page.lease;
            struct tw_pending p = {0};
            assert(nc(1, TWC_PENDING, TWC_ENDXFER, &p) == TWC_FAILURE && n.source.uncertain && n.heap_attempts == 1);
        } else if (n.fail_module || n.fail_close) {
            ng(12);
            na(0, 1);
            struct tw_pending p = {0};
            if (n.fail_close >= 3)
                assert(nc(1, TWC_PENDING, TWC_RESET, &p) == TWC_FAILURE && n.source.uncertain && n.module);
            else {
                assert(!nc(1, TWC_PENDING, TWC_RESET, &p) && n.source.reset_held && !n.source.uncertain && n.module);
                assert(nc(1, TWC_PENDING, TWC_ENDXFER, &p) == TWC_FAILURE && n.source.uncertain && n.module);
            }
            if (n.fail_module)
                assert(!n.heap_live && n.module_frees == 1);
            else
                assert(!n.module_frees);
        } else if (n.fail_set == 3) {
            struct tw_pending p = {0};
            assert(nc(1, TWC_PENDING, TWC_RESET, &p) == TWC_FAILURE && n.source.uncertain && n.module);
        } else if (n.provider_error)
            np(TWC_ENDXFER, 0);
        else if (!strcmp(argv[1], "reset"))
            np(TWC_RESET, 0);
        else
            assert(!strcmp(argv[1], "close"));
    }
    cleanup();
    printf("%s native bound stream ownership passed\n", argv[1]);
    return 0;
}
