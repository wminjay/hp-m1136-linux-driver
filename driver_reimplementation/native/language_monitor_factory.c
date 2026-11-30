/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_factory.h"
#include "language_monitor_shared.h"
enum { LMF_MAGIC = 0x4c4d4631 };
struct lmf_port {
  struct lmf_port *next;
  uint32_t magic, published, closing, calls, upper, cs_owned, fx_cs_owned,
      broker_ref;
  uint32_t listener_active, kind, job_counted, read_seconds, cleanup_failed;
  _Atomic(uint32_t) blocked, fx_blocked;
  struct lmn_cs cs, fx_cs;
  void *self, *spoolss, *winspool, *all_done, *online, *aux, *buffer, *keys[4];
  uint16_t port_name[260];
  char port_ansi[520];
  unsigned char document_frame[4096];
  int(LM_CALL *timeouts)(void *, const struct lm_timeouts *, uint32_t);
  lmf_bidi_fn bidi;
  struct lm_state base;
  struct lms_state stream;
  struct lme_state end;
  struct lmn_port system;
  struct lmn_state binding;
  struct lmw_state worker;
  struct lmc_state cache;
  struct lmi_binding ipc;
  struct lmh_state shared;
  struct lml_state launch;
};
static struct {
  _Atomic(uint32_t) lock;
  struct lmf_port *ports;
  uint32_t broker_state, broker_refs;
  struct lmi_state broker;
} factory;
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
static void lock(void) {
  while (atomic_exchange_explicit(&factory.lock, 1, memory_order_acquire))
    Sleep(0);
}
static void unlock(void) {
  atomic_store_explicit(&factory.lock, 0, memory_order_release);
}
static int fail(struct lmf_port *p, uint32_t code, int fatal) {
  if (p && fatal)
    p->fx_blocked = 1;
  SetLastError(code);
  return fatal ? -1 : 0;
}
static int text_equal(const char *a, const char *b) {
  while (*a && *a == *b) {
    a++;
    b++;
  }
  return *a == *b;
}
static int prefix(const uint16_t *a, const char *b) {
  while (*b)
    if (*a++ != (unsigned char)*b++)
      return 0;
  return 1;
}
static uint32_t hash(const char *s) {
  uint32_t n = 0;
  while (*s) {
    n = (n + (uint32_t)(int32_t)(int8_t)*s++) * 1025u;
    n ^= n >> 6;
  }
  n *= 9;
  return (n ^ (n >> 11)) * 32769u;
}
static void *resolve(struct lmf_port *p, const char *name) {
  void *f = p->winspool ? GetProcAddress(p->winspool, name) : NULL;
  if (!f && p->spoolss)
    f = GetProcAddress(p->spoolss, name);
  if (!f)
    SetLastError(127);
  return f;
}
static int close_kernel(struct lmf_port *p, void **h) {
  if (!*h)
    return 1;
  if (!CloseHandle(*h))
    return fail(p, GetLastError(), 1);
  *h = NULL;
  return 1;
}
static int fx_clean(struct lmf_port *p) {
  if (p->fx_blocked)
    return -1;
  if (p->buffer) {
    if (LocalFree(p->buffer))
      return fail(p, GetLastError(), 1);
    p->buffer = NULL;
  }
  if (p->aux) {
    typedef int(LM_CALL * fn)(void *);
    fn f = (fn)resolve(p, "ClosePrinter");
    if (!f || !f(p->aux))
      return fail(p, GetLastError(), 1);
    p->aux = NULL;
  }
  for (unsigned i = 4; i; i--)
    if (p->keys[i - 1]) {
      int32_t r = RegCloseKey(p->keys[i - 1]);
      if (r)
        return fail(p, (uint32_t)r, 1);
      p->keys[i - 1] = NULL;
    }
  return 1;
}
static int fx_open(struct lmf_port *p, uint32_t access) {
  if (p->fx_blocked || p->aux || p->buffer)
    return fail(p, 5023, 1);
  typedef int(LM_CALL * fn)(const char *, void **,
                            const struct lms_printer_defaults *);
  fn f = (fn)resolve(p, "OpenPrinterA");
  if (!f)
    return 0;
  struct lms_printer_defaults d = {NULL, NULL, access};
  int r = f(p->base.printer_name, &p->aux, &d);
  if (!r) {
    if (p->aux)
      return fail(p, GetLastError(), 1);
    return 0;
  }
  if (!p->aux)
    return fail(p, 6, 1);
  return 1;
}
static int setting(struct lmf_port *p, const char *name, uint32_t *value,
                   int writing) {
  EnterCriticalSection(&p->fx_cs);
  int result = fx_open(p, writing ? 0xf000c : 8);
  uint32_t code = GetLastError();
  if (result > 0) {
    if (writing) {
      typedef uint32_t(LM_CALL * fn)(void *, const char *, uint32_t,
                                     const void *, uint32_t);
      fn f = (fn)resolve(p, "SetPrinterDataA");
      code = f ? f(p->aux, name, 4, value, 4) : 127;
    } else {
      typedef uint32_t(LM_CALL * fn)(void *, const char *, uint32_t *, void *,
                                     uint32_t, uint32_t *);
      fn f = (fn)resolve(p, "GetPrinterDataA");
      uint32_t type = 0, needed = 0;
      code = f ? f(p->aux, name, &type, value, 4, &needed) : 127;
      if (!code && (type != 4 || needed != 4))
        code = 13;
    }
    result = code == 0;
  }
  if (fx_clean(p) < 0)
    result = -1;
  LeaveCriticalSection(&p->fx_cs);
  if (code)
    SetLastError(code);
  return result;
}
static int read_setting(void *ctx, const char *name, uint32_t *out) {
  return setting(ctx, name, out, 0);
}
static int write_setting(void *ctx, const char *name, uint32_t value) {
  return setting(ctx, name, &value, 1);
}
static int notify(void *ctx, uint32_t category, uint32_t event,
                  const void *data, uint32_t n) {
  struct lmf_port *p = ctx;
  return lmi_notify(&p->ipc, category, event, data, n);
}
static int online(void *ctx, int value) {
  struct lmf_port *p = ctx;
  if (p->fx_blocked)
    return -1;
  int r = value ? SetEvent(p->online) : ResetEvent(p->online);
  return r ? 1 : fail(p, GetLastError(), 1);
}
static int deleting(void *ctx) {
  struct lmf_port *p = ctx;
  uint32_t job;
  EnterCriticalSection(&p->system.cs);
  job = p->system.current_job;
  LeaveCriticalSection(&p->system.cs);
  EnterCriticalSection(&p->fx_cs);
  int r = fx_open(p, 8);
  uint32_t needed = 0;
  if (r > 0) {
    typedef int(LM_CALL * fn)(void *, uint32_t, uint32_t, void *, uint32_t,
                              uint32_t *);
    fn f = (fn)resolve(p, "GetJobA");
    r = 0;
    if (f) {
      (void)f(p->aux, job, 1, NULL, 0, &needed);
      if (needed >= sizeof(struct lmn_job1) && needed <= LMN_QUERY_LIMIT) {
        p->buffer = LocalAlloc(0x40, needed);
        if (p->buffer) {
          uint32_t capacity = needed;
          if (f(p->aux, job, 1, p->buffer, capacity, &needed)) {
            if (needed > capacity)
              r = fail(p, 13, 1);
            else
              r = (((struct lmn_job1 *)p->buffer)->status & 4) != 0;
          }
        }
      }
    }
  }
  if (fx_clean(p) < 0)
    r = -1;
  LeaveCriticalSection(&p->fx_cs);
  return r;
}
struct lmf_port3 {
  uint32_t status;
  uint16_t *text;
  uint32_t severity;
};
static int status(void *ctx, uint32_t severity, uint32_t mask) {
  static const uint32_t masks[] = {
      1,       2,       4,       8,       16,     32,     64,
      128,     256,     512,     1024,    2048,   4096,   8192,
      16384,   32768,   65536,   131072,  262144, 524288, 1048576,
      2097152, 4194304, 8388608, 16777216};
  static const uint32_t codes[] = {0, 0, 0, 2, 3,  8, 5, 1, 0, 0, 0, 4, 8,
                                   0, 0, 0, 0, 10, 6, 0, 8, 9, 7, 0, 12};
  struct lmf_port *p = ctx;
  uint32_t code = 0;
  for (uint32_t i = 0; i < 25; i++)
    if (masks[i] == mask) {
      code = codes[i];
      break;
    }
  typedef int(LM_CALL * set_port)(const uint16_t *, const uint16_t *, uint32_t,
                                  const void *);
  set_port sp = (set_port)resolve(p, "SetPortW");
  struct lmf_port3 info = {code, NULL, severity};
  if (sp && sp(NULL, p->port_name, 3, &info)) {
    uint32_t payload[2] = {severity, code};
    if (notify(p, 0, 5, payload, 8) < 0)
      return -1;
  }
  EnterCriticalSection(&p->fx_cs);
  int r = fx_open(p, 0xf000c);
  if (r > 0) {
    typedef int(LM_CALL * fn)(void *, uint32_t, const void *, uint32_t);
    fn f = (fn)resolve(p, "SetPrinterA");
    r = f ? f(p->aux, 0, (const void *)(uintptr_t)mask, 4) : 0;
  }
  if (fx_clean(p) < 0)
    r = -1;
  LeaveCriticalSection(&p->fx_cs);
  if (r > 0 && notify(p, 0, 8, &mask, 4) < 0)
    return -1;
  return r;
}
static int store(void *ctx, const char *section, const void *data, uint32_t n) {
  struct lmf_port *p = ctx;
  return lmc_store(&p->cache, section, data, n);
}
static int notify_deleting(void *ctx, struct lme_state *end, uint32_t job) {
  struct lmf_port *p = ctx;
  if (end != &p->end)
    return 0;
  return notify(p, 2, 19, &job, 4) >= 0;
}
static int release_buffers(void *ctx, struct lme_state *end) {
  struct lmf_port *p = ctx;
  return end == &p->end && !p->stream.aux_owned && !p->stream.aux_handle &&
         !p->stream.shared_active;
}
static int shared_read(void *ctx, void *data, uint32_t n, uint32_t *done) {
  struct lmf_port *p=ctx;
  *done=0;
  /* The read thread borrows the immutable lower port directly, just as the
   * PJL reader does. It must not enter the main-thread base/stream busy gate. */
  int r=p->base.lower.read(p->base.port,data,n,done);
  if(!r&&GetLastError()==995) {*done=0;r=1;}
  return r;
}
static int shared_write(void *ctx, const void *data, uint32_t n, uint32_t *done) {
  struct lmf_port *p=ctx;
  return lms_shared_write_locked(&p->stream,data,n,done);
}
static int shared_pump(void *ctx, struct lms_state *stream) {
  struct lmf_port *p=ctx;
  if(stream!=&p->stream||!p->shared.magic) {stream->blocked=1;SetLastError(5023);return 0;}
  int r=lmh_pump(&p->shared);
  if(!r)stream->blocked=1;
  return r;
}
static int shared_end(void *ctx, struct lme_state *end) {
  struct lmf_port *p=ctx;
  if(end!=&p->end||!p->stream.shared_active||!lmh_close(&p->shared)) {
    p->stream.blocked=1;return 0;
  }
  p->stream.shared_active=0;return 1;
}
static int listener_close(void *ctx, void *handle) {
  struct lmf_port *p = ctx;
  if (handle != p || !p->listener_active)
    return 0;
  p->listener_active = 0;
  return 1;
}
static int broker_acquire(void) {
  for (;;) {
    lock();
    uint32_t state = factory.broker_state;
    if (state == 2) {
      factory.broker_refs++;
      unlock();
      return 1;
    }
    if (state == 4) {
      unlock();
      SetLastError(5023);
      return 0;
    }
    if (state) {
      unlock();
      Sleep(1);
      continue;
    }
    factory.broker_state = 1;
    unlock();
    struct lmi_config c = {0};
    int r = lmi_initialize(&factory.broker,
                           "{EEA90117-F081-4597-BCF1-BB73424C54AC}", &c);
    lock();
    factory.broker_state = r ? 2 : factory.broker.magic ? 4 : 0;
    factory.broker_refs = r ? 1 : 0;
    unlock();
    return r;
  }
}
static int broker_release(void) {
  lock();
  if (!factory.broker_refs || factory.broker_state != 2) {
    unlock();
    SetLastError(5023);
    return 0;
  }
  if (--factory.broker_refs) {
    unlock();
    return 1;
  }
  factory.broker_state = 3;
  unlock();
  int r = lmi_close(&factory.broker);
  lock();
  factory.broker_state = r ? 0 : 4;
  unlock();
  return r;
}
static int load_module(struct lmf_port *p, void **where, const char *name) {
  uint16_t path[520];
  uint32_t n = GetSystemDirectoryW(path, 500);
  if (!n || n >= 500)
    return 0;
  path[n++] = '\\';
  for (uint32_t i = 0;; i++) {
    path[n + i] = (unsigned char)name[i];
    if (!name[i])
      break;
  }
  *where = LoadLibraryW(path);
  if (!*where)
    return fail(p, GetLastError(), 0);
  return 1;
}
static int registry_open(struct lmf_port *p, unsigned at, void *parent,
                         const char *name, uint32_t access) {
  int32_t r = RegOpenKeyExA(parent, name, 0, access, &p->keys[at]);
  if (r && p->keys[at])
    return fail(p, (uint32_t)r, 1);
  if (r)
    SetLastError((uint32_t)r);
  return r ? 0 : 1;
}
static int tcp_port(struct lmf_port *p) {
  EnterCriticalSection(&p->fx_cs);
  int found = 0;
  if (registry_open(p, 0, (void *)(intptr_t)(int32_t)0x80000002,
                    "SYSTEM\\CurrentControlSet\\Control\\Print\\Monitors\\",
                    0x20019) > 0) {
    char monitor[272], port[520];
    uint32_t k = 0;
    while (p->port_ansi[k] && p->port_ansi[k] != ',') {
      port[k] = p->port_ansi[k];
      k++;
    }
    port[k] = 0;
    for (uint32_t index = 0;; index++) {
      uint32_t n = 261;
      int32_t r =
          RegEnumKeyExA(p->keys[0], index, monitor, &n, NULL, NULL, NULL, NULL);
      if (r)
        break;
      if (n >= sizeof(monitor)) {
        fail(p, 13, 1);
        break;
      }
      monitor[n] = 0;
      if (registry_open(p, 1, p->keys[0], monitor, 1) > 0 &&
          registry_open(p, 2, p->keys[1], "Ports", 1) > 0 &&
          registry_open(p, 3, p->keys[2], port, 1) > 0) {
        const char *expected = "Standard TCP/IP Port";
        uint32_t j = 0;
        while (monitor[j] && expected[j]) {
          unsigned char a = (unsigned char)monitor[j],
                        b = (unsigned char)expected[j];
          if (a >= 'A' && a <= 'Z')
            a += 32;
          if (b >= 'A' && b <= 'Z')
            b += 32;
          if (a != b)
            break;
          j++;
        }
        found = !monitor[j] && !expected[j];
      }
      for (unsigned i = 4; i > 1; i--)
        if (p->keys[i - 1]) {
          r = RegCloseKey(p->keys[i - 1]);
          if (r) {
            fail(p, (uint32_t)r, 1);
            break;
          }
          p->keys[i - 1] = NULL;
        }
      if (found || p->fx_blocked)
        break;
    }
  }
  if (fx_clean(p) < 0)
    found = -1;
  LeaveCriticalSection(&p->fx_cs);
  return found;
}
static int classify(struct lmf_port *p) {
  if (prefix(p->port_name, "NulPort"))
    return 2;
  int tcp = tcp_port(p);
  if (tcp < 0)
    return 0;
  if (tcp)
    return 3;
  if (p->timeouts) {
    struct lm_timeouts t = {1000, 0, 1000, 0, 0};
    return p->timeouts(p->base.port, &t, 0) ? 1 : 2;
  }
  uint32_t n = 0;
  int r =
      p->base.lower.read ? p->base.lower.read(p->base.port, NULL, 0, &n) : 0;
  uint32_t e = GetLastError();
  if (n) {
    fail(p, 13, 1);
    return 0;
  }
  return r || e == 995 || e == 1450 ? 1 : 2;
}
static struct lmf_port *enter(void *handle) {
  lock();
  struct lmf_port *p = factory.ports;
  while (p && p != (struct lmf_port *)handle)
    p = p->next;
  if (!p || !p->published || p->closing) {
    unlock();
    SetLastError(6);
    return NULL;
  }
  p->calls++;
  unlock();
  if (p->blocked || p->fx_blocked || !p->cs_owned) {
    lock();
    p->calls--;
    unlock();
    SetLastError(5023);
    return NULL;
  }
  EnterCriticalSection(&p->cs);
  if (p->blocked || p->fx_blocked) {
    LeaveCriticalSection(&p->cs);
    lock();
    p->calls--;
    unlock();
    SetLastError(5023);
    return NULL;
  }
  return p;
}
static int leave(struct lmf_port *p, int r) {
  LeaveCriticalSection(&p->cs);
  lock();
  p->calls--;
  unlock();
  return r;
}
static int release_module(struct lmf_port *p, void **module) {
  if (!*module)
    return 1;
  if (!FreeLibrary(*module))
    return fail(p, GetLastError(), 1);
  *module = NULL;
  return 1;
}
/* No object or code reference is released before its asynchronous users join.
 */
