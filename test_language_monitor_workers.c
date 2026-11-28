/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads, synthetic
 * Win32/port APIs only. */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_workers.h"
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
struct object {
  unsigned type, manual, signaled, joined;
  uint32_t code, id;
  pthread_t thread;
  pthread_mutex_t mutex;
  pthread_cond_t cv;
  lmw_thread_proc fn;
  void *arg;
  _Atomic unsigned canceled;
};
static _Thread_local uint32_t last_error;
static _Thread_local struct object *current_thread;
static struct {
  struct lmw_state worker;
  struct lmn_port port;
  struct lmn_state system;
  struct lme_state end;
  struct lms_state stream;
  struct lm_state base;
  struct object *objects[512];
  unsigned objects_n;
  void *allocations[256];
  unsigned allocations_n;
  pthread_mutex_t *sections[16];
  unsigned sections_n;
  pthread_mutex_t mutex;
  pthread_cond_t cv;
  char input[64][4096];
  unsigned input_n[64], input_first, input_count;
  _Atomic unsigned events, threads, closes, allocs, frees, priorities, reads,
      writes, notifies, settings, spool_closes, base_ends, borrowed_jobs,
      cancels, reg_writes;
  _Atomic unsigned event_fail, thread_fail, close_fail, alloc_fail, free_fail,
      priority_fail, wait_fail, exit_fail, cancel_missing, cancel_fail;
  _Atomic unsigned pending, auto_end, early_end, echo, read_error, read_over,
      hang_read, notify_fatal;
  _Atomic(void *) set_fail, reset_fail;
  unsigned command_n;
  uint32_t commands[32], jobs[32];
  unsigned printers_n;
  struct {
    unsigned alive;
  } printers[64];
  int lower_marker, borrowed_marker;
  void *all_done;
} h;
uint32_t GetLastError(void) { return last_error; }
void SetLastError(uint32_t code) { last_error = code; }
uint32_t GetCurrentThreadId(void) {
  return current_thread ? current_thread->id : 1;
}
uint32_t GetTickCount(void) {
  struct timespec t;
  assert(!clock_gettime(CLOCK_MONOTONIC, &t));
  return (uint32_t)((uint64_t)t.tv_sec * 1000 + (uint32_t)t.tv_nsec / 1000000);
}
void GetLocalTime(struct lms_time *t) {
  memset(t, 0, sizeof(*t));
  t->year = 2026;
  t->month = 11;
  t->day = 26;
}
void Sleep(uint32_t ms) {
  struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000};
  while (nanosleep(&t, &t) && errno == EINTR) {
  }
}
static struct object *object(unsigned type) {
  struct object *p = calloc(1, sizeof(*p));
  assert(p);
  p->type = type;
  assert(!pthread_mutex_init(&p->mutex, NULL) &&
         !pthread_cond_init(&p->cv, NULL));
  atomic_init(&p->canceled, 0);
  assert(!pthread_mutex_lock(&h.mutex));
  assert(h.objects_n < 512);
  h.objects[h.objects_n++] = p;
  assert(!pthread_mutex_unlock(&h.mutex));
  return p;
}
void *CreateEventW(void *security, int manual, int initial,
                   const uint16_t *name) {
  assert(!security && !name && manual == 1);
  unsigned n = ++h.events;
  if (h.event_fail == n) {
    last_error = 8;
    return NULL;
  }
  struct object *p = object(1);
  p->manual = (unsigned)manual;
  p->signaled = (unsigned)initial;
  return p;
}
int SetEvent(void *handle) {
  struct object *p = handle;
  assert(p && p->type == 1);
  if (h.set_fail == handle) {
    last_error = 6;
    return 0;
  }
  assert(!pthread_mutex_lock(&p->mutex));
  p->signaled = 1;
  assert(!pthread_cond_broadcast(&p->cv) && !pthread_mutex_unlock(&p->mutex));
  return 1;
}
int ResetEvent(void *handle) {
  struct object *p = handle;
  assert(p && p->type == 1);
  if (h.reset_fail == handle) {
    last_error = 6;
    return 0;
  }
  assert(!pthread_mutex_lock(&p->mutex));
  p->signaled = 0;
  assert(!pthread_mutex_unlock(&p->mutex));
  return 1;
}
static void *thread_entry(void *arg) {
  struct object *p = arg;
  current_thread = p;
  uint32_t code = p->fn(p->arg);
  assert(!pthread_mutex_lock(&p->mutex));
  p->code = code;
  p->signaled = 1;
  assert(!pthread_cond_broadcast(&p->cv) && !pthread_mutex_unlock(&p->mutex));
  return NULL;
}
void *CreateThread(void *security, size_t stack, lmw_thread_proc fn, void *arg,
                   uint32_t flags, uint32_t *id) {
  assert(!security && !stack && fn && arg && !flags && id);
  unsigned n = ++h.threads;
  if (h.thread_fail == n) {
    last_error = 8;
    return NULL;
  }
  struct object *p = object(2);
  p->id = n + 1;
  p->fn = fn;
  p->arg = arg;
  *id = p->id;
  assert(!pthread_create(&p->thread, NULL, thread_entry, p));
  return p;
}
int SetThreadPriority(void *handle, int priority) {
  assert(handle && ((struct object *)handle)->type == 2 && priority == -2);
  h.priorities++;
  return !h.priority_fail;
}
uint32_t WaitForSingleObject(void *handle, uint32_t ms) {
  struct object *p = handle;
  assert(p && (p->type == 1 || p->type == 2));
  if (!current_thread && h.wait_fail && handle == h.worker.reader) {
    last_error = 6;
    return UINT32_MAX;
  }
  assert(!pthread_mutex_lock(&p->mutex));
  struct timespec until;
  assert(!clock_gettime(CLOCK_REALTIME, &until));
  until.tv_sec += ms / 1000;
  until.tv_nsec += (long)(ms % 1000) * 1000000;
  if (until.tv_nsec >= 1000000000) {
    until.tv_sec++;
    until.tv_nsec -= 1000000000;
  }
  while (!p->signaled && ms) {
    int result = ms == UINT32_MAX
                     ? pthread_cond_wait(&p->cv, &p->mutex)
                     : pthread_cond_timedwait(&p->cv, &p->mutex, &until);
    assert(!result || result == ETIMEDOUT);
    if (result == ETIMEDOUT)
      break;
  }
  uint32_t result = p->signaled ? 0 : 258;
  if (p->signaled && p->type == 1 && !p->manual)
    p->signaled = 0;
  assert(!pthread_mutex_unlock(&p->mutex));
  return result;
}
int GetExitCodeThread(void *handle, uint32_t *code) {
  struct object *p = handle;
  assert(p && p->type == 2 && code);
  if (h.exit_fail) {
    last_error = 6;
    return 0;
  }
  assert(!pthread_mutex_lock(&p->mutex));
  *code = p->signaled ? p->code : 259;
  assert(!pthread_mutex_unlock(&p->mutex));
  return 1;
}
int CloseHandle(void *handle) {
  struct object *p = handle;
  assert(p);
  unsigned n = ++h.closes;
  if (h.close_fail == n) {
    last_error = 6;
    return 0;
  }
  if (p->type == 2 && !p->joined) {
    assert(!WaitForSingleObject(p, 0));
    assert(!pthread_join(p->thread, NULL));
    p->joined = 1;
  }
  return 1;
}
int InitializeCriticalSectionAndSpinCount(struct lmn_cs *cs, uint32_t spin) {
  assert(!spin && h.sections_n < 16);
  pthread_mutex_t *m = malloc(sizeof(*m));
  assert(m);
  pthread_mutexattr_t a;
  assert(!pthread_mutexattr_init(&a) &&
         !pthread_mutexattr_settype(&a, PTHREAD_MUTEX_RECURSIVE));
  assert(!pthread_mutex_init(m, &a) && !pthread_mutexattr_destroy(&a));
  cs->debug = m;
  h.sections[h.sections_n++] = m;
  return 1;
}
void EnterCriticalSection(struct lmn_cs *cs) {
  assert(cs->debug && !pthread_mutex_lock(cs->debug));
}
void LeaveCriticalSection(struct lmn_cs *cs) {
  assert(cs->debug && !pthread_mutex_unlock(cs->debug));
}
void DeleteCriticalSection(struct lmn_cs *cs) {
  assert(cs->debug);
  cs->debug = NULL;
}
void *LocalAlloc(uint32_t flags, size_t size) {
  assert(flags == 0x40 && size);
  unsigned n = ++h.allocs;
  if (h.alloc_fail == n) {
    last_error = 8;
    return NULL;
  }
  void *p = calloc(1, size);
  assert(p);
  assert(!pthread_mutex_lock(&h.mutex));
  assert(h.allocations_n < 256);
  h.allocations[h.allocations_n++] = p;
  assert(!pthread_mutex_unlock(&h.mutex));
  return p;
}
void *LocalFree(void *p) {
  assert(p);
  unsigned n = ++h.frees;
  if (h.free_fail == n) {
    last_error = 6;
    return p;
  }
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned i = 0;
  while (i < h.allocations_n && h.allocations[i] != p)
    i++;
  assert(i < h.allocations_n);
  h.allocations[i] = NULL;
  assert(!pthread_mutex_unlock(&h.mutex));
  free(p);
  return NULL;
}
uint16_t GetSystemDefaultLangID(void) { return 0x409; }
int WideCharToMultiByte(uint32_t page, uint32_t flags, const uint16_t *src,
                        int n, char *out, int capacity, const char *fallback,
                        int *used) {
  (void)page;
  (void)flags;
  (void)src;
  (void)n;
  (void)out;
  (void)capacity;
  (void)fallback;
  (void)used;
  assert(0);
  return 0;
}
static int cancel_io(void *handle) {
  struct object *p = handle;
  assert(p && p->type == 2);
  h.cancels++;
  if (h.cancel_fail) {
    last_error = 5;
    return 0;
  }
  p->canceled = 1;
  assert(!pthread_mutex_lock(&h.mutex));
  assert(!pthread_cond_broadcast(&h.cv) && !pthread_mutex_unlock(&h.mutex));
  return 1;
}
static int open_printer(const char *name, void **out,
                        const struct lms_printer_defaults *d) {
  assert(!strcmp(name, "Printer") && out && !*out && d);
  assert(!pthread_mutex_lock(&h.mutex));
  assert(h.printers_n < 64);
  unsigned n = h.printers_n++;
  h.printers[n].alive = 1;
  *out = &h.printers[n];
  assert(!pthread_mutex_unlock(&h.mutex));
  return 1;
}
static int close_printer(void *p) {
  assert(p);
  h.spool_closes++;
  return 1;
}
static int get_job(void *p, uint32_t job, uint32_t level, void *buffer,
                   uint32_t capacity, uint32_t *needed) {
  assert(p == &h.borrowed_marker && job && level == 1);
  *needed = sizeof(struct lmn_job1);
  if (!capacity) {
    assert(!buffer);
    last_error = 122;
    return 0;
  }
  assert(capacity >= *needed);
  ((struct lmn_job1 *)buffer)->status = 0;
  return 1;
}
static int get_printer(void *p, uint32_t level, void *buffer, uint32_t capacity,
                       uint32_t *needed) {
  assert(p && level == 2);
  *needed = sizeof(struct lmn_printer2);
  if (!capacity) {
    last_error = 122;
    return 0;
  }
  assert(capacity >= *needed);
  ((struct lmn_printer2 *)buffer)->jobs = h.pending;
  return 1;
}
static int enum_jobs(void *p, uint32_t first, uint32_t count, uint32_t level,
                     void *buffer, uint32_t capacity, uint32_t *needed,
                     uint32_t *returned) {
  assert(p && !first && count && level == 2);
  *needed = count * sizeof(struct lmn_job2);
  *returned = count;
  if (!capacity) {
    last_error = 122;
    return 0;
  }
  assert(buffer && capacity >= *needed);
  return 1;
}
static int set_job(void *p, uint32_t job, uint32_t level, const void *info,
                   uint32_t command) {
  assert(p && job && !level && !info);
  if (p == &h.borrowed_marker) {
    h.borrowed_jobs++;
    return 1;
  }
  assert(!pthread_mutex_lock(&h.mutex));
  assert(h.command_n < 32);
  h.jobs[h.command_n] = job;
  h.commands[h.command_n++] = command;
  assert(!pthread_cond_broadcast(&h.cv) && !pthread_mutex_unlock(&h.mutex));
  return 1;
}
static int set_printer(void *p, uint32_t level, const void *info,
                       uint32_t command) {
  assert(p && !level && !info && command == 4);
  return 1;
}
static uint32_t set_setting(void *p, const char *key, uint32_t type,
                            const void *value, uint32_t n) {
  assert(p && key && type == 4 && value && n == 4);
  h.reg_writes++;
  return 0;
}
void *GetModuleHandleA(const char *name) {
  return !strcmp(name, "KERNEL32.dll")   ? (void *)(uintptr_t)1
         : !strcmp(name, "WINSPOOL.DRV") ? (void *)(uintptr_t)2
         : !strcmp(name, "SPOOLSS")      ? (void *)(uintptr_t)3
                                         : NULL;
}
void *GetProcAddress(void *module, const char *name) {
  if (module == (void *)(uintptr_t)1)
    return !strcmp(name, "CancelSynchronousIo") && !h.cancel_missing
               ? (void *)cancel_io
               : NULL;
  if (!strcmp(name, "OpenPrinterA"))
    return (void *)open_printer;
  if (!strcmp(name, "ClosePrinter"))
    return (void *)close_printer;
  if (!strcmp(name, "GetJobA") || !strcmp(name, "GetJobW"))
    return (void *)get_job;
  if (!strcmp(name, "GetPrinterA"))
    return (void *)get_printer;
  if (!strcmp(name, "EnumJobsA"))
    return (void *)enum_jobs;
  if (!strcmp(name, "SetJobA"))
    return (void *)set_job;
  if (!strcmp(name, "SetPrinterA"))
    return (void *)set_printer;
  if (!strcmp(name, "SetPrinterDataA"))
    return (void *)set_setting;
  return NULL;
}
static void feed(const char *text) {
  assert(!pthread_mutex_lock(&h.mutex));
  assert(h.input_count < 64);
  unsigned at = (h.input_first + h.input_count) % 64;
  size_t n = strlen(text);
  assert(n < 4096);
  memcpy(h.input[at], text, n);
  h.input_n[at] = (unsigned)n;
  h.input_count++;
  assert(!pthread_cond_broadcast(&h.cv) && !pthread_mutex_unlock(&h.mutex));
}
static int lower_read(void *port, void *buffer, uint32_t capacity,
                      uint32_t *actual) {
  assert(port == &h.lower_marker && current_thread && capacity == 4095);
  h.reads++;
  assert(!pthread_mutex_lock(&h.mutex));
  while (h.hang_read && !current_thread->canceled)
    assert(!pthread_cond_wait(&h.cv, &h.mutex));
  if (!h.input_count && !current_thread->canceled && !h.read_error &&
      !h.read_over) {
    struct timespec until;
    assert(!clock_gettime(CLOCK_REALTIME, &until));
    until.tv_nsec += 10000000;
    if (until.tv_nsec >= 1000000000) {
      until.tv_sec++;
      until.tv_nsec -= 1000000000;
    }
    int result = pthread_cond_timedwait(&h.cv, &h.mutex, &until);
    assert(!result || result == ETIMEDOUT);
  }
  int ok = 1;
  *actual = 0;
  if (current_thread->canceled) {
    last_error = 995;
    ok = 0;
  } else if (h.read_error) {
    last_error = h.read_error;
    ok = 0;
  } else if (h.read_over)
    *actual = capacity + 1;
  else if (h.input_count) {
    unsigned at = h.input_first;
    *actual = h.input_n[at];
    memcpy(buffer, h.input[at], *actual);
    h.input_first = (at + 1) % 64;
    h.input_count--;
  }
  assert(!pthread_mutex_unlock(&h.mutex));
  return ok;
}
static void until_frames(unsigned count) {
  uint32_t start = GetTickCount();
  for (;;) {
    struct lmw_snapshot s;
    assert(lmw_snapshot(&h.worker, &s));
    if (s.frames >= count)
      return;
    assert(GetTickCount() - start < 3000);
    Sleep(1);
  }
}
static int lower_write(void *port, const void *buffer, uint32_t n,
                       uint32_t *actual) {
  assert(port == &h.lower_marker && buffer && n);
  h.writes++;
  *actual = n;
  char text[256];
  assert(n < sizeof(text));
  memcpy(text, buffer, n);
  text[n] = 0;
  if (h.auto_end && strstr(text, "@PJL EOJ")) {
    struct lmw_snapshot s;
    assert(lmw_snapshot(&h.worker, &s));
    char frame[128];
    snprintf(frame, sizeof(frame),
             "@PJL USTATUS JOB\r\nEND\r\nNAME=\"%u\"\r\nRESULT=OK\r\n\f",
             h.base.job);
    feed(frame);
    if (h.early_end)
      until_frames(s.frames + 1);
  }
  if (h.echo && strstr(text, "@PJL ECHO SYNCEND")) {
    strcat(text, "\f");
    feed(text);
  }
  return 1;
}
static int lower_end(void *port) {
  assert(port == &h.lower_marker);
  h.base_ends++;
  return 1;
}
static void backend_error(void *ctx, uint32_t n) {
  (void)ctx;
  last_error = n;
}
static uint32_t backend_thread(void *ctx) {
  (void)ctx;
  return GetCurrentThreadId();
}
static int backend_close(void *ctx, void *p) {
  (void)ctx;
  assert(p == &h.borrowed_marker);
  return close_printer(p);
}
static int backend_job(void *ctx, void *p, uint32_t job, uint32_t command,
                       int unicode) {
  (void)ctx;
  (void)unicode;
  return set_job(p, job, 0, NULL, command);
}
static uint32_t stream_error(void *ctx) {
  (void)ctx;
  return last_error;
}
static uint32_t stream_tick(void *ctx) {
  (void)ctx;
  return GetTickCount();
}
static int stream_setting(void *ctx, struct lms_state *s, const char *key,
                          uint32_t *value) {
  (void)ctx;
  (void)s;
  assert(key && value);
  *value = 0;
  return 1;
}
static int setting_read(void *ctx, const char *key, uint32_t *value) {
  (void)ctx;
  assert(key && value);
  *value = 0;
  return 1;
}
static int setting_write(void *ctx, const char *key, uint32_t value) {
  (void)ctx;
  (void)value;
  assert(key);
  h.settings++;
  return 1;
}
static int notify(void *ctx, uint32_t category, uint32_t event,
                  const void *payload, uint32_t n) {
  (void)ctx;
  (void)event;
  assert(category == 2 && (!n || payload));
  h.notifies++;
  return h.notify_fatal ? -1 : 1;
}
static int online(void *ctx, int value) {
  (void)ctx;
  assert(value == 0 || value == 1);
  return 1;
}
static int deleting(void *ctx) {
  (void)ctx;
  return 0;
}
static int status(void *ctx, uint32_t severity, uint32_t mask) {
  (void)ctx;
  (void)severity;
  (void)mask;
  return 1;
}
static int store(void *ctx, const char *section, const void *data, uint32_t n) {
  (void)ctx;
  assert(section && (!n || data));
  return 1;
}
static int upper_notify(void *ctx, struct lme_state *e, uint32_t job) {
  (void)ctx;
  assert(e == &h.end && job == h.base.job);
  return 1;
}
static int upper_release(void *ctx, struct lme_state *e) {
  (void)ctx;
  assert(e == &h.end && !e->stream->aux_owned && !e->stream->shared_active);
  return 1;
}
static struct lmw_config config(void) {
  struct lmw_config c = {0};
  c.effects.context = NULL;
  c.effects.read_setting = setting_read;
  c.effects.write_setting = setting_write;
  c.effects.notify = notify;
  c.effects.online = online;
  c.effects.deleting = deleting;
  c.effects.status = status;
  c.effects.store_report = store;
  c.upper.notify_deleting = upper_notify;
  c.upper.release_buffers = upper_release;
  c.read_seconds = 1;
  c.poll_ms = 1;
  c.join_ms = 1000;
  return c;
}
static void job(uint32_t id, int reader) {
  memset(&h.base, 0, sizeof(h.base));
  memset(&h.stream, 0, sizeof(h.stream));
  memset(&h.system, 0, sizeof(h.system));
  memset(&h.end, 0, sizeof(h.end));
  h.base.magic = LM_MAGIC;
  h.base.flags = LM_NT;
  h.base.job = id;
  h.base.port = &h.lower_marker;
  h.base.port_owned = 1;
  h.base.printer = &h.borrowed_marker;
  h.base.printer_owned = 1;
  h.base.lower.read = lower_read;
  h.base.lower.write = lower_write;
  h.base.lower.end = lower_end;
  h.base.backend.set_error = backend_error;
  h.base.backend.thread = backend_thread;
  h.base.backend.close_printer = backend_close;
  h.base.backend.set_job = backend_job;
  h.stream.magic = LMS_MAGIC;
  h.stream.base = &h.base;
  h.stream.job = (struct lms_job){1, (uint32_t)reader, 1, id, 1, 1};
  h.stream.backend.error = stream_error;
  h.stream.backend.set_error = backend_error;
  h.stream.backend.tick = stream_tick;
  h.stream.backend.read_setting = stream_setting;
}
static void setup(unsigned outstanding, int start, int bind) {
  h.all_done = CreateEventW(NULL, 1, 0, NULL);
  struct lmn_config p = {0};
  p.outstanding = outstanding;
  p.os_major = 6;
  p.all_done = h.all_done;
  assert(lmn_port_initialize(&h.port, "Printer", &p));
  job(123, start);
  struct lmw_config c = config();
  assert(lmw_initialize(&h.worker, &h.base, &h.port, &c));
  if (start)
    assert(lmw_start(&h.worker));
  if (bind)
    assert(lmw_bind(&h.worker, &h.system, &h.end, &h.stream, NULL));
  last_error = 0;
}
static void language(void) {
  feed("@PJL INQUIRE LANG\r\nENGLISH\f");
  until_frames(1);
  struct lmw_snapshot s;
  assert(lmw_snapshot(&h.worker, &s) && !strcmp(s.language, "ENGLISH"));
}
static unsigned queued(void) {
  EnterCriticalSection(&h.worker.cs);
  unsigned n = h.worker.queued;
  LeaveCriticalSection(&h.worker.cs);
  return n;
}
static void until_completed(unsigned n) {
  uint32_t start = GetTickCount();
  while (1) {
    EnterCriticalSection(&h.worker.cs);
    unsigned done = h.worker.completed;
    LeaveCriticalSection(&h.worker.cs);
    if (done >= n)
      return;
    assert(GetTickCount() - start < 3000);
    Sleep(1);
  }
}
static void finish_deferred(void) {
  h.pending = 2;
  assert(lmw_finish(&h.worker) == 0);
  assert(h.end.finished && h.end.deferred && h.end.hook_result == 1 &&
         h.base.suppress_sent && !h.base.printer_owned);
}
static void close_clean(void) {
  if (h.worker.binding)
    assert(lmw_unbind(&h.worker));
  assert(lmw_stop(&h.worker, 1));
  assert(lmw_close(&h.worker));
  assert(h.port.active == 0 && atomic_load(&h.port.outstanding) == 0);
  assert(lmn_port_close(&h.port));
  assert(CloseHandle(h.all_done));
}
/* Teardown only the known synthetic resources after retained-state assertions.
 * It is not shipped as recovery logic and performs no port replay. */
