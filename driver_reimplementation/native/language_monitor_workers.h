/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_WORKERS_H
#define M1136_LANGUAGE_MONITOR_WORKERS_H
#include "language_monitor_reply.h"
#include "language_monitor_system.h"
typedef uint32_t(LM_CALL *lmw_thread_proc)(void *);
LM_IMPORT void *LM_CALL CreateEventW(void *, int, int, const uint16_t *);
LM_IMPORT void *LM_CALL CreateThread(void *, size_t, lmw_thread_proc, void *,
                                     uint32_t, uint32_t *);
LM_IMPORT int LM_CALL SetThreadPriority(void *, int);
LM_IMPORT uint32_t LM_CALL WaitForSingleObject(void *, uint32_t);
LM_IMPORT int LM_CALL GetExitCodeThread(void *, uint32_t *);
LM_IMPORT int LM_CALL CloseHandle(void *);
LM_IMPORT int LM_CALL ResetEvent(void *);
LM_IMPORT void LM_CALL Sleep(uint32_t);
enum { LMW_MAGIC = 0x4c4d5731 };
/* Effects must be thread-safe, remain resident, and own their printer/cache/
 * broker references independently of the current EndDoc binding. events and
 * pending_job are supplied by this owner. Upper notify_deleting and
 * release_buffers remain required factory hooks, never success stubs. */
struct lmw_config {
  struct lmp_effects effects;
  struct lme_services upper;
  uint32_t read_seconds, poll_ms, join_ms;
};
struct lmw_control {
  uint32_t generation, job, named, wait_job, exit_after_end;
  char sync_end[32], sync_wait[32];
};
struct lmw_snapshot {
  uint32_t generation, offline, cancel_requested, exit_requested, reason, error,
      frames, batches;
  char language[64];
};
struct lmw_node;
/* Lifecycle entry points are serialized by the caller. Only the native
 * reader touches reply; control/snapshot/queue are protected by cs. Threads
 * borrow the immutable lower ReadPort and port handle. Keep the lower owner,
 * callbacks and code resident until both thread handles are joined/closed.
 * No TerminateThread. A timed-out/failed join retains all live resources;
 * Join may observe that same handle again without replaying port I/O.
 */
struct lmw_state {
  uint32_t magic, cs_owned, port_ref, reader_close_failed, queue_close_failed,
      event_close_failed;
  _Atomic(uint32_t) blocked, last_error, reader_stop, queue_stop, reader_exited,
      queue_exited, priority_failures;
  struct lmn_cs cs;
  struct lmn_port *port;
  int(LM_CALL *read_port)(void *, void *, uint32_t, uint32_t *);
  void *lower_port;
  void *done, *sync, *wake, *reader, *queue_thread;
  uint32_t reader_id, queue_id;
  struct lmw_config config;
  struct lmw_control control;
  struct lmw_snapshot snapshot;
  struct lmp_state reply;
  uint32_t reader_generation, pending_events, event_failed;
  struct lmw_node *head, *tail, *inflight, *failed;
  uint32_t queued, completed, draining, seen_job, seen_code, bound_deferred;
  struct lmn_state *binding;
  struct lme_state *end;
};
int LM_CALL lmw_initialize(struct lmw_state *, struct lm_state *,
                           struct lmn_port *, const struct lmw_config *);
int LM_CALL lmw_start(struct lmw_state *);
int LM_CALL lmw_join(struct lmw_state *, uint32_t);
int LM_CALL lmw_stop(struct lmw_state *, int);
int LM_CALL lmw_bind(struct lmw_state *, struct lmn_state *, struct lme_state *,
                     struct lms_state *, const char *);
int LM_CALL lmw_unbind(struct lmw_state *);
int LM_CALL lmw_finish(struct lmw_state *);
int LM_CALL lmw_snapshot(struct lmw_state *, struct lmw_snapshot *);
int LM_CALL lmw_close(struct lmw_state *);
#endif