static int dispose(struct lmf_port *p) {
  if (p->cleanup_failed || p->base.blocked || p->fx_blocked ||
      p->base.printer || p->worker.binding)
    return 0;
  if (p->launch.magic && !lml_close(&p->launch, 0))
    return 0;
  if (p->shared.magic && !lmh_close(&p->shared))
    return 0;
  if (p->worker.magic && !lmw_close(&p->worker))
    return 0;
  if (p->cache.worker && !lmc_release_worker(&p->cache))
    return 0;
  if (p->system.magic && !lmn_port_close(&p->system))
    return 0;
  if (p->ipc.magic && !lmi_release(&p->ipc))
    return 0;
  if (p->cache.magic && !lmc_close(&p->cache))
    return 0;
  if (p->broker_ref) {
    if (!broker_release())
      return 0;
    p->broker_ref = 0;
  }
  if (close_kernel(p, &p->all_done) < 0 || close_kernel(p, &p->online) < 0)
    return 0;
  if (p->base.magic && !lm_close_win32(&p->base))
    return 0;
  if (release_module(p, &p->winspool) < 0 ||
      release_module(p, &p->spoolss) < 0 || release_module(p, &p->self) < 0)
    return 0;
  if (p->fx_cs_owned) {
    DeleteCriticalSection(&p->fx_cs);
    p->fx_cs_owned = 0;
  }
  if (p->cs_owned) {
    DeleteCriticalSection(&p->cs);
    p->cs_owned = 0;
  }
  lock();
  struct lmf_port **where = &factory.ports;
  while (*where && *where != p)
    where = &(*where)->next;
  struct lmf_port *next = p->next;
  if (LocalFree(p)) {
    p->cleanup_failed = 1;
    unlock();
    return 0;
  }
  *where = next;
  unlock();
  return 1;
}
static int open_port(const uint16_t *port, const uint16_t *printer, void **out,
                     const struct lm_monitor *lower, int upper,
                     const struct lm_port_opener *opener, lmf_bidi_fn bidi) {
  if (!port || !printer || !out || !lower || !(opener || lower->open) || !lower->start ||
      !lower->write || !lower->read || !lower->end || !lower->close) {
    SetLastError(3000);
    return 0;
  }
  *out = NULL;
  uint32_t n = 0;
  while (n < 260 && port[n])
    n++;
  if (n == 260 || !n) {
    SetLastError(87);
    return 0;
  }
  struct lmf_port *p = LocalAlloc(0x40, sizeof(*p));
  if (!p)
    return 0;
  p->magic = LMF_MAGIC;
  p->upper = (uint32_t)upper;
  copy(p->port_name, port, (n + 1) * 2);
  p->timeouts = lower->timeouts;
  p->bidi = bidi;
  lock();
  p->next = factory.ports;
  factory.ports = p;
  unlock();
  if (!GetModuleHandleExW(
          4, (const uint16_t *)(uintptr_t)&InitializePrintMonitor, &p->self))
    goto failed;
  if (!InitializeCriticalSectionAndSpinCount(&p->cs, 0))
    goto failed;
  p->cs_owned = 1;
  if (!InitializeCriticalSectionAndSpinCount(&p->fx_cs, 0))
    goto failed;
  p->fx_cs_owned = 1;
  if (!load_module(p, &p->spoolss, "spoolss.dll") ||
      !load_module(p, &p->winspool, "winspool.drv"))
    goto failed;
  if (!WideCharToMultiByte(0, 0, port, -1, p->port_ansi, sizeof(p->port_ansi),
                           NULL, NULL))
    goto failed;
  int opened = opener ? lm_open_monitor2_win32(&p->base, lower, port, printer, opener)
                      : lm_open_win32(&p->base, lower, port, printer);
  if (!opened)
    goto failed;
  if (upper) {
    p->all_done = CreateEventW(NULL, 1, 0, NULL);
    p->online = CreateEventW(NULL, 1, 1, NULL);
    if (!p->all_done || !p->online)
      goto failed;
    struct lmn_config c;
    zero(&c, sizeof(c));
    c.os_major = 6;
    c.completion_policy=LMN_COUNT_ONCE;
    c.all_done = p->all_done;
    c.port_id = hash(p->base.printer_name);
    c.callbacks.context = p;
    c.callbacks.listener_close = listener_close;
    struct lmc_osversion version;
    zero(&version, sizeof(version));
    version.bytes = sizeof(version);
    if (GetVersionExA(&version))
      c.os_major = version.major;
    if (!lmn_port_initialize(&p->system, p->base.printer_name, &c))
      goto failed;
    if (!broker_acquire())
      goto failed;
    p->broker_ref = 1;
    struct lmp_effects raw, effects;
    zero(&raw, sizeof(raw));
    raw.context = p;
    raw.read_setting = read_setting;
    raw.write_setting = write_setting;
    raw.notify = notify;
    raw.online = online;
    raw.deleting = deleting;
    raw.status = status;
    raw.store_report = store;
    if (!lmi_attach(&p->ipc, &factory.broker, &p->system, &raw, &effects))
      goto failed;
    struct lmc_config cache;
    zero(&cache, sizeof(cache));
    cache.unicode = 1;
    cache.os_major = c.os_major;
    if (!lmc_initialize(&p->cache, p->base.printer_name, p->port_name, &cache))
      goto failed;
    struct lmw_config worker;
    zero(&worker, sizeof(worker));
    copy(&worker.effects, &effects, sizeof(effects));
    worker.read_seconds = 60;
    worker.upper.context = p;
    worker.upper.notify_deleting = notify_deleting;
    worker.upper.release_buffers = release_buffers;
    worker.upper.shared_end = shared_end;
    if (!lmc_worker_initialize(&p->cache, &p->worker, &p->base, &p->system,
                               &worker))
      goto failed;
  }
  lock();
  p->published = 1;
  unlock();
  *out = p;
  return 1;
failed: {
  uint32_t e = GetLastError();
  if (!dispose(p)) {
    p->blocked = 1;
  }
  SetLastError(e);
  return 0;
}
}
static int LM_CALL upper_open(const uint16_t *p, const uint16_t *q, void **h,
                              const struct lm_monitor *m) {
  return open_port(p, q, h, m, 1, NULL, NULL);
}
static int LM_CALL base_open(const uint16_t *p, const uint16_t *q, void **h,
                             const struct lm_monitor *m) {
  return open_port(p, q, h, m, 0, NULL, NULL);
}