static void teardown(void) {
  h.worker.blocked = 1;
  h.wait_fail = 0;
  h.exit_fail = 0;
  h.hang_read = 0;
  h.set_fail = NULL;
  h.reset_fail = NULL;
  h.worker.reader_stop = 1;
  h.worker.queue_stop = 1;
  assert(!pthread_mutex_lock(&h.mutex));
  for (unsigned i = 0; i < h.objects_n; i++)
    if (h.objects[i]->type == 2)
      h.objects[i]->canceled = 1;
  assert(!pthread_cond_broadcast(&h.cv) && !pthread_mutex_unlock(&h.mutex));
  if (h.worker.wake)
    assert(SetEvent(h.worker.wake));
  for (unsigned i = 0; i < h.objects_n; i++) {
    struct object *p = h.objects[i];
    if (p->type == 2 && !p->joined) {
      assert(!WaitForSingleObject(p, 3000));
      assert(!pthread_join(p->thread, NULL));
      p->joined = 1;
    }
  }
  for (unsigned i = 0; i < h.objects_n; i++) {
    struct object *p = h.objects[i];
    assert(!pthread_mutex_destroy(&p->mutex) && !pthread_cond_destroy(&p->cv));
    free(p);
  }
  for (unsigned i = 0; i < h.allocations_n; i++)
    free(h.allocations[i]);
  for (unsigned i = 0; i < h.sections_n; i++) {
    assert(!pthread_mutex_destroy(h.sections[i]));
    free(h.sections[i]);
  }
  assert(!pthread_cond_destroy(&h.cv) && !pthread_mutex_destroy(&h.mutex));
}
#ifndef LM_WORKERS_FIXTURE_LINKAGE
#define LM_WORKERS_FIXTURE_LINKAGE
#endif
LM_WORKERS_FIXTURE_LINKAGE int main(int argc, char **argv) {
  assert(argc == 2);
  const char *s = argv[1];
  assert(!pthread_mutex_init(&h.mutex, NULL) &&
         !pthread_cond_init(&h.cv, NULL));
  if (!strcmp(s, "invalid")) {
    struct lmw_config c = config();
    assert(!lmw_initialize(NULL, NULL, NULL, &c) && !lmw_start(NULL) &&
           !lmw_join(NULL, 0) && !lmw_stop(NULL, 1) &&
           !lmw_bind(NULL, NULL, NULL, NULL, NULL) && !lmw_unbind(NULL) &&
           !lmw_finish(NULL) && !lmw_snapshot(NULL, NULL) && !lmw_close(NULL));
  } else if (!strncmp(s, "event-fail-", 11)) {
    unsigned at = (unsigned)strtoul(s + 11, NULL, 10);
    assert(at >= 1 && at <= 3);
    h.all_done = CreateEventW(NULL, 1, 0, NULL);
    struct lmn_config p = {0};
    p.all_done = h.all_done;
    assert(lmn_port_initialize(&h.port, "Printer", &p));
    job(123, 0);
    struct lmw_config c = config();
    h.event_fail = h.events + at;
    assert(!lmw_initialize(&h.worker, &h.base, &h.port, &c) &&
           !h.worker.magic && !h.port.active);
  } else if (!strcmp(s, "queue-create-fail")) {
    h.all_done = CreateEventW(NULL, 1, 0, NULL);
    struct lmn_config p = {0};
    p.all_done = h.all_done;
    assert(lmn_port_initialize(&h.port, "Printer", &p));
    job(123, 0);
    struct lmw_config c = config();
    h.thread_fail = 1;
    assert(!lmw_initialize(&h.worker, &h.base, &h.port, &c) &&
           !h.worker.magic && !h.port.active);
  } else if (!strcmp(s, "idle")) {
    setup(0, 0, 0);
    assert(!lmw_initialize(&h.worker, &h.base, &h.port, &h.worker.config));
    close_clean();
  } else if (!strcmp(s, "start-stop") || !strcmp(s, "cancel-missing") ||
             !strcmp(s, "cancel-fail") || !strcmp(s, "priority")) {
    if (!strcmp(s, "priority"))
      h.priority_fail = 1;
    setup(0, 1, 0);
    if (!strcmp(s, "cancel-missing"))
      h.cancel_missing = 1;
    if (!strcmp(s, "cancel-fail"))
      h.cancel_fail = 1;
    assert(lmw_stop(&h.worker, 1) && !h.worker.reader);
    if (!strcmp(s, "priority"))
      assert(h.worker.priority_failures == 2);
    close_clean();
  } else if (!strcmp(s, "reader-create-fail")) {
    setup(0, 0, 0);
    h.thread_fail = 2;
    assert(!lmw_start(&h.worker) && !h.worker.reader && h.worker.reader_exited);
    close_clean();
  } else if (!strcmp(s, "close-busy")) {
    setup(0, 1, 1);
    assert(!lmw_close(&h.worker) && h.worker.reader && h.worker.queue_thread &&
           h.worker.binding);
  } else if (!strcmp(s, "bind-invalid")) {
    setup(0, 0, 0);
    h.stream.job.reader_active = 1;
    assert(!lmw_bind(&h.worker, &h.system, &h.end, &h.stream, NULL));
    h.stream.job.reader_active = 0;
    h.stream.job.read_seconds = 99;
    assert(!lmw_bind(&h.worker, &h.system, &h.end, &h.stream, NULL));
    close_clean();
  } else if (!strcmp(s, "named-end") || !strcmp(s, "early-end") ||
             !strcmp(s, "deferred-end") || !strcmp(s, "deferred-cancel") ||
             !strcmp(s, "early-cancel") || !strcmp(s, "unbound-copy") ||
             !strcmp(s, "drain") || !strcmp(s, "read-error-drain")) {
    setup(1, 1, 1);
    language();
    int deferred = strcmp(s, "named-end") && strcmp(s, "early-end");
    if (!deferred || !strcmp(s, "early-end")) {
      h.auto_end = 1;
      h.early_end = !strcmp(s, "early-end");
    }
    if (!strcmp(s, "early-cancel")) {
      feed("@PJL USTATUS JOB\r\nCANCELED\r\nNAME=123\r\n\f");
      until_frames(2);
    }
    if (deferred)
      finish_deferred();
    else {
      assert(lmw_finish(&h.worker) == 1 && h.end.finished && !h.end.deferred);
    }
    if (deferred) {
      if (strcmp(s, "early-cancel"))
        assert(queued() == 1);
      if (!strcmp(s, "unbound-copy")) {
        assert(lmw_unbind(&h.worker));
        memset(&h.end, 0xa5, sizeof(h.end));
        memset(&h.system, 0xa5, sizeof(h.system));
      }
      if (!strcmp(s, "drain"))
        assert(lmw_stop(&h.worker, 1));
      else if (!strcmp(s, "read-error-drain")) {
        h.read_error = 5;
        assert(!WaitForSingleObject(h.worker.reader, 3000));
        assert(lmw_join(&h.worker, 0));
      } else if (strcmp(s, "early-cancel"))
        feed(!strcmp(s, "deferred-cancel")
                 ? "@PJL USTATUS JOB\r\nCANCELED\r\nNAME=123\r\n\f"
                 : "@PJL USTATUS JOB\r\nEND\r\nNAME=123\r\nRESULT=OK\r\n\f");
      until_completed(1);
      assert(!queued());
      uint32_t expected =
          !strcmp(s, "drain") || !strcmp(s, "read-error-drain")         ? 5
          : !strcmp(s, "deferred-cancel") || !strcmp(s, "early-cancel") ? 3
                                                                        : 7;
      assert(h.commands[0] == expected && h.jobs[0] == 123);
    }
    assert(!WaitForSingleObject(h.all_done, 1000));
    close_clean();
  } else if (!strcmp(s, "early-deferred-end")) {
    setup(1, 1, 1);
    language();
    h.auto_end = h.early_end = 1;
    finish_deferred();
    until_completed(1);
    assert(h.commands[0] == 7);
    close_clean();
  } else if (!strcmp(s, "sync-end")) {
    setup(1, 1, 1);
    h.auto_end = h.echo = 1;
    assert(lmw_finish(&h.worker) == 1 && h.end.finished && !h.worker.reader);
    close_clean();
  } else if (!strcmp(s, "two-jobs")) {
    setup(2, 1, 1);
    language();
    finish_deferred();
    assert(lmw_unbind(&h.worker));
    job(124, 1);
    assert(lmw_bind(&h.worker, &h.system, &h.end, &h.stream, NULL));
    finish_deferred();
    assert(lmw_unbind(&h.worker));
    feed("@PJL USTATUS JOB\r\nEND\r\nNAME=123\r\n\f@PJL USTATUS "
         "JOB\r\nCANCELED\r\nNAME=124\r\n\f");
    until_completed(2);
    assert(h.jobs[0] == 123 && h.commands[0] == 7 &&
           h.jobs[h.command_n - 1] == 124 && h.commands[h.command_n - 1] == 3);
    close_clean();
  } else if (!strcmp(s, "unknown-job")) {
    setup(1, 1, 1);
    language();
    finish_deferred();
    feed("@PJL USTATUS JOB\r\nEND\r\nNAME=999\r\n\f");
    until_frames(2);
    assert(queued() == 1 && !h.command_n);
    assert(lmw_stop(&h.worker, 1));
    until_completed(1);
    assert(h.commands[0] == 5);
    close_clean();
  } else if (!strcmp(s, "defer-twice")) {
    setup(1, 1, 1);
    language();
    assert(h.end.services.defer(h.end.services.context, &h.end, 123));
    assert(!h.end.services.defer(h.end.services.context, &h.end, 123));
    assert(queued() == 1);
  } else if (!strcmp(s, "defer-alloc-fail")) {
    setup(1, 1, 1);
    h.alloc_fail = h.allocs + 1;
    assert(!h.end.services.defer(h.end.services.context, &h.end, 123) &&
           !queued() && h.port.active == 2);
  } else if (!strcmp(s, "join-timeout") || !strcmp(s, "join-wait-fail") ||
             !strcmp(s, "join-exit-fail") || !strcmp(s, "join-close-fail")) {
    setup(0, 1, 0);
    if (!strcmp(s, "join-timeout")) {
      assert(!lmw_join(&h.worker, 0) && h.worker.reader && h.worker.blocked);
      assert(lmw_stop(&h.worker, 1) && !h.worker.reader);
      assert(lmw_close(&h.worker));
    } else {
      assert(lmw_stop(&h.worker, 1));
      assert(lmw_start(&h.worker));
      h.worker.reader_stop = 1;
      assert(!WaitForSingleObject(h.worker.reader, 3000));
      if (!strcmp(s, "join-wait-fail"))
        h.wait_fail = 1;
      else if (!strcmp(s, "join-exit-fail"))
        h.exit_fail = 1;
      else
        h.close_fail = h.closes + 1;
      assert(!lmw_join(&h.worker, 0) && h.worker.reader && h.worker.blocked);
      if (!strcmp(s, "join-close-fail")) {
        unsigned closes = h.closes;
        assert(!lmw_join(&h.worker, 0) && h.closes == closes);
      }
    }
  } else if (!strcmp(s, "fatal-effect") || !strcmp(s, "read-over")) {
    setup(0, 1, 0);
    if (!strcmp(s, "fatal-effect")) {
      h.notify_fatal = 1;
      feed("@PJL USTATUS PAGE\r\n1\r\n\f");
    } else
      h.read_over = 1;
    assert(!WaitForSingleObject(h.worker.reader, 3000));
    assert(h.worker.blocked && h.worker.reply.blocked);
    assert(lmw_join(&h.worker, 0));
  } else if (!strcmp(s, "snapshot-events")) {
    setup(1, 1, 1);
    language();
    h.auto_end = h.early_end = 1;
    assert(lmw_finish(&h.worker) == 1);
    struct lmw_snapshot out;
    assert(lmw_snapshot(&h.worker, &out) && out.frames >= 2 &&
           out.cancel_requested);
    close_clean();
  } else if (!strcmp(s, "done-event-fail")) {
    setup(0, 1, 0);
    EnterCriticalSection(&h.worker.cs);
    h.worker.control.wait_job = 123;
    h.worker.control.named = 1;
    LeaveCriticalSection(&h.worker.cs);
    h.set_fail = h.worker.done;
    feed("@PJL USTATUS JOB\r\nEND\r\nNAME=123\r\n\f");
    uint32_t start = GetTickCount();
    while (!h.worker.blocked) {
      assert(GetTickCount() - start < 3000);
      Sleep(1);
    }
    assert(h.worker.event_failed && h.worker.pending_events == LMP_DONE);
  } else if (!strcmp(s, "reset-fail")) {
    setup(0, 0, 0);
    h.reset_fail = h.worker.done;
    assert(!lmw_start(&h.worker) && h.worker.blocked && !h.worker.reader);
  } else if (!strcmp(s, "queue-free-fail")) {
    setup(1, 1, 1);
    language();
    finish_deferred();
    h.free_fail = h.frees + 1;
    feed("@PJL USTATUS JOB\r\nCANCELED\r\nNAME=123\r\n\f");
    uint32_t start = GetTickCount();
    while (!h.worker.blocked) {
      assert(GetTickCount() - start < 3000);
      Sleep(1);
    }
    assert(h.worker.failed && queued() == 1 && h.worker.completed == 0 &&
           h.port.outstanding == 0);
    unsigned n = h.command_n;
    feed("@PJL USTATUS JOB\r\nCANCELED\r\nNAME=123\r\n\f");
    Sleep(10);
    assert(h.command_n == n);
  } else if (!strcmp(s, "queue-close-fail") || !strcmp(s, "done-close-fail") ||
             !strcmp(s, "sync-close-fail") || !strcmp(s, "wake-close-fail")) {
    setup(0, 0, 0);
    unsigned offset = !strcmp(s, "queue-close-fail")  ? 1
                      : !strcmp(s, "done-close-fail") ? 2
                      : !strcmp(s, "sync-close-fail") ? 3
                                                      : 4;
    h.close_fail = h.closes + offset;
    assert(!lmw_close(&h.worker) && h.worker.magic == LMW_MAGIC &&
           h.worker.port_ref && h.worker.blocked);
    if (offset == 1)
      assert(h.worker.queue_close_failed && h.worker.queue_thread);
    else
      assert(h.worker.event_close_failed && !h.worker.queue_thread);
    unsigned calls = h.closes;
    assert(!lmw_close(&h.worker) && h.closes == calls);
  } else if (!strcmp(s, "queue-wake-fail")) {
    setup(1, 1, 1);
    h.set_fail = h.worker.wake;
    assert(!h.end.services.defer(h.end.services.context, &h.end, 123));
    assert(h.worker.blocked && queued() == 1 && h.worker.bound_deferred &&
           h.port.active == 3);
  } else if (!strcmp(s, "concurrent-snapshot")) {
    setup(0, 1, 0);
    for (unsigned i = 0; i < 20; i++) {
      feed(i & 1 ? "ONLINE=TRUE\f" : "ONLINE=FALSE\f");
      until_frames(i + 1);
      struct lmw_snapshot snapshot;
      assert(lmw_snapshot(&h.worker, &snapshot));
      assert(snapshot.frames >= i + 1 && snapshot.offline == !(i & 1));
    }
    close_clean();
  } else if (!strcmp(s, "stress")) {
    setup(1, 1, 1);
    language();
    h.auto_end = h.early_end = 1;
    finish_deferred();
    until_completed(1);
    assert(h.commands[0] == 7);
    close_clean();
  } else
    assert(!"unknown scenario");
  teardown();
  printf("%s language monitor workers passed; pthread Win32 model only\n", s);
  return 0;
}
