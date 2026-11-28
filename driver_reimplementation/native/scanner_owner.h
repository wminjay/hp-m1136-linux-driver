#ifndef M1136_SCANNER_OWNER_H
#define M1136_SCANNER_OWNER_H
/* Independent POSIX resource/worker ownership core. NO USB implementation.
 * Owner APIs: one controlling thread. The provider must not escape borrowed
 * memory to work which outlives the worker, including asynchronous USB submits.
 * Caller zero-initializes owner storage before init and keeps owner/provider/
 * user objects alive until explicit disposal. Never reinitialize a live owner.
 */
#include <stddef.h>
#include <stdint.h>
#include <pthread.h>

#define NS_MAX_BUFFER 65536u
#define NS_MAX_CALL_MS 30000u
#define NS_MAX_CLEANUP_CALLS 8u

enum ns_error { NS_OK, NS_ARGUMENT, NS_STATE, NS_BUSY, NS_TIMEOUT, NS_BACKEND,
                NS_CONTRACT, NS_NOMEM, NS_THREAD, NS_RESULT, NS_STALE, NS_LIMIT };
enum ns_kind { NS_CONTEXT, NS_DEVICE, NS_INTERFACE, NS_RESOURCE_COUNT };
enum ns_fact { NS_ABSENT, NS_HELD, NS_UNKNOWN };
enum ns_direction { NS_READ, NS_WRITE };

struct ns_evidence { uint64_t id; void *handle; enum ns_fact fact; int error; };
struct ns_ops {
    struct ns_evidence (*acquire)(void *,enum ns_kind,uint64_t,void *,uint32_t);
    struct ns_evidence (*release)(void *,enum ns_kind,uint64_t,void *,uint32_t);
    struct ns_evidence (*inspect)(void *,enum ns_kind,uint64_t,void *,uint32_t);
};
struct ns_resource {
    uint64_t id;
    void *handle;
    enum ns_fact fact;
    unsigned releases,inspections;
    struct ns_evidence last;
};
struct ns_transfer;
struct ns_owner {
    uint64_t magic,tag,next_id;
    int stopped,busy;
    pthread_t controller;
    struct ns_ops ops;
    void *provider;
    struct ns_resource slots[NS_RESOURCE_COUNT];
    struct ns_transfer *active;
};
struct ns_ticket { uint64_t owner,call; };
struct ns_io {
    enum ns_direction direction;
    size_t capacity;
    unsigned char *input;       /* READ only; copy out only after join. */
    const unsigned char *output;/* WRITE only; a private native copy. */
    void *cancel_cookie;
    int (*cancel_requested)(void *);
};
struct ns_work_result { int status,count_known; size_t count; };
typedef void (*ns_work)(const struct ns_io *,struct ns_work_result *,void *);
typedef int (*ns_spawn)(pthread_t *,const pthread_attr_t *,void *(*)(void *),void *);
struct ns_report {
    int callback_returned,joined,join_error,deadline_expired,cancel_requested;
    int count_valid;
    struct ns_work_result result;
};
struct ns_live { size_t transfers,buffers,receipts; };

uint64_t ns_now_ms(void);
int ns_owner_init(struct ns_owner *,const struct ns_ops *,void *);
int ns_owner_dispose(struct ns_owner *); /* Refuses any child/uncertain resource. */
int ns_acquire(struct ns_owner *,enum ns_kind,uint64_t deadline_ms);
int ns_release(struct ns_owner *,enum ns_kind,uint64_t deadline_ms);
int ns_inspect(struct ns_owner *,enum ns_kind,uint64_t deadline_ms);
const struct ns_resource *ns_resource(const struct ns_owner *,enum ns_kind);
int ns_submit(struct ns_owner *,enum ns_direction,const void *,size_t,ns_work,void *,ns_spawn,struct ns_ticket *);
int ns_request_cancel(struct ns_owner *,struct ns_ticket); /* Cooperative host flag, not protocol CANCEL. */
int ns_observe(struct ns_owner *,struct ns_ticket,uint64_t deadline_ms,struct ns_report *);
int ns_copy_read(struct ns_owner *,struct ns_ticket,void *,size_t,size_t *);
int ns_retire(struct ns_owner *,struct ns_ticket); /* Explicitly destroys data; caller must first preserve it. */
struct ns_live ns_debug_live(void);
int ns_debug_wait_empty(uint64_t deadline_ms);
#endif
