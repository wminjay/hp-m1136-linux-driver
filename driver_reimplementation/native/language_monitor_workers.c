/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_workers.h"
#if defined(_WIN32) && !defined(LM_TEST_API)
LM_IMPORT int __cdecl rand(void);
#else
#include <stdlib.h>
#endif
struct lmw_node {
  struct lmw_node *next;
  uint32_t command, ready;
  struct lmn_state completion;
};
static void zero(void *p, size_t n) {
  unsigned char *d = p;
  for (size_t i = 0; i < n; i++)
    d[i] = 0;
}
static void copy(void *p, const void *q, size_t n) {
  unsigned char *d = p;
  const unsigned char *s = q;
  for (size_t i = 0; i < n; i++)
    d[i] = s[i];
}
static int error(struct lmw_state *w, uint32_t code, int fatal) {
  if (w) {
    w->last_error = code;
    if (fatal)
      w->blocked = 1;
  }
  SetLastError(code);
  return 0;
}
static int valid(struct lmw_state *w) {
  if (!w || w->magic != LMW_MAGIC) {
    SetLastError(87);
    return 0;
  }
  return 1;
}
static void port_ref(struct lmw_state *w, int add) {
  EnterCriticalSection(&w->port->cs);
  if (add)
    w->port->active++;
  else
    w->port->active--;
  LeaveCriticalSection(&w->port->cs);
}
static int wake(struct lmw_state *w) {
  return SetEvent(w->wake) ? 1 : error(w, GetLastError(), 1);
}
static void controls_locked(struct lmw_state *w) {
  struct lmp_state *p = &w->reply;
  struct lmw_control *c = &w->control;
  if (w->reader_generation != c->generation)
    p->cancel_requested = 0;
  w->reader_generation = c->generation;
  p->current_job = c->job;
  p->named_job = c->named;
  p->wait_job = c->wait_job;
  p->stop_after_end = c->exit_after_end;
  copy(p->sync_end, c->sync_end, 32);
  copy(p->sync_wait, c->sync_wait, 32);
}
/* Only the reader calls this. Publish before signaling EndDoc's events. */
static void publish_reader(struct lmw_state *w) {
  struct lmp_state *p = &w->reply;
  EnterCriticalSection(&w->cs);
  w->snapshot.generation = w->reader_generation;
  w->snapshot.offline = p->offline;
  w->snapshot.cancel_requested = p->cancel_requested;
  w->snapshot.exit_requested = p->exit_requested;
  w->snapshot.reason = p->run_reason;
  w->snapshot.error = p->last_error;
  w->snapshot.frames = p->frames;
  w->snapshot.batches = p->batches;
  copy(w->snapshot.language, p->language, 64);
  if (!w->event_failed) {
    uint32_t bits = w->pending_events;
    w->pending_events = 0;
    if (((bits & LMP_DONE) && !SetEvent(w->done)) ||
        ((bits & LMP_SYNC) && !SetEvent(w->sync))) {
      w->event_failed = 1;
      w->pending_events = bits;
      error(w, GetLastError(), 1);
    }
  }
  LeaveCriticalSection(&w->cs);
}
static int input_read(void *ctx, void *buffer, uint32_t n, uint32_t *actual) {
  struct lmw_state *w = ctx;
  int ok = w->read_port(w->lower_port, buffer, n, actual);
  uint32_t code = GetLastError();
  EnterCriticalSection(&w->cs);
  controls_locked(w);
  LeaveCriticalSection(&w->cs);
  SetLastError(code);
  return ok;
}
static uint32_t input_error(void *ctx) {
  (void)ctx;
  return GetLastError();
}
static uint32_t input_tick(void *ctx) {
  publish_reader(ctx);
  return GetTickCount();
}
static void input_sleep(void *ctx, uint32_t ms) {
  (void)ctx;
  Sleep(ms);
}
static int input_stop(void *ctx) {
  struct lmw_state *w = ctx;
  return w->reader_stop || w->blocked;
}
#define FORWARD(name, args, call)                                              \
  static int reply_##name args {                                               \
    struct lmw_state *w = ctx;                                                 \
    return w->config.effects.name call;                                        \
  }
FORWARD(read_setting, (void *ctx, const char *key, uint32_t *value),
        (w->config.effects.context, key, value))
FORWARD(write_setting, (void *ctx, const char *key, uint32_t value),
        (w->config.effects.context, key, value))
FORWARD(notify,
        (void *ctx, uint32_t category, uint32_t event, const void *p,
         uint32_t n),
        (w->config.effects.context, category, event, p, n))
