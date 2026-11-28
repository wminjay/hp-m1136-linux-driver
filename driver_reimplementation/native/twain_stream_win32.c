/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_stream_win32.h"
#include "scanner_capture_win32.h"
#include "scanner_win32_api.h"
#include "twain_async_win32.h"
#include "twain_palette_win32.h"
#include "twain_publication.h"
SW_IMPORT int SW_CALL InitializeCriticalSectionAndSpinCount(void *, uint32_t);
SW_IMPORT void SW_CALL EnterCriticalSection(void *);
SW_IMPORT void SW_CALL LeaveCriticalSection(void *);
SW_IMPORT void SW_CALL DeleteCriticalSection(void *);
SW_IMPORT int SW_CALL PostMessageW(void *, uint32_t, uintptr_t, intptr_t);
SW_IMPORT uint32_t SW_CALL GetTickCount(void);
/* Pointer-aligned opaque storage: Windows x86 consumes24 bytes, x64 consumes40.
 * Never copy/move an initialized object or inspect its native fields. */
struct critical {
    uintptr_t native[6];
};
struct image {
    struct image *next;
    struct tw_page page;
    struct tw_rect_mils preview_region;
    uint16_t preview_valid;
    unsigned char pixels[];
};
static struct {
    struct tw_source snapshot, preview_result;
    struct tp_channel channel;
    struct tp_slot slots[8];
    struct critical queue_lock, image_lock;
    struct image *images;
    struct tw_palette8 palette8[4];
    uint32_t cache_sequence;
    void *heap, *module, *thread, *cancel, *changed, *space, *parent;
    uint32_t bytes, started;
    uint16_t condition;
    unsigned active, uncertain, queue_live, image_live, done, bad, cancel_sent, wake_attempted, preview;
} stream;
static unsigned selected;
static void zero(void *p, size_t n) {
    unsigned char *b = p;
    for (size_t i = 0; i < n; i++)
        b[i] = 0;
}
static void copy(void *a, const void *b, size_t n) {
    unsigned char *x = a;
    const unsigned char *y = b;
    for (size_t i = 0; i < n; i++)
        x[i] = y[i];
}
static int enter(void *ctx) {
    (void)ctx;
    EnterCriticalSection(&stream.queue_lock);
    return 0;
}
static void leave(void *ctx) {
    (void)ctx;
    LeaveCriticalSection(&stream.queue_lock);
}
static void bad(void) {
    EnterCriticalSection(&stream.queue_lock);
    stream.bad = 1;
    LeaveCriticalSection(&stream.queue_lock);
}
static int is_bad(void) {
    EnterCriticalSection(&stream.queue_lock);
    int value = stream.bad != 0;
    LeaveCriticalSection(&stream.queue_lock);
    return value;
}
static int cancelled(void *ctx) {
    (void)ctx;
    uint32_t rc = WaitForSingleObject(stream.cancel, 0);
    if (!rc)
        return 1;
    if (rc == 258)
        return 0;
    bad();
    return 1;
}
static int release_image(void *ctx, const struct tw_page *page) {
    (void)ctx;
    if (!stream.image_live || !stream.queue_live || is_bad())
        return -1;
    EnterCriticalSection(&stream.image_lock);
    struct image **link = &stream.images;
    while (*link && *link != page->lease)
        link = &(*link)->next;
    struct image *image = *link;
    int failed = 1;
    if (image && page->data == image->page.data && page->bytes == image->page.bytes) {
        struct image *next = image->next;
        uint32_t bytes = image->page.bytes;
        if (HeapFree(stream.heap, 0, image)) {
            *link = next;
            stream.bytes -= bytes;
            failed = 0;
        }
    }
    LeaveCriticalSection(&stream.image_lock);
    if (failed)
        bad();
    else if (!SetEvent(stream.space))
        bad();
    return failed ? -1 : 0;
}
static uint16_t wait_space(void) {
    if (cancelled(NULL))
        return is_bad() ? TWC_ASYNC_UNCERTAIN : TWC_ACQUIRE_CANCEL;
    if (GetTickCount() - stream.started >= 180000)
        return TWC_CC_OPERATIONERROR;
    uint32_t rc = WaitForSingleObject(stream.space, 100);
    if (rc && rc != 258) {
        bad();
        return TWC_ASYNC_UNCERTAIN;
    }
    return 0;
}
static uint16_t publish(void *ctx, const struct tw_page *page, const struct tw_palette *palette, uint32_t index,
                        uint32_t sheet, uint32_t sheet_page) {
    (void)ctx;
    (void)index;
    (void)sheet;
    (void)sheet_page;
    if (!page->data || page->lease || !page->bytes || page->bytes > TWC_MAX_PAGE)
        return TWC_CC_BADVALUE;
    if (stream.preview && stream.preview_result.page.data &&
        stream.preview_result.pending_count == stream.preview_result.pending_capacity)
        return TWC_CC_LOWMEMORY;
    for (;;) {
        if (is_bad())
            return TWC_ASYNC_UNCERTAIN;
        if (cancelled(NULL))
            return is_bad() ? TWC_ASYNC_UNCERTAIN : TWC_ACQUIRE_CANCEL;
        EnterCriticalSection(&stream.image_lock);
        if (page->bytes <= TWC_MAX_PAGE - stream.bytes) {
            stream.bytes += page->bytes;
            LeaveCriticalSection(&stream.image_lock);
            break;
        }
        if (stream.preview) {
            LeaveCriticalSection(&stream.image_lock);
            return TWC_CC_LOWMEMORY; /* Joined batches cannot drain while producing. */
        }
        int reset = ResetEvent(stream.space);
        LeaveCriticalSection(&stream.image_lock);
        if (!reset) {
            bad();
            return TWC_ASYNC_UNCERTAIN;
        }
        uint16_t cc = wait_space();
        if (cc)
            return cc;
    }
    struct image *image = HeapAlloc(stream.heap, 0, sizeof(*image) + page->bytes);
    if (!image) {
        EnterCriticalSection(&stream.image_lock);
        stream.bytes -= page->bytes;
        LeaveCriticalSection(&stream.image_lock);
        return TWC_CC_LOWMEMORY;
    }
    copy(&image->page, page, sizeof(*page));
    copy(image->pixels, page->data, page->bytes);
    image->page.data = image->pixels;
    image->page.lease = image;
    image->preview_valid = stream.preview && stream.snapshot.preview_region_valid;
    image->preview_region = stream.snapshot.preview_region;
    EnterCriticalSection(&stream.image_lock);
    image->next = stream.images;
    stream.images = image;
    LeaveCriticalSection(&stream.image_lock);
    uint16_t cc;
    if (stream.preview) {
        struct tw_source *result=&stream.preview_result;
        if (!image->preview_valid)
            cc = TWC_CC_BADVALUE;
        else if (!result->page.data) {
            copy(&result->page,&image->page,sizeof(image->page));
            cc = tw_source_attach_palette(result,&result->page,palette);
            if (cc) {
                zero(&result->page,sizeof(result->page));
                zero(&result->palette,sizeof(result->palette));
            }
        } else {
            cc = tw_source_enqueue_page(result,&image->page,palette);
        }
        if (cc && release_image(NULL,&image->page))
            return TWC_ASYNC_UNCERTAIN;
        return cc;
    }
    for (;;) {
        EnterCriticalSection(&stream.queue_lock);
        cc = stream.bad ? TWC_ASYNC_UNCERTAIN : tp_publish(&stream.channel, &image->page, palette);
        int changed = 1, reset = 1;
        if (!cc) {
            copy(stream.palette8, stream.snapshot.palette8, sizeof(stream.palette8));
            stream.cache_sequence = stream.channel.sequence;
            changed = SetEvent(stream.changed);
        } else if (cc == TWC_CC_LOWMEMORY)
            reset = ResetEvent(stream.space);
        if (!changed || !reset)
            stream.bad = 1;
        LeaveCriticalSection(&stream.queue_lock);
        if (!cc) {
            if (!changed)
                return TWC_ASYNC_UNCERTAIN; /* Channel owns the lease. */
            if (!stream.wake_attempted) {
                stream.wake_attempted = 1;
                if (!PostMessageW(stream.parent, 0x108a, stream.snapshot.session_generation,
                                  (intptr_t)stream.snapshot.async_generation))
                    return TWC_CC_OPERATIONERROR;
            }
            return 0;
        }
        if (!reset)
            cc = TWC_ASYNC_UNCERTAIN;
        if (cc != TWC_CC_LOWMEMORY)
            break;
        cc = wait_space();
        if (cc)
            break;
    }
    if (release_image(NULL, &image->page))
        return TWC_ASYNC_UNCERTAIN;
    return cc;
}
static void event(void *ctx, uint32_t op, uint32_t state) {
    (void)ctx;
    (void)state;
    if (stream.preview)
        return;
    if (op != 9 && op != 24 && op != 12)
        return;
    EnterCriticalSection(&stream.queue_lock);
    if (tp_state(&stream.channel, op == 24, op == 12) || !SetEvent(stream.changed))
        stream.bad = 1;
    LeaveCriticalSection(&stream.queue_lock);
}
static uint16_t discard_preview(void) {
    struct tw_source *s=&stream.preview_result;
    if (s->page.data || s->page.lease) {
        if (release_image(NULL,&s->page))return TWC_ASYNC_UNCERTAIN;
        zero(&s->page,sizeof(s->page));zero(&s->palette,sizeof(s->palette));
    }
    while (s->pending_count) {
        struct tw_page_slot *slot=&s->pending_pages[0];
        uint32_t bytes=slot->page.bytes;
        if (release_image(NULL,&slot->page))return TWC_ASYNC_UNCERTAIN;
        for(uint32_t i=1;i<s->pending_count;i++)
            copy(&s->pending_pages[i-1],&s->pending_pages[i],sizeof(*slot));
        s->pending_count--;s->pending_bytes-=bytes;
        zero(&s->pending_pages[s->pending_count],sizeof(*slot));
    }
    return 0;
}
static uint32_t SW_CALL execute(void *ctx) {
    (void)ctx;
    const struct capture_stream sink = {NULL, publish, event, 65535, 10000, TWC_MAX_PAGE};
    stream.condition = capture_win32_acquire_stream(&stream.snapshot, &sink);
    if (stream.preview) {
        copy(stream.preview_result.palette8,stream.snapshot.palette8,sizeof(stream.snapshot.palette8));
        stream.preview_result.preview_region=stream.snapshot.preview_region;
        stream.preview_result.preview_region_valid=stream.snapshot.preview_region_valid;
    }
    EnterCriticalSection(&stream.queue_lock);
    stream.done = 1;
    /* A known failed producer cannot supply later pages. This does not invent
     * protocol EndJob: ended remains false unless op12 actually arrived. */
    if (!stream.preview && stream.condition && stream.condition != TWC_ASYNC_UNCERTAIN && !stream.channel.ended &&
        tp_state(&stream.channel, 0, 0))
        stream.bad = 1;
    if (!SetEvent(stream.changed))
        stream.bad = 1;
    LeaveCriticalSection(&stream.queue_lock);
    if (!stream.wake_attempted) {
        stream.wake_attempted = 1;
        if (!PostMessageW(stream.parent, 0x108a, stream.snapshot.session_generation,
                          (intptr_t)stream.snapshot.async_generation))
            stream.condition = TWC_CC_OPERATIONERROR;
    }
    if (stream.preview && stream.condition && stream.condition!=TWC_ASYNC_UNCERTAIN &&
        !is_bad() && discard_preview())
        stream.condition=TWC_ASYNC_UNCERTAIN;
    return 0;
}
static uint16_t close_resources(void) {
    void **handles[] = {&stream.changed, &stream.space};
    for (unsigned i = 0; i < 2; i++)
        if (*handles[i]) {
            if (!CloseHandle(*handles[i])) {
                stream.uncertain = 1;
                return TWC_ASYNC_UNCERTAIN;
            }
            *handles[i] = NULL;
        }
    if (stream.image_live) {
        DeleteCriticalSection(&stream.image_lock);
        stream.image_live = 0;
    }
    if (stream.queue_live) {
        DeleteCriticalSection(&stream.queue_lock);
        stream.queue_live = 0;
    }
    return 0;
}
static uint16_t unload(void) {
    if (stream.module) {
        if (!FreeLibrary(stream.module)) {
            stream.uncertain = 1;
            return TWC_ASYNC_UNCERTAIN;
        }
        stream.module = NULL;
    }
    return 0;
}
static uint16_t rollback(void) {
    if (!capture_win32_idle() || tw_palette_win32_uncertain()) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    if (close_resources())
        return TWC_ASYNC_UNCERTAIN;
    zero(&stream.snapshot, sizeof(stream.snapshot));
    zero(&stream.preview_result,sizeof(stream.preview_result));
    return unload() ? TWC_ASYNC_UNCERTAIN : TWC_CC_LOWMEMORY;
}
static uint16_t start_stream(const struct tw_source *source, void *parent) {
    if (stream.active || stream.uncertain || stream.module || stream.images || stream.bytes)
        return TWC_ASYNC_UNCERTAIN;
    if (!GetModuleHandleExW(4, (const uint16_t *)(uintptr_t)execute, &stream.module)) {
        if (stream.module) {
            stream.uncertain = 1;
            return TWC_ASYNC_UNCERTAIN;
        }
        return TWC_CC_OPERATIONERROR;
    }
    if (!stream.module) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    copy(&stream.snapshot, source, sizeof(*source));
    stream.snapshot.state = 4;
    stream.snapshot.acquiring = 1;
    stream.snapshot.async_pending = 0;
    stream.snapshot.acquire_control.context = NULL;
    stream.snapshot.acquire_control.cancelled = cancelled;
    stream.preview = source->settings_job == TWC_SETTINGS_PREVIEW;
    if (stream.preview)copy(&stream.preview_result,&stream.snapshot,sizeof(stream.snapshot));
    stream.condition = 0;
    stream.cancel_sent = stream.done = stream.bad = stream.wake_attempted = 0;
    stream.cache_sequence = 0;
    stream.parent = parent;
    stream.heap = GetProcessHeap();
    if (!stream.heap)
        return rollback();
    if (!InitializeCriticalSectionAndSpinCount(&stream.queue_lock, 0))
        return rollback();
    stream.queue_live = 1;
    if (!InitializeCriticalSectionAndSpinCount(&stream.image_lock, 0))
        return rollback();
    stream.image_live = 1;
    stream.changed = CreateEventW(NULL, 1, 0, NULL);
    stream.space = CreateEventW(NULL, 1, 0, NULL);
    if (!stream.changed || !stream.space)
        return rollback();
    const struct tp_guard guard = {NULL, enter, leave};
    if (tp_initialize(&stream.channel, stream.slots, 8, &guard, source->owner, source->session_generation,
                      source->async_generation, release_image, NULL))
        return rollback();
    stream.cancel = CreateEventW(NULL, 1, 0, NULL);
    if (!stream.cancel)
        return rollback();
    stream.active = 1;
    stream.started = GetTickCount();
    uint32_t id = 0;
    stream.thread = CreateThread(NULL, 0x100000, execute, NULL, 0, &id);
    if (!stream.thread) {
        if (!CloseHandle(stream.cancel)) {
            stream.uncertain = 1;
            return TWC_ASYNC_UNCERTAIN;
        }
        stream.cancel = NULL;
        stream.active = 0;
        return rollback();
    }
    return 0;
}
static uint16_t cancel_stream(void) {
    if (stream.uncertain)
        return TWC_ASYNC_UNCERTAIN;
    if (stream.active && !stream.cancel_sent) {
        if (!SetEvent(stream.cancel)) {
            stream.uncertain = 1;
            bad();
            return TWC_ASYNC_UNCERTAIN;
        }
        stream.cancel_sent = 1;
    }
    return 0;
}
static uint16_t collect_stream(int mode, const struct tw_source **snapshot) {
    if (!snapshot || !stream.active || stream.uncertain)
        return TWC_ASYNC_UNCERTAIN;
    *snapshot = NULL;
    if (mode == 1 && cancel_stream())
        return TWC_ASYNC_UNCERTAIN;
    uint32_t rc = WaitForSingleObject(stream.thread, mode ? 5000 : 0);
    if (rc == 258)
        return TWC_ASYNC_PENDING;
    if (rc || !CloseHandle(stream.thread)) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    stream.thread = NULL;
    if (!CloseHandle(stream.cancel)) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    stream.cancel = NULL;
    stream.active = 0;
    if (is_bad() || stream.condition == TWC_ASYNC_UNCERTAIN) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    *snapshot = stream.preview ? &stream.preview_result : &stream.snapshot;
    return stream.condition;
}
static uint16_t receive(void *ctx, int mode, uint32_t room, uint32_t after, struct tw_stream_update *out) {
    (void)ctx;
    if (stream.uncertain || !stream.queue_live)
        return TWC_ASYNC_UNCERTAIN;
    for (;;) {
        EnterCriticalSection(&stream.queue_lock);
        uint16_t cc = stream.bad ? TWC_ASYNC_UNCERTAIN : tp_receive(&stream.channel, room, out);
        if (!cc && stream.cache_sequence) {
            out->cache_valid = 1;
            out->cache_sequence = stream.cache_sequence;
            copy(out->palette8, stream.palette8, sizeof(out->palette8));
        }
        if (!cc && out->has_page && !SetEvent(stream.space)) {
            stream.bad = 1;
            cc = TWC_ASYNC_UNCERTAIN;
        }
        unsigned done = stream.done;
        if (cc || !mode || out->has_page || out->revision != after || out->ended || out->waiting || done) {
            LeaveCriticalSection(&stream.queue_lock);
            if (!cc && mode && done && stream.active && !out->has_page && !out->waiting) {
                uint32_t rc = WaitForSingleObject(stream.thread, 5000);
                if (rc == 258) {
                    zero(out, sizeof(*out));
                    return TWC_ASYNC_PENDING;
                }
                if (rc) {
                    bad();
                    return TWC_ASYNC_UNCERTAIN;
                }
            }
            return cc;
        }
        int reset = ResetEvent(stream.changed);
        LeaveCriticalSection(&stream.queue_lock);
        if (!reset) {
            bad();
            return TWC_ASYNC_UNCERTAIN;
        }
        uint32_t rc = WaitForSingleObject(stream.changed, 5000);
        if (rc == 258) {
            zero(out, sizeof(*out));
            return TWC_ASYNC_PENDING;
        }
        if (rc) {
            bad();
            return TWC_ASYNC_UNCERTAIN;
        }
    }
}
static uint16_t discard(void *ctx) {
    (void)ctx;
    if (stream.active || stream.uncertain || !stream.queue_live)
        return TWC_ASYNC_UNCERTAIN;
    uint16_t cc = tp_discard(&stream.channel);
    return is_bad() ? TWC_ASYNC_UNCERTAIN : cc;
}
static uint16_t finish_stream(void) {
    if (stream.active || stream.uncertain)
        return TWC_ASYNC_UNCERTAIN;
    if (!stream.module)
        return 0;
    if (!capture_win32_idle() || tw_palette_win32_uncertain() || is_bad()) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    int idle = 0;
    if (tp_idle(&stream.channel, &idle) || !idle) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    EnterCriticalSection(&stream.image_lock);
    int images = stream.images != NULL || stream.bytes != 0;
    LeaveCriticalSection(&stream.image_lock);
    if (images) {
        stream.uncertain = 1;
        return TWC_ASYNC_UNCERTAIN;
    }
    if (close_resources())
        return TWC_ASYNC_UNCERTAIN;
    zero(&stream.snapshot, sizeof(stream.snapshot));
    zero(&stream.preview_result,sizeof(stream.preview_result));
    return unload();
}
static uint16_t start(void *ctx, const struct tw_source *source, void *parent) {
    (void)ctx;
    selected = source->stream_active != 0 || source->settings_job == TWC_SETTINGS_PREVIEW;
    const struct tw_async_backend *legacy = tw_async_win32_backend();
    return selected ? start_stream(source, parent) : legacy->start(legacy->context, source, parent);
}
static uint16_t collect(void *ctx, int mode, const struct tw_source **out) {
    (void)ctx;
    const struct tw_async_backend *legacy = tw_async_win32_backend();
    return selected ? collect_stream(mode, out) : legacy->collect(legacy->context, mode, out);
}
static uint16_t finish(void *ctx) {
    (void)ctx;
    const struct tw_async_backend *legacy = tw_async_win32_backend();
    uint16_t cc = selected ? finish_stream() : legacy->finish(legacy->context);
    if (!cc)
        selected = 0;
    return cc;
}
uint16_t tw_bound_request_cancel(void *ctx) { return selected ? cancel_stream() : tw_async_win32_request_cancel(ctx); }
int tw_bound_release(void *ctx, const struct tw_page *page) {
    return selected ? release_image(ctx, page) : capture_win32_release(ctx, page);
}
uint16_t tw_bound_preview_region(const struct tw_page *page,struct tw_rect_mils *out) {
    if (!page || !out)return TWC_CC_BADVALUE;
    if (!selected || !stream.preview || stream.active || stream.uncertain ||
        !stream.image_live || !stream.queue_live || is_bad())return TWC_CC_SEQERROR;
    uint16_t cc=TWC_CC_BADVALUE;
    EnterCriticalSection(&stream.image_lock);
    for (const struct image *p=stream.images;p;p=p->next)
        if (page->lease==p && page->data==p->page.data && page->bytes==p->page.bytes && p->preview_valid) {
            *out=p->preview_region;cc=0;break;
        }
    LeaveCriticalSection(&stream.image_lock);
    return cc;
}
const struct tw_async_backend *tw_bound_async_backend(void) {
    static const struct tw_async_backend backend = {NULL, start, collect, finish};
    return &backend;
}
const struct tw_stream_backend *tw_bound_stream_backend(void) {
    static const struct tw_stream_backend backend = {NULL, receive, discard};
    return &backend;
}
