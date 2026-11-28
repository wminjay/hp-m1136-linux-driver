/* Synthetic POSIX process/mapping owner. No USB, files, device or network peer.
 * Start only in a dedicated single-application-thread executable, not ctypes in
 * an arbitrary process. One live owner per executable. Do not call these APIs
 * from signal handlers or fork unrelated users of the mapping. Zero-initialize;
 * keep owner storage until disposal. Tokens are process-local, not security IDs.
 */
#ifndef SCANNER_MAPPED_OWNER_H
#define SCANNER_MAPPED_OWNER_H
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <pthread.h>
#define MM_BYTES 8192u
#define MM_LEASES 16u
#define MM_OK 0
#define MM_PENDING 1
#define MM_STATE 2
#define MM_SYSTEM 3
#define MM_PROTOCOL 4
#define MM_ARGUMENT 5
struct mm_shared;
typedef struct mm_owner {
    uint32_t magic;
    pid_t controller, child;
    pthread_t thread;
    struct mm_shared *map;
    int fd[6];
    unsigned close_attempted, close_unknown;
    unsigned opened, readonly, failed, pending, acknowledged, held, gate_attempted;
    unsigned stop_attempted, stop_returned, reaped, status_known, disposed;
    unsigned unmap_attempted, unmap_unknown;
    int wait_status;
    uint32_t sequence, value;
    size_t ack_bytes;
    unsigned char ack[16];
    uint64_t next_lease, leases[MM_LEASES];
} mm_owner;
int mm_open(mm_owner *owner);
int mm_fill(mm_owner *owner, unsigned value, int held);
int mm_observe(mm_owner *owner, unsigned wait_ms);
int mm_release_test_gate(mm_owner *owner);
int mm_borrow(mm_owner *owner, uint64_t *lease);
int mm_copy(mm_owner *owner, uint64_t lease, size_t offset, void *out, size_t count);
int mm_return(mm_owner *owner, uint64_t lease);
/* Explicit cooperative socket EOF request, NOT a completed child exit. */
int mm_request_stop(mm_owner *owner);
/* waitpid(WNOHANG) on the exact owned pid; no kill, retry loop or timeout free. */
int mm_reap(mm_owner *owner);
/* Refuses a live/unconfirmed child or outstanding lease. Never resets owner. */
int mm_dispose(mm_owner *owner);
unsigned mm_lease_count(const mm_owner *owner);
#endif