FORWARD(online, (void *ctx, int online), (w->config.effects.context, online))
FORWARD(deleting, (void *ctx), (w->config.effects.context))
FORWARD(status, (void *ctx, uint32_t severity, uint32_t mask),
        (w->config.effects.context, severity, mask))
FORWARD(store_report,
        (void *ctx, const char *section, const void *p, uint32_t n),
        (w->config.effects.context, section, p, n))
FORWARD(class_hook, (void *ctx, const char *p, uint32_t n),
        (w->config.effects.context, p, n))
FORWARD(status_gate, (void *ctx), (w->config.effects.context))
#undef FORWARD
static int reply_events(void *ctx, uint32_t bits) {
  struct lmw_state *w = ctx;
  w->pending_events |= bits;
  return 1;
}
static int reply_pending_job(void *ctx, uint32_t job, uint32_t command) {
  struct lmw_state *w = ctx;
  int found = 0;
  EnterCriticalSection(&w->cs);
  for (struct lmw_node *p = w->head; p; p = p->next)
    if (p->completion.job == job) {
      if (!p->ready) {
        p->command = command;
        p->ready = 1;
      }
      found = 1;
      break;
    }
  /* A response may precede EndDoc's deferred insertion. This latch only
   * refers to the currently owned binding, never an arbitrary job id. */
  if (!found && job && job == w->control.job && !w->bound_deferred) {
    w->seen_job = job;
    w->seen_code = command;
  }
  if (found && !wake(w))
    found = -1;
  LeaveCriticalSection(&w->cs);
  return found;
}
static uint32_t LM_CALL reader_main(void *ctx) {
  struct lmw_state *w = ctx;
  struct lmp_input io = {w,          input_read,  input_error,
                         input_tick, input_sleep, input_stop};
  uint32_t code = 0;
  int ok =
      lmp_run(&w->reply, &io, w->config.read_seconds, w->config.poll_ms, &code);
  if (w->reply.blocked)
    error(w, code ? code : 5023, 1);
  publish_reader(w);
  EnterCriticalSection(&w->cs);
  if (!w->blocked) {
    w->draining = 1;
    (void)wake(w);
  }
  LeaveCriticalSection(&w->cs);
  w->reader_exited = 1;
  return ok ? 0 : 1;
}
static uint32_t LM_CALL queue_main(void *ctx) {
  struct lmw_state *w = ctx;
  for (;;) {
    EnterCriticalSection(&w->cs);
    if (w->blocked) {
      LeaveCriticalSection(&w->cs);
      w->queue_exited = 1;
      return 1;
    }
    struct lmw_node *previous = NULL, *p = w->head;
    while (p && !p->ready && !w->draining) {
      previous = p;
      p = p->next;
    }
    if (!p) {
      int stop = w->queue_stop && !w->queued;
      int reset = ResetEvent(w->wake);
      LeaveCriticalSection(&w->cs);
      if (!reset) {
        error(w, GetLastError(), 1);
        break;
      }
      if (stop)
        break;
      if (WaitForSingleObject(w->wake, UINT32_MAX) != 0) {
        error(w, GetLastError(), 1);
        break;
      }
      continue;
    }
    if (!p->ready)
      p->command = 5;
    if (previous)
      previous->next = p->next;
    else
      w->head = p->next;
    if (w->tail == p)
      w->tail = previous;
    p->next = NULL;
    w->inflight = p;
    uint32_t command = p->command;
    LeaveCriticalSection(&w->cs);
    if (!lmn_complete(&p->completion, command)) {
      EnterCriticalSection(&w->cs);
      w->failed = p;
      w->inflight = NULL;
      LeaveCriticalSection(&w->cs);
      error(w, GetLastError(), 1);
      break;
    }
    if (LocalFree(p)) {
      EnterCriticalSection(&w->cs);
      w->failed = p;
      w->inflight = NULL;
      LeaveCriticalSection(&w->cs);
      error(w, GetLastError(), 1);
      break;
    }
    port_ref(w, 0);
    EnterCriticalSection(&w->cs);
    w->inflight = NULL;
    w->queued--;
    w->completed++;
    LeaveCriticalSection(&w->cs);
  }
  w->queue_exited = 1;
  return w->blocked ? 1 : 0;
}
static int snapshot_end(struct lmw_state *w, struct lme_state *e) {
  EnterCriticalSection(&w->cs);
  copy(e->language, w->snapshot.language, 64);
  if (w->snapshot.generation == w->control.generation &&
      w->snapshot.cancel_requested)
    e->stream->cancel_requested = 1;
  int blocked = w->blocked;
  LeaveCriticalSection(&w->cs);
  if (blocked)
    e->blocked = 1;
  return !blocked;
}
static int publish_end(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  if (!valid(w) || w->end != e)
    return error(w, 87, 0);
  EnterCriticalSection(&w->cs);
  w->control.wait_job = e->wait_job;
  w->control.exit_after_end = e->engine_exit;
  if (e->sync_active)
    copy(w->control.sync_end, e->sync_token, 32);
  else
    zero(w->control.sync_end, 32);
  LeaveCriticalSection(&w->cs);
  return snapshot_end(w, e);
}
static uint32_t service_wait(void *ctx, struct lme_state *e, uint32_t target,
                             uint32_t ms) {
  struct lmw_state *w = ctx;
  if (!publish_end(w, e))
    return UINT32_MAX;
  void *handle = target == LME_EVENT    ? w->done
                 : target == LME_THREAD ? w->reader
                                        : NULL;
  if (!handle) {
    error(w, 6, 0);
    return UINT32_MAX;
  }
  uint32_t result = WaitForSingleObject(handle, ms);
  (void)snapshot_end(w, e);
  return result;
}
static int service_reset(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  if (!publish_end(w, e))
    return 0;
  if (!ResetEvent(w->done))
    return error(w, GetLastError(), 1);
  EnterCriticalSection(&w->cs);
  w->control.wait_job = 0;
  w->control.exit_after_end = 0;
  LeaveCriticalSection(&w->cs);
  return 1;
}
static int service_stop(void *ctx, struct lme_state *e, int cancel) {
  struct lmw_state *w = ctx;
  if (!publish_end(w, e))
    return 0;
  int ok = lmw_stop(w, cancel);
  (void)snapshot_end(w, e);
  return ok;
}
static int service_start(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  if (!publish_end(w, e))
    return 0;
  return lmw_start(w);
}
static int service_defer(void *ctx, struct lme_state *e, uint32_t job) {
  struct lmw_state *w = ctx;
  if (!valid(w) || w->blocked || w->end != e || !w->binding ||
      w->binding->job != job || w->bound_deferred)
    return error(w, 5023, 0);
  struct lmw_node *p = LocalAlloc(0x40, sizeof(*p));
  if (!p)
    return error(w, 8, 0);
  p->completion.magic = LMN_MAGIC;
  p->completion.port = w->port;
  p->completion.job = job;
  p->command = 6;
  port_ref(w, 1);
  EnterCriticalSection(&w->cs);
  w->bound_deferred = 1;
  if (w->seen_job == job) {
    p->command = w->seen_code;
    p->ready = 1;
  }
  if (w->tail)
    w->tail->next = p;
  else
    w->head = p;
  w->tail = p;
  w->queued++;
  int ok = wake(w);
  LeaveCriticalSection(&w->cs);
  return ok;
}
static int service_notify(void *ctx, struct lme_state *e, uint32_t job) {
  struct lmw_state *w = ctx;
  return w->config.upper.notify_deleting(w->config.upper.context, e, job);
}
static int service_release(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  return w->config.upper.release_buffers(w->config.upper.context, e);
}
static int service_readback(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  return w->config.upper.readback(w->config.upper.context, e);
}
static int service_shared(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  return w->config.upper.shared_end(w->config.upper.context, e);
}
static int service_hook(void *ctx, struct lme_state *e) {
  struct lmw_state *w = ctx;
  return w->config.upper.end_hook(w->config.upper.context, e);
}
static uint32_t service_random(void *ctx, struct lme_state *e) {
  (void)ctx;
  (void)e;
  return (uint32_t)rand();
}
int LM_CALL lmw_initialize(struct lmw_state *w, struct lm_state *base,
                           struct lmn_port *port, const struct lmw_config *c) {
  if (!w || !base || base->magic != LM_MAGIC || !base->port_owned ||
      !base->lower.read || base->blocked || !port ||
      port->magic != LMN_PORT_MAGIC || port->blocked || !c ||
      !c->effects.read_setting || !c->effects.write_setting ||
      !c->effects.notify || !c->effects.online || !c->effects.deleting ||
      !c->effects.status || !c->effects.store_report ||
      !c->upper.notify_deleting || !c->upper.release_buffers) {
    SetLastError(87);
    return 0;
  }
  if (w->magic || w->cs_owned || w->reader || w->queue_thread || w->blocked)
    return error(w, 5023, 0);
  zero(w, sizeof(*w));
  atomic_init(&w->blocked, 0);
  atomic_init(&w->last_error, 0);
  atomic_init(&w->reader_stop, 0);
  atomic_init(&w->queue_stop, 0);
  atomic_init(&w->reader_exited, 1);
  atomic_init(&w->queue_exited, 1);
  atomic_init(&w->priority_failures, 0);
  copy(&w->config, c, sizeof(*c));
  if (!w->config.join_ms)
    w->config.join_ms = 5000;
  w->port = port;
  w->read_port = base->lower.read;
  w->lower_port = base->port;
  if (!InitializeCriticalSectionAndSpinCount(&w->cs, 0))
    return error(w, GetLastError(), 0);
  w->cs_owned = 1;
  w->magic = LMW_MAGIC;
  port_ref(w, 1);
  w->port_ref = 1;
  struct lmp_effects effects = {w,
                                reply_read_setting,
                                reply_write_setting,
                                reply_notify,
                                reply_online,
                                reply_pending_job,
                                reply_deleting,
                                reply_events,
                                reply_status,
                                reply_store_report,
                                c->effects.class_hook ? reply_class_hook : NULL,
                                c->effects.status_gate ? reply_status_gate
                                                       : NULL};
  if (!lmp_initialize(&w->reply, &effects, NULL, 0))
    return error(w, 87, 1);
  copy(w->snapshot.language, w->reply.language, 64);
  w->done = CreateEventW(NULL, 1, 0, NULL);
  if (!w->done)
    goto fail;
  w->sync = CreateEventW(NULL, 1, 0, NULL);
  if (!w->sync)
    goto fail;
  w->wake = CreateEventW(NULL, 1, 0, NULL);
  if (!w->wake)
    goto fail;
  w->queue_exited = 0;
  w->queue_thread = CreateThread(NULL, 0, queue_main, w, 0, &w->queue_id);
  if (!w->queue_thread) {
    w->queue_exited = 1;
    goto fail;
  }
  if (!SetThreadPriority(w->queue_thread, -2))
    w->priority_failures++;
  return 1;
fail: {
  uint32_t code = GetLastError();
  (void)lmw_close(w);
  return error(w, code, 0);
}
}
int LM_CALL lmw_start(struct lmw_state *w) {
  if (!valid(w) || w->blocked || w->reader || w->reader_close_failed)
    return error(w, 5023, 0);
  if (!ResetEvent(w->done) || !ResetEvent(w->sync))
    return error(w, GetLastError(), 1);
  EnterCriticalSection(&w->cs);
  w->draining = 0;
  w->reader_stop = 0;
  w->reader_exited = 0;
  w->reply.exit_requested = 0;
  w->reply.cancel_requested = 0;
  w->reply.run_reason = 0;
  w->reply.last_error = 0;
  w->pending_events = 0;
  controls_locked(w);
  LeaveCriticalSection(&w->cs);
  w->reader = CreateThread(NULL, 0, reader_main, w, 0, &w->reader_id);
  if (!w->reader) {
    w->reader_exited = 1;
    return error(w, GetLastError(), 0);
  }
  if (!SetThreadPriority(w->reader, -2))
    w->priority_failures++;
  return 1;
}
static int join_thread(struct lmw_state *w, void **handle, uint32_t *failed,
                       uint32_t ms) {
  if (!*handle)
    return 1;
  if (*failed)
    return error(w, 5023, 1);
  uint32_t result = WaitForSingleObject(*handle, ms);
  if (result != 0)
    return error(w, result == 258 ? 258 : GetLastError(), 1);
  uint32_t code = 259;
  if (!GetExitCodeThread(*handle, &code) || code == 259)
    return error(w, GetLastError(), 1);
  if (!CloseHandle(*handle)) {
    *failed = 1;
    return error(w, GetLastError(), 1);
  }
  *handle = NULL;
  return 1;
}
int LM_CALL lmw_join(struct lmw_state *w, uint32_t ms) {
  if (!valid(w))
    return 0;
  return join_thread(w, &w->reader, &w->reader_close_failed, ms);
}
int LM_CALL lmw_stop(struct lmw_state *w, int cancel) {
  if (!valid(w))
    return 0;
  if (!w->reader)
    return 1;
  if (cancel) {
    w->reader_stop = 1;
    void *module = GetModuleHandleA("KERNEL32.dll");
    typedef int(LM_CALL * fn)(void *);
    fn f = module ? (fn)GetProcAddress(module, "CancelSynchronousIo") : NULL;
    if (f && !f(w->reader) && GetLastError() != 1168)
      w->last_error = GetLastError();
  }
  return lmw_join(w, w->config.join_ms);
}
int LM_CALL lmw_snapshot(struct lmw_state *w, struct lmw_snapshot *out) {
  if (!valid(w) || !out)
    return 0;
  EnterCriticalSection(&w->cs);
  copy(out, &w->snapshot, sizeof(*out));
  LeaveCriticalSection(&w->cs);
  return 1;
}
int LM_CALL lmw_bind(struct lmw_state *w, struct lmn_state *system,
                     struct lme_state *e, struct lms_state *stream,
                     const char *suffix) {
  if (!valid(w) || w->blocked || w->binding || !stream ||
      stream->magic != LMS_MAGIC || !stream->base ||
      stream->base->port != w->lower_port ||
      stream->job.read_seconds != w->config.read_seconds ||
      (stream->job.reader_active && (!w->reader || w->reader_exited)))
    return error(w, 5023, 0);
  struct lme_services services = {0};
  services.context = w;
  services.notify_deleting = service_notify;
  services.wait = service_wait;
  services.reset = service_reset;
  services.stop_reader = service_stop;
  services.start_reader = service_start;
  services.defer = service_defer;
  services.random = service_random;
  services.release_buffers = service_release;
  services.readback = w->config.upper.readback ? service_readback : NULL;
  services.shared_end = w->config.upper.shared_end ? service_shared : NULL;
  services.end_hook = w->config.upper.end_hook ? service_hook : NULL;
  if (!lmn_configure(system, e, stream, w->port, &services, suffix))
    return 0;
  EnterCriticalSection(&w->cs);
  w->binding = system;
  w->end = e;
  w->bound_deferred = 0;
  w->seen_job = w->seen_code = 0;
  w->control.generation++;
  w->control.job = system->job;
  w->control.named = stream->job.named_job;
  w->control.wait_job = 0;
  w->control.exit_after_end = 0;
  zero(w->control.sync_end, 32);
  zero(w->control.sync_wait, 32);
  LeaveCriticalSection(&w->cs);
  e->publish_context = w;
  e->publish = publish_end;
  return snapshot_end(w, e);
}
int LM_CALL lmw_unbind(struct lmw_state *w) {
  if (!valid(w) || w->blocked || !w->binding || !w->end || !w->end->finished ||
      w->end->busy)
    return error(w, 170, 0);
  struct lme_state *e = w->end;
  /* The reader and any copied queue job belong to this port owner, not e. */
  uint32_t reader = e->reader_present, deferred = e->deferred;
  e->reader_present = 0;
  e->deferred = 0;
  if (!lmn_detach(w->binding)) {
    e->reader_present = reader;
    e->deferred = deferred;
    return 0;
  }
  e->publish = NULL;
  e->publish_context = NULL;
  EnterCriticalSection(&w->cs);
  w->binding = NULL;
  w->end = NULL;
  LeaveCriticalSection(&w->cs);
  return 1;
}
int LM_CALL lmw_finish(struct lmw_state *w) {
  if (!valid(w) || w->blocked || !w->end)
    return error(w, 5023, 0);
  if (!publish_end(w, w->end))
    return 0;
  return lme_finish(w->end);
}
int LM_CALL lmw_close(struct lmw_state *w) {
  if (!valid(w))
    return 0;
  EnterCriticalSection(&w->cs);
  int busy = w->binding || w->queued || w->inflight || w->failed;
  LeaveCriticalSection(&w->cs);
  if (busy)
    return error(w, 170, 0);
  if (!lmw_stop(w, 1))
    return 0;
  if (w->queue_thread) {
    /* queue_main inspects stop and resets this manual event under cs. Publish
     * the stop and wake under that same lock so its reset cannot erase the
     * only shutdown notification between the stop check and the wait. */
    EnterCriticalSection(&w->cs);
    w->queue_stop = 1;
    int signaled = wake(w);
    LeaveCriticalSection(&w->cs);
    if (!signaled || !join_thread(w, &w->queue_thread, &w->queue_close_failed,
                                 w->config.join_ms))
      return 0;
  }
  if (w->event_close_failed)
    return error(w, 5023, 1);
  void **events[] = {&w->done, &w->sync, &w->wake};
  for (unsigned i = 0; i < 3; i++)
    if (*events[i]) {
      if (!CloseHandle(*events[i])) {
        w->event_close_failed = 1;
        return error(w, GetLastError(), 1);
      }
      *events[i] = NULL;
    }
  DeleteCriticalSection(&w->cs);
  w->cs_owned = 0;
  if (w->port_ref) {
    port_ref(w, 0);
    w->port_ref = 0;
  }
  w->magic = 0;
  return 1;
}