/* Older port monitors may advertise a shorter MONITOR2 prefix. */
#define MONITOR2_HAS(table, slot) ((table)->bytes >= offsetof(struct lmf_monitor2, slot) + sizeof((table)->slot))
static int LM_CALL monitor2_open(void *instance, void *lower_instance, const uint16_t *port,
                                const uint16_t *printer, void **out,
                                const struct lmf_monitor2 *lower) {
  if (out)
    *out = NULL;
  if (!instance || !lower || !MONITOR2_HAS(lower, close) || !lower->open) {
    SetLastError(3000);
    return 0;
  }
  const struct lm_port_opener opener = {lower->open, lower_instance};
  const struct lm_monitor callbacks = {
      .start = lower->start, .write = lower->write, .read = lower->read,
      .end = lower->end, .close = lower->close,
      .data = MONITOR2_HAS(lower, data) ? lower->data : NULL,
      .timeouts = MONITOR2_HAS(lower, timeouts) ? lower->timeouts : NULL,
  };
  return open_port(port, printer, out, &callbacks, 1, &opener,
                   MONITOR2_HAS(lower, bidi) ? lower->bidi : NULL);
}
#undef MONITOR2_HAS
static void uncount(struct lmf_port *p) {
  if (!p->job_counted)
    return;
  EnterCriticalSection(&p->system.cs);
  uint32_t left = atomic_fetch_sub(&p->system.outstanding, 1) - 1;
  if (!left && !SetEvent(p->all_done))
    p->blocked = 1;
  p->job_counted = 0;
  LeaveCriticalSection(&p->system.cs);
}
static int LM_CALL start(void *handle, const uint16_t *printer, uint32_t job,
                         uint32_t level, const void *info) {
  struct lmf_port *p = enter(handle);
  if (!p)
    return 0;
  if (!p->upper) {
    int r = lm_start_win32(&p->base, printer, job, level, info);
    return leave(p, r);
  }
  if (!printer || !info || p->base.printer || p->worker.binding ||
      p->job_counted || p->shared.magic) {
    SetLastError(87);
    return leave(p, 0);
  }
  const struct lm_doc1 *doc = info;
  uint32_t document_units = 0;
  if (doc->name) {
    while (document_units < 2045 && doc->name[document_units])
      document_units++;
    if (document_units == 2045) {
      SetLastError(111);
      return leave(p, 0);
    }
  }
  int http=doc->name&&prefix(doc->name,"ZlmsHttpServer");
  /* Both acquired StartDoc variants match these case-sensitive prefixes and
   * force class 3 without probing the lower port. They retain the normal
   * startup/write/EndDoc hooks; the HTTP mapping path is distinct. */
  int request = doc->name && (prefix(doc->name, "ZlmsAppRequest") ||
                              prefix(doc->name, "ZlmsPJLPass"));
  /* A lower port belongs to this queue name. Pending old jobs must never be
   * silently redirected through another queue during a rename. */
  char name[260];
  if (!WideCharToMultiByte(0, 0, printer, -1, name, sizeof(name), NULL, NULL)) {
    return leave(p, 0);
  }
  if (!text_equal(name, p->base.printer_name)) {
    SetLastError(170);
    return leave(p, 0);
  }
  EnterCriticalSection(&p->system.cs);
  uint32_t prior = atomic_fetch_add(&p->system.outstanding, 1);
  p->job_counted = 1;
  if (!prior && !ResetEvent(p->all_done))
    p->blocked = 1;
  LeaveCriticalSection(&p->system.cs);
  if (p->blocked)
    return leave(p, 0);
  p->base.suppress_sent = 0;
  EnterCriticalSection(&p->fx_cs);
  int started = lm_start_win32(&p->base, printer, job, level, info);
  LeaveCriticalSection(&p->fx_cs);
  if (!started) {
    uncount(p);
    return leave(p, 0);
  }
  p->kind = p->base.channel_thread ? 2 : request ? 3 : (uint32_t)classify(p);
  http=http&&!p->base.channel_thread;
  if (!p->kind || p->fx_blocked) {
    p->blocked = 1;
    return leave(p, 0);
  }
  uint32_t status_enabled = 1;
  int reg = read_setting(p, "Status", &status_enabled);
  if (reg < 0) {
    p->blocked = 1;
    return leave(p, 0);
  }
  if (!reg)
    status_enabled = 1;
  uint32_t notifications =
      p->kind == 1 && status_enabled && !prefix(p->port_name, "NulPort");
  if (p->system.notifications != notifications) {
    if (p->worker.reader && !lmw_stop(&p->worker, 1)) {
      p->blocked = 1;
      return leave(p, 0);
    }
    EnterCriticalSection(&p->system.cs);
    p->system.notifications = notifications;
    LeaveCriticalSection(&p->system.cs);
  }
  if (lmi_context(&p->ipc, notifications && !http ? p->port_name : NULL,
                  notifications && !http ? printer : NULL, job) <= 0) {
    p->blocked = 1;
    return leave(p, 0);
  }
  zero(&p->stream, sizeof(p->stream));
  zero(&p->end, sizeof(p->end));
  zero(&p->binding, sizeof(p->binding));
  if (!lms_begin_win32(&p->stream, &p->base, p->kind, 0,
                       p->kind == 1 && status_enabled && !http))
    goto started_failure;
  if (p->worker.reader &&
      (http || p->kind != 1 || !status_enabled ||
       p->worker.config.read_seconds != p->stream.job.read_seconds))
    if (!lmw_stop(&p->worker, 1)) {
      p->blocked = 1;
      return leave(p, 0);
    }
  if (p->worker.config.read_seconds != p->stream.job.read_seconds)
    p->worker.config.read_seconds = p->stream.job.read_seconds;
  if (!http && p->kind == 1 && status_enabled && !p->worker.reader &&
      !lmw_start(&p->worker))
    goto started_failure;
  p->stream.job.reader_active = p->worker.reader && !p->worker.reader_exited;
  if (p->base.channel_thread)
    p->stream.phase = 3;
  if (http) {
    struct lmh_config shared;
    zero(&shared,sizeof(shared));
    shared.document=doc->name;shared.context=p;
    shared.read=shared_read;shared.write=shared_write;
    if(!lmh_initialize(&p->shared,&shared))goto started_failure;
    p->stream.shared_active=1;
    p->stream.backend.context=p;
    p->stream.backend.pump_shared=shared_pump;
  }
  if (!lmw_bind(&p->worker, &p->binding, &p->end, &p->stream, NULL))
    goto started_failure;
  /* The optional status UI never changes the print result. Its worker and
   * native ownership must nevertheless join before this port/DLL is freed. */
  if (notifications && !http)
    (void)lml_start(&p->launch, p->self, factory.broker.name, p->system.port_id);
  p->end.use_default = p->base.channel_thread == 0;
  if (!prior) {
    p->listener_active = 1;
    p->system.listener = p;
    if (notify(p, 0, 9, NULL, 0) < 0) {
      p->blocked = 1;
      return leave(p, 0);
    }
  }
  if (p->system.notifications && !http) {
    for (uint32_t i = 0; i < 4; i++)
      p->document_frame[i] = (unsigned char)(job >> (8 * i));
    for (uint32_t i = 0; i <= document_units; i++) {
      uint16_t ch = doc->name ? doc->name[i] : 0;
      p->document_frame[4 + 2 * i] = (unsigned char)ch;
      p->document_frame[5 + 2 * i] = (unsigned char)(ch >> 8);
    }
    if (notify(p, 0, 3, p->document_frame, 4 + 2 * (document_units + 1)) < 0) {
      p->blocked = 1;
      return leave(p, 0);
    }
  }
  return leave(p, 1);
started_failure: {
  uint32_t e = GetLastError();
  if (p->base.blocked || p->stream.blocked || p->worker.blocked ||
      p->fx_blocked || p->shared.magic) {
    p->blocked = 1;
    return leave(p, 0);
  }
  if (lmi_context(&p->ipc, NULL, NULL, 0) <= 0) {
    p->blocked = 1;
    return leave(p, 0);
  }
  p->base.suppress_sent = 1;
  (void)lm_end_win32(&p->base);
  uncount(p);
  SetLastError(e);
  return leave(p, 0);
}
}
static int LM_CALL write_port(void *handle, const void *data, uint32_t n,
                              uint32_t *done) {
  struct lmf_port *p = enter(handle);
  if (!p)
    return 0;
  int r = p->upper ? lms_write_win32(&p->stream, data, n, done)
                   : lm_write_win32(&p->base, data, n, done);
  return leave(p, r);
}
static int LM_CALL read_port(void *handle, void *data, uint32_t n,
                             uint32_t *done) {
  struct lmf_port *p = enter(handle);
  if (!p)
    return 0;
  int r = p->upper ? lms_read_win32(&p->stream, data, n, done)
                   : lm_read_win32(&p->base, data, n, done);
  return leave(p, r);
}
static int LM_CALL end(void *handle) {
  struct lmf_port *p = enter(handle);
  if (!p)
    return 0;
  if (!p->upper) {
    int r = lm_end_win32(&p->base);
    return leave(p, r);
  }
  if (!p->worker.binding) {
    SetLastError(5023);
    return leave(p, 0);
  }
  int r = lmw_finish(&p->worker);
  if (p->end.finished) {
    p->job_counted = 0;
    if (!lmw_unbind(&p->worker)) {
      p->blocked = 1;
      r = 0;
    }
  }
  return leave(p, r);
}
static int LM_CALL data_port(void *handle, uint32_t control,
                             const uint16_t *name, const void *input,
                             uint32_t in_n, void *output, uint32_t out_n,
                             uint32_t *done) {
  struct lmf_port *p = enter(handle);
  if (!p)
    return 0;
  int r =
      lm_data_win32(&p->base, control, name, input, in_n, output, out_n, done);
  return leave(p, r);
}
static int LM_CALL close_port(void *handle) {
  lock();
  struct lmf_port *p = factory.ports;
  while (p && p != (struct lmf_port *)handle)
    p = p->next;
  if (!p || !p->published || p->closing || p->calls) {
    unlock();
    SetLastError(p ? 170 : 6);
    return 0;
  }
  p->closing = 1;
  unlock();
  if (p->base.printer || p->worker.binding) {
    lock();
    p->closing = 0;
    unlock();
    SetLastError(170);
    return 0;
  }
  if (p->launch.magic && lml_join(&p->launch, 5000) <= 0) {
    uint32_t code = p->launch.blocked ? 5023 : GetLastError();
    lock();
    p->closing = 0;
    unlock();
    SetLastError(code);
    return 0;
  }
  if (p->system.magic && atomic_load(&p->system.outstanding)) {
    uint32_t r = WaitForSingleObject(p->all_done, 30000);
    if (r != 0 || atomic_load(&p->system.outstanding)) {
      lock();
      p->closing = 0;
      unlock();
      SetLastError(r == 0 || r == 258 ? 170 : GetLastError());
      return 0;
    }
  }
  if (p->worker.magic) {
    uint32_t started = GetTickCount();
    for (;;) {
      EnterCriticalSection(&p->worker.cs);
      int busy = p->worker.queued || p->worker.inflight;
      LeaveCriticalSection(&p->worker.cs);
      if (!busy)
        break;
      if (p->worker.blocked || GetTickCount() - started > 30000) {
        lock();
        p->closing = 0;
        unlock();
        SetLastError(170);
        return 0;
      }
      Sleep(1);
    }
  }
  if (dispose(p))
    return 1;
  lock();
  p->blocked = 1;
  p->closing = 0;
  unlock();
  SetLastError(5023);
  return 0;
}
static uint32_t LM_CALL monitor2_bidi(void *handle, uint32_t access, const uint16_t *action,
                                     void *request, void **response) {
  if (!response)
    return 87;
  *response = NULL;
  struct lmf_port *p = enter(handle);
  if (!p)
    return GetLastError();
  uint32_t status = p->bidi ? p->bidi(p->base.port, access, action, request, response) : 50;
  (void)leave(p, 1);
  return status;
}
static void LM_CALL monitor2_shutdown(void *instance) {
  LocalFree(instance);
}
static const struct lmf_monitor2 monitor2_table = {
    .bytes = sizeof(struct lmf_monitor2), .open_ex = monitor2_open, .start = start,
    .write = write_port, .read = read_port, .end = end, .close = close_port,
    .data = data_port, .shutdown = monitor2_shutdown, .bidi = monitor2_bidi,
};
const struct lmf_monitor2 *LM_CALL InitializePrintMonitor2(const struct lmf_monitor_init *init,
                                                          void **instance) {
  if (instance)
    *instance = NULL;
  if (!init || init->bytes < sizeof(*init) || !instance) {
    SetLastError(87);
    return NULL;
  }
  *instance = LocalAlloc(0x40, 1);
  return *instance ? &monitor2_table : NULL;
}
static struct lm_monitor_ex upper_table = {
    sizeof(struct lm_monitor),
    {NULL, NULL, upper_open, start, write_port, read_port, end, close_port,
     NULL, NULL, NULL, NULL, data_port, NULL}};
