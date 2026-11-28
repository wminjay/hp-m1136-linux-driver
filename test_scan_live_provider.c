/* SPDX-License-Identifier: GPL-2.0-or-later. Actual Win32 capture/USB/parser/
 * transform code behind memory Win32 APIs. No device or real file access. */
#include <stddef.h>
static int provider_write_hook(void);
static int provider_alloc_hook(size_t);
static int provider_free_hook(void *);
#define CAPTURE_WRITE_HOOK() provider_write_hook()
#define CAPTURE_ALLOC_HOOK(size) provider_alloc_hook(size)
#define CAPTURE_FREE_HOOK(p) provider_free_hook(p)
#define main retained_fixture_main
#include "test_capture_win32.c"
#undef main
#include <pthread.h>
#include <time.h>
struct saved_page {
    struct tw_page page;
    struct tw_palette palette;
    unsigned char *pixels;
    unsigned index, sheet, sheet_page;
};
static struct {
    struct tw_source owner;
    struct saved_page saved[4];
    unsigned count, index, stream, pages, events[64], event_count, last_event, extra, empty;
    unsigned failure, processing_allocs, free_attempts, ended, threaded, checkpoint, grant;
    pthread_mutex_t mutex;
    pthread_cond_t changed;
    pthread_t thread;
    uint16_t condition;
} provider;
static int provider_write_hook(void) {
    if (!provider.count)
        return 0; /* Delegated full bound-frontend regression. */
    if (f.await_settings || f.size != 32)
        return 0;
    unsigned op = get(f.buffer + 4);
    if (op == 3 && provider.stream) {
        f.stream_cancel_commands++;
        append(3, NULL, 0);
        return 1;
    }
    if (op != 2)
        return 0;
    assert(f.offset == f.queued);
    f.offset = f.queued = 0;
    f.starts++;
    append(2, NULL, 0);
    append(9, f.settings, 100);
    unsigned count = provider.stream ? provider.count : 1;
    for (unsigned i = 0; i < count; i++) {
        if (!(i % 2))
            append(10, NULL, 0);
        append(11, NULL, 0);
        unsigned index = provider.stream ? i : provider.index;
        if (!provider.empty) {
            unsigned width = 3 + index, height = 2 + index, stride = width + 1,
                     components = f.selected_pixel == 1 ? 1 : 3, bytes = stride * height * components;
            unsigned char image[1024] = {0};
            put(image, f.selected_pixel == 1 ? 6 : 10);
            put(image + 12, 1);
            put(image + 16, width);
            put(image + 20, stride);
            for (unsigned y = 0; y < height; y++)
                for (unsigned x = 0; x < stride; x++)
                    for (unsigned c = 0; c < components; c++)
                        image[24 + y * stride * components +
                              (components == 1 ? 0
                                               : (c == 0   ? 1
                                                  : c == 1 ? 2
                                                           : 0) *
                                                     stride) +
                              x] = (unsigned char)(index * 53 + x * 31 + y * 79 + c * 47);
            append(5, image, 24 + bytes);
        }
        append(14, NULL, 0);
        if (i % 2 || i + 1 == count) {
            append(13, NULL, 0);
            if (provider.extra)
                append(24, NULL, 0);
        }
    }
    append(12, NULL, 0);
    return 1;
}
static int provider_alloc_hook(size_t bytes) {
    (void)bytes;
    if (provider.stream && provider.last_event == 14 && !provider.pages) {
        provider.processing_allocs++;
        if ((provider.failure == 1 || provider.failure == 2) && provider.processing_allocs == provider.failure)
            return 1;
    }
    return 0;
}
static int provider_free_hook(void *p) {
    (void)p;
    if (provider.failure == 5 && provider.stream && provider.last_event == 14 && provider.pages) {
        provider.free_attempts++;
        return 1;
    }
    return 0;
}
static void setup(unsigned pixel, unsigned method, unsigned variant) {
    struct tw_backend b = {0};
    tw_source_initialize(&provider.owner, &b, (struct tw_profile){(uint16_t)pixel, 150, 150});
    assert(tw_source_enable_palette8_system(&provider.owner, tw_palette_win32_backend()));
    assert(tw_source_enable_scan_settings(&provider.owner));
    struct tw_source *s = &provider.owner;
    s->state = 4;
    s->owner = 42;
    s->identity.id = 77;
    s->xfer_mech = (uint16_t)method;
    s->scan_roi = (struct tw_rect_mils){0, 0, 100, 100};
    s->palette_selector = variant == 3 ? 1004 : 1002;
    f.scenario = variant == 3 && pixel == 3 ? INDEXED : NORMAL;
    f.indexed_index = 0;
    if (variant) {
        assert(!tw_source_set_scan_edit(s, 0, 1));
        assert(!tw_source_set_scan_edit(s, 2, variant == 1 ? 73 : -100));
        assert(!tw_source_set_scan_edit(s, 4, variant == 1 ? 100 : -180));
        assert(!tw_source_set_scan_orientation(s, (uint16_t)(variant == 1 ? 5 : 3)));
        assert(!tw_source_set_scan_edit(s, 6, variant == 1 ? 200 : 50));
        if (variant >= 2) {
            assert(!tw_source_set_scan_edit(s, 10, 240));
            assert(!tw_source_set_scan_edit(s, 3, 150));
        }
        if (variant == 3)
            s->profile.x_dpi = s->profile.y_dpi = 2400;
    }
    struct tw_scan_request request;
    assert(!tw_source_scan_request(s, &request));
    f.selected_dpi = request.dpi;
    f.selected_pixel = pixel <= 1 ? 1 : 2;
    f.top = request.top;
    f.left = request.left;
    f.bottom = request.bottom;
    f.right = request.right;
    s->acquiring = 1;
}
static void save(const struct tw_page *page, const struct tw_palette *palette, unsigned index, unsigned sheet,
                 unsigned sheet_page) {
    assert(provider.pages < 4 && page->data && page->bytes);
    struct saved_page *out = &provider.saved[provider.pages++];
    out->page = *page;
    out->pixels = malloc(page->bytes);
    assert(out->pixels);
    memcpy(out->pixels, page->data, page->bytes);
    out->page.data = out->pixels;
    out->page.lease = out;
    if (palette)
        out->palette = *palette;
    out->index = index;
    out->sheet = sheet;
    out->sheet_page = sheet_page;
}
static void output(void) {
    uint32_t count = provider.pages;
    assert(fwrite(&count, 4, 1, stdout) == 1);
    for (unsigned i = 0; i < count; i++) {
        const struct saved_page *p = &provider.saved[i];
        const uint32_t fields[] = {p->index,       p->sheet,           p->sheet_page,   p->page.width,
                                   p->page.height, p->page.stride,     p->page.bytes,   p->page.x_dpi,
                                   p->page.y_dpi,  p->page.pixel_type, p->palette.count};
        assert(fwrite(fields, sizeof(fields), 1, stdout) == 1);
        assert(fwrite(p->palette.colors, 4, p->palette.count, stdout) == p->palette.count);
        assert(fwrite(p->pixels, 1, p->page.bytes, stdout) == p->page.bytes);
    }
}
#ifndef GOLD_LEGACY_ONLY
static uint16_t sink(void *ctx, const struct tw_page *page, const struct tw_palette *palette, uint32_t index,
                     uint32_t sheet, uint32_t sheet_page) {
    assert(ctx == &provider && !page->lease && !provider.ended && !f.releases && !f.closes && f.in_worker);
    if (provider.failure == 3)
        return TWC_CC_FILEWRITEERROR;
    if (provider.failure == 4)
        return TWC_ACQUIRE_CANCEL;
    if (provider.failure == 6) {
        f.scenario = PENDING_FOREVER;
        return TWC_CC_FILEWRITEERROR;
    }
    assert(index == provider.pages && sheet == index / 2 && sheet_page == index % 2);
    save(page, palette, index, sheet, sheet_page);
    if (provider.threaded) {
        assert(!pthread_mutex_lock(&provider.mutex));
        provider.checkpoint = provider.pages;
        assert(!pthread_cond_broadcast(&provider.changed));
        while (provider.grant < provider.checkpoint)
            assert(!pthread_cond_wait(&provider.changed, &provider.mutex));
        assert(!pthread_mutex_unlock(&provider.mutex));
    }
    return 0;
}
static void event(void *ctx, uint32_t op, uint32_t state) {
    assert(ctx == &provider && state <= 8 && provider.event_count < 64);
    provider.events[provider.event_count++] = op;
    provider.last_event = op;
    if (op == 12)
        provider.ended = 1;
}
static void *run_stream(void *unused) {
    (void)unused;
    f.in_worker = 1;
    struct capture_stream stream = {&provider, sink, event, provider.failure == 7 ? 1 : 4, 10000, UINT64_C(1) << 32};
    provider.condition = capture_win32_acquire_stream(&provider.owner, &stream);
    f.in_worker = 0;
    return NULL;
}
static void acquire_stream(void) {
    provider.stream = 1;
    if (provider.threaded) {
        assert(!pthread_mutex_init(&provider.mutex, NULL) && !pthread_cond_init(&provider.changed, NULL));
        assert(!pthread_create(&provider.thread, NULL, run_stream, NULL));
        for (unsigned i = 1; i <= provider.count; i++) {
            struct timespec until;
            assert(!clock_gettime(CLOCK_REALTIME, &until));
            until.tv_sec += 5;
            assert(!pthread_mutex_lock(&provider.mutex));
            while (provider.checkpoint < i)
                assert(!pthread_cond_timedwait(&provider.changed, &provider.mutex, &until));
            assert(provider.saved[i - 1].pixels && provider.saved[i - 1].page.lease == &provider.saved[i - 1] &&
                   !f.closes && !f.releases);
            provider.grant = i;
            assert(!pthread_cond_broadcast(&provider.changed));
            assert(!pthread_mutex_unlock(&provider.mutex));
        }
        assert(!pthread_join(provider.thread, NULL) && !pthread_cond_destroy(&provider.changed) &&
               !pthread_mutex_destroy(&provider.mutex));
    } else
        run_stream(NULL);
    assert(!provider.owner.page.data && !provider.owner.page.lease && !provider.owner.palette.count &&
           !provider.owner.held);
    if (provider.failure == 5 || provider.failure == 6) {
        assert(provider.condition == TWC_ASYNC_UNCERTAIN && !capture_win32_idle() && f.live);
        unsigned attempts = provider.free_attempts, calls = f.calls;
        struct capture_stream again = {&provider, sink, event, 4, 10000, UINT64_C(1) << 32};
        assert(capture_win32_acquire_stream(&provider.owner, &again) == TWC_ASYNC_UNCERTAIN && calls == f.calls &&
               attempts == provider.free_attempts);
    } else {
        uint16_t expected = provider.failure <= 2 && provider.failure ? TWC_CC_LOWMEMORY
                            : provider.failure == 3                   ? TWC_CC_FILEWRITEERROR
                            : provider.failure == 4                   ? TWC_ACQUIRE_CANCEL
                            : provider.failure == 7                   ? TWC_CC_OPERATIONERROR
                                                                      : 0;
        assert(provider.condition == expected && capture_win32_idle() && !f.live && f.releases == 1 && f.closes == 2);
        if (provider.failure)
            assert(f.stream_cancel_commands == 1);
        else {
            assert(provider.pages == (provider.empty ? 0 : provider.count) && provider.ended &&
                   !f.stream_cancel_commands);
            unsigned sheets = (provider.count + 1) / 2, new_pages = 0;
            for (unsigned i = 0; i < provider.event_count; i++)
                new_pages += provider.events[i] == 24;
            assert(new_pages == sheets * (1 + provider.extra));
        }
    }
}
#endif
#ifndef PROVIDER_TEST_ENTRY
#define PROVIDER_TEST_ENTRY main
#endif
int PROVIDER_TEST_ENTRY(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[1], "bound"))
        return retained_fixture_main(argc - 1, argv + 1);
    assert(argc == 5);
    unsigned pixel = (unsigned)atoi(argv[2]), method = (unsigned)atoi(argv[3]), variant = (unsigned)atoi(argv[4]);
    assert(pixel < 4 && method < 3 && variant < 4);
    provider.count = 3;
    provider.extra = variant & 1;
    f.stream_coalesced = variant & 1;
    if (!strcmp(argv[1], "legacy")) {
        for (unsigned i = 0; i < provider.count; i++) {
            setup(pixel, method, variant);
            provider.index = i;
            f.in_worker = 1;
            assert(!capture_win32_acquire(&provider.owner, &provider.owner.page));
            f.in_worker = 0;
            assert(f.releases == i + 1 && f.closes == 2 * (i + 1));
            save(&provider.owner.page, provider.owner.palette.count ? &provider.owner.palette : NULL, i, i / 2, i % 2);
            assert(!capture_win32_release(&provider.owner, &provider.owner.page) && capture_win32_idle() && !f.live);
        }
    } else {
#ifndef GOLD_LEGACY_ONLY
        setup(pixel, method, variant);
        if (!strncmp(argv[1], "failure-", 8))
            provider.failure = (unsigned)atoi(argv[1] + 8);
        else if (!strcmp(argv[1], "threaded"))
            provider.threaded = 1;
        else if (!strcmp(argv[1], "empty"))
            provider.empty = 1;
        else
            assert(!strcmp(argv[1], "stream"));
        acquire_stream();
#else
        assert(0);
#endif
    }
    if (!provider.failure && !provider.empty)
        output();
    for (unsigned i = 0; i < provider.pages; i++)
        free(provider.saved[i].pixels);
    if (provider.failure == 5 || provider.failure == 6)
        for (unsigned i = 0; i < 32; i++)
            free(f.allocations[i]);
    return 0;
}