static const struct lm_monitor_legacy base_table = {
    NULL,       NULL, base_open, start, write_port, read_port, end,
    close_port, NULL, NULL,      NULL,  data_port,  NULL};
int LM_CALL InitializeMonitorEx(void *ignored, struct lm_monitor_legacy *out) {
  (void)ignored;
  if (!out)
    return 0;
  copy(out, &base_table, sizeof(base_table));
  return 1;
}
struct lm_monitor_ex *LM_CALL InitializePrintMonitor(const uint16_t *key) {
  if (!key || !*key) {
    SetLastError(87);
    return NULL;
  }
  return &upper_table;
}
int LM_CALL lmf_snapshot(struct lmf_snapshot *out) {
  if (!out) {
    SetLastError(87);
    return 0;
  }
  zero(out, sizeof(*out));
  lock();
  for (struct lmf_port *p = factory.ports; p; p = p->next) {
    if (p->published) {
      out->ports++;
      if (!p->closing && p->upper)
        out->outstanding += atomic_load(&p->system.outstanding);
    } else if (p->blocked || p->fx_blocked)
      out->quarantined++;
  }
  out->broker_refs = factory.broker_refs;
  out->broker_state = factory.broker_state;
  if (factory.broker_state == 2) {
    EnterCriticalSection(&factory.broker.cs);
    out->clients = factory.broker.peers;
    LeaveCriticalSection(&factory.broker.cs);
  }
  unlock();
  return 1;
}
