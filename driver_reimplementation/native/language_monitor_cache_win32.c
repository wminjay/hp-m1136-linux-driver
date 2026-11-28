/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_cache.h"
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
static int error(struct lmc_state *s, uint32_t code, int fatal) {
  s->last_error = code;
  if (fatal)
    s->blocked = 1;
  SetLastError(code);
  return 0;
}
static void *resolve(const char *name) {
  void *first = GetModuleHandleA("WINSPOOL.DRV"),
       *second = GetModuleHandleA("SPOOLSS");
  void *p = first ? GetProcAddress(first, name) : NULL;
  if (!p && second)
    p = GetProcAddress(second, name);
  if (!p)
    SetLastError(first || second ? 127 : 126);
  return p;
}
static int valid(struct lmc_state *s) {
  if (!s || s->magic != LMC_MAGIC) {
    SetLastError(87);
    return 0;
  }
  return 1;
}
static uint32_t wide_length(const uint16_t *p, uint32_t max) {
  uint32_t n = 0;
  while (n < max && p[n])
    n++;
  return n;
}
static int append(uint16_t *out, const uint16_t *text) {
  uint32_t n = wide_length(out, 260), m = wide_length(text, 260);
  if (n >= 260 || m >= 260 || m >= 260 - n)
    return 0;
  copy(out + n, text, (m + 1) * 2);
  return 1;
}
static const uint16_t *extension(uint32_t mode) {
  static const uint16_t one[] = {'.', 'i', 'n', 'i', 0},
                        two[] = {'.', 'v', '2', 0},
                        three[] = {'.', 'v', '3', 0};
  return mode == 1 ? one : mode == 2 ? two : three;
}
static int filename(struct lmc_state *s, uint32_t mode, uint16_t *out) {
  copy(out, s->directory, 520);
  return append(out, s->basename) && append(out, extension(mode));
}
static int close_file(struct lmc_state *s, void **p) {
  if (!*p)
    return 1;
  if (!CloseHandle(*p)) {
    s->cleanup_failed = 1;
    return error(s, GetLastError(), 1);
  }
  *p = NULL;
  return 1;
}
static int free_buffer(struct lmc_state *s, void **p, uint32_t *n) {
  if (!*p)
    return 1;
  if (LocalFree(*p)) {
    s->cleanup_failed = 1;
    return error(s, GetLastError(), 1);
  }
  *p = NULL;
  *n = 0;
  return 1;
}
static int close_printer(struct lmc_state *s) {
  if (!s->printer_handle)
    return 1;
  typedef int(LM_CALL * fn)(void *);
  fn f = (fn)resolve("ClosePrinter");
  if (!f || !f(s->printer_handle)) {
    s->cleanup_failed = 1;
    return error(s, GetLastError(), 1);
  }
  s->printer_handle = NULL;
  return 1;
}
static int delete_stage(struct lmc_state *s, uint16_t *path, uint32_t *owned) {
  if (!*owned)
    return 1;
  if (!DeleteFileW(path)) {
    s->cleanup_failed = 1;
    return error(s, GetLastError(), 1);
  }
  *owned = 0;
  path[0] = 0;
  return 1;
}
static int cleanup(struct lmc_state *s) {
  if (s->blocked || s->cleanup_failed)
    return 0;
  if (!close_file(s, &s->read_handle) || !close_file(s, &s->write_handle) ||
      !close_printer(s))
    return 0;
  if (!free_buffer(s, &s->source, &s->source_bytes) ||
      !free_buffer(s, &s->plain, &s->plain_bytes) ||
      !free_buffer(s, &s->encoded, &s->encoded_bytes))
    return 0;
  if (!delete_stage(s, s->stage, &s->stage_owned) ||
      !delete_stage(s, s->encoded_stage, &s->encoded_stage_owned) ||
      !delete_stage(s, s->backup, &s->backup_owned))
    return 0;
  return close_file(s, &s->lock_handle);
}
static int query_mode(struct lmc_state *s, uint32_t fallback) {
  typedef int(LM_CALL * open_fn)(const char *, void **,
                                 const struct lms_printer_defaults *);
  typedef uint32_t(LM_CALL * get_fn)(void *, const char *, uint32_t *, void *,
                                     uint32_t, uint32_t *);
  open_fn open = (open_fn)resolve("OpenPrinterA");
  get_fn get = (get_fn)resolve("GetPrinterDataA");
  uint32_t value = 0, needed = 0, type = 0;
  int success = 0;
  if (open && get) {
    struct lms_printer_defaults d = {NULL, NULL, 8};
    int ok = open(s->printer, &s->printer_handle, &d);
    if (!ok && s->printer_handle)
      return error(s, GetLastError(), 1);
    if (ok && !s->printer_handle)
      return error(s, 6, 1);
    if (ok) {
      uint32_t code =
          get(s->printer_handle, "UTEnc", &type, &value, 4, &needed);
      success = code == 0;
      if (success && needed != 4)
        return error(s, 13, 1);
      if (!close_printer(s))
        return 0;
    }
  }
  s->mode = lmc_mode(fallback, success, value);
  return 1;
}
static int directory(struct lmc_state *s) {
  typedef int(LM_CALL * fn)(const uint16_t *, const uint16_t *, uint32_t,
                            void *, uint32_t, uint32_t *);
  fn f = (fn)resolve("GetPrinterDriverDirectoryW");
  if (!f)
    return error(s, GetLastError(), 0);
  uint32_t needed = 0;
  if (!f(NULL, NULL, 1, s->directory, 520, &needed))
    return error(s, GetLastError(), 0);
  if (needed < 2 || needed > 520 || (needed & 1) ||
      wide_length(s->directory, 260) >= 260)
    return error(s, 13, 1);
  if (!s->os_major) {
    struct lmc_osversion v;
    zero(&v, sizeof(v));
    v.bytes = 156;
    if (!GetVersionExA(&v)) {
      v.bytes = 148;
      if (!GetVersionExA(&v))
        return error(s, GetLastError(), 0);
    }
    s->os_major = v.major;
  }
  static const uint16_t old[] = {'\\', '2', '\\', 'U', 'T', '\\', 0},
                        nt[] = {'\\', '3', '\\', 'U', 'T', '\\', 0};
  if (!append(s->directory, s->os_major < 5 ? old : nt))
    return error(s, 122, 0);
  if (!CreateDirectoryW(s->directory, NULL) && GetLastError() != 183)
    return error(s, GetLastError(), 0);
  return 1;
}
static int initialize_key(struct lmc_state *s, const uint16_t *key) {
  unsigned char bytes[100];
  uint32_t n = 0;
  if (s->mode == 3)
    return 1;
  if (!key)
    return lmc_key(&s->codec, NULL, 0);
  uint32_t chars = wide_length(key, s->mode == 1 ? 99 : 100);
  if (!chars || chars > 99)
    return error(s, 87, 0);
  if (s->mode == 1) {
    n = chars;
    for (uint32_t i = 0; i < n; i++)
      bytes[i] = (unsigned char)key[i];
  } else {
    int count = WideCharToMultiByte(0, 0, key, (int)chars, (char *)bytes, 99,
                                    NULL, NULL);
    if (count <= 0)
      return error(s, GetLastError(), 0);
    n = (uint32_t)count;
  }
  return lmc_key(&s->codec, bytes, n);
}
int LM_CALL lmc_initialize(struct lmc_state *s, const char *printer,
                           const uint16_t *port, const struct lmc_config *c) {
  if (!s || !printer || !printer[0] || !c) {
    SetLastError(87);
    return 0;
  }
  if (s->magic || s->cs_owned || s->blocked || s->worker) {
    SetLastError(5023);
    return 0;
  }
  uint32_t n = 0;
  while (n < 260 && printer[n])
    n++;
  if (n == 260) {
    SetLastError(87);
    return 0;
  }
  zero(s, sizeof(*s));
  copy(s->printer, printer, n + 1);
  s->unicode = c->unicode;
  s->os_major = c->os_major;
  s->budget = c->budget ? c->budget : LMC_LIMIT;
  if (!InitializeCriticalSectionAndSpinCount(&s->cs, 0))
    return error(s, GetLastError(), 0);
  s->cs_owned = 1;
  s->magic = LMC_MAGIC;
  if (!query_mode(s, c->fallback_mode))
    goto fail;
  if (!s->mode || !s->unicode)
    return 1;
  if (!directory(s))
    goto fail;
  uint32_t required = 0;
  if (!lmc_name(port, s->basename, 261, &required) || required < 2 ||
      required > 260) {
    error(s, 87, 0);
    goto fail;
  }
  if (!filename(s, s->mode, s->path)) {
    error(s, 122, 0);
    goto fail;
  }
  copy(s->lock_path, s->directory, 520);
  static const uint16_t suffix[] = {'.', 'l', 'c', 'k', 0};
  if (!append(s->lock_path, s->basename) || !append(s->lock_path, suffix)) {
    error(s, 122, 0);
    goto fail;
  }
  if (!initialize_key(s, c->key))
    goto fail;
  return 1;
fail: {
  uint32_t code = s->last_error;
  if (!s->blocked) {
    if (cleanup(s)) {
      DeleteCriticalSection(&s->cs);
      s->cs_owned = 0;
      s->magic = 0;
    }
  }
  SetLastError(code);
  return 0;
}
}
static int allocate(struct lmc_state *s, void **out, uint32_t n) {
  if (n > s->budget)
    return error(s, 223, 0);
  *out = LocalAlloc(0x40, n ? n : 1);
  return *out ? 1 : error(s, 8, 0);
}
static int read_file(struct lmc_state *s, const uint16_t *path, void **data,
                     uint32_t *size, int missing) {
  s->read_handle = CreateFileW(path, 0x80000000, 0, NULL, 3, 0x08000000, NULL);
  if (s->read_handle == (void *)UINTPTR_MAX) {
    s->read_handle = NULL;
    uint32_t code = GetLastError();
    if (missing && code == 2) {
      *data = NULL;
      *size = 0;
      return 1;
    }
    return error(s, code, 0);
  }
  if (!s->read_handle)
    return error(s, 6, 1);
  uint32_t high = 0;
  SetLastError(0);
  uint32_t n = GetFileSize(s->read_handle, &high);
  if (n == UINT32_MAX && GetLastError())
    return error(s, GetLastError(), 0);
  if (high || n > s->budget)
    return error(s, 223, 0);
  if (!allocate(s, data, n))
    return 0;
  *size = n;
  uint32_t actual = 0;
  if (n) {
    int ok = ReadFile(s->read_handle, *data, n, &actual, NULL);
    if (actual > n)
      return error(s, 1117, 1);
    if (!ok || actual != n)
      return error(s, ok ? 1117 : GetLastError(), 0);
  }
  return close_file(s, &s->read_handle);
}
static void hex(uint16_t *out, uint32_t *at, uint32_t n) {
  for (unsigned i = 0; i < 8; i++)
    out[(*at)++] = (uint16_t)"0123456789ABCDEF"[(n >> (28 - i * 4)) & 15];
}
static int new_stage(struct lmc_state *s, uint16_t *path, uint32_t *owned) {
  for (unsigned tries = 0; tries < 16; tries++) {
    copy(path, s->directory, 520);
    uint16_t tail[40];
    uint32_t at = 0;
    tail[at++] = '.';
    tail[at++] = 'm';
    hex(tail, &at, GetCurrentProcessId());
    tail[at++] = '-';
    hex(tail, &at, GetCurrentThreadId());
    tail[at++] = '-';
    hex(tail, &at, ++s->counter);
    tail[at++] = '.';
    tail[at++] = 't';
    tail[at++] = 'm';
    tail[at++] = 'p';
    tail[at] = 0;
    if (!append(path, tail))
      return error(s, 122, 0);
    s->write_handle = CreateFileW(path, 0x40000000, 0, NULL, 1, 0, NULL);
    if (s->write_handle == (void *)UINTPTR_MAX) {
      s->write_handle = NULL;
      uint32_t code = GetLastError();
      if (code == 80 || code == 183)
        continue;
      return error(s, code, 0);
    }
    if (!s->write_handle)
      return error(s, 6, 1);
    *owned = 1;
    return 1;
  }
  return error(s, 183, 0);
}
static int write_stage(struct lmc_state *s, const void *data, uint32_t n) {
  uint32_t actual = 0;
  if (n) {
    int ok = WriteFile(s->write_handle, data, n, &actual, NULL);
    if (actual > n)
      return error(s, 1117, 1);
    if (!ok || actual != n)
      return error(s, ok ? 1117 : GetLastError(), 0);
  }
  if (!FlushFileBuffers(s->write_handle))
    return error(s, GetLastError(), 1);
  return close_file(s, &s->write_handle);
}
static int property(void *ctx, const char *section, const char *key,
                    uint32_t key_n, const char *value, uint32_t value_n) {
  struct lmc_state *s = ctx;
  uint16_t wide_section[260], wide_key[260], wide_value[260];
  uint32_t n = 0;
  while (section[n] && n < 260)
    n++;
  if (n == 260)
    return error(s, 122, 0), -1;
  int sn =
      n ? MultiByteToWideChar(0, 0, section, (int)n, wide_section, 259) : 0;
  int k = key_n ? MultiByteToWideChar(0, 0, key, (int)key_n, wide_key, 259) : 0;
  int v = value_n
              ? MultiByteToWideChar(0, 0, value, (int)value_n, wide_value, 259)
              : 0;
  if (sn <= 0 || (key_n && k <= 0) || (value_n && v <= 0))
    return error(s, GetLastError(), 0), -1;
  wide_section[sn] = 0;
  wide_key[k] = 0;
  wide_value[v] = 0;
  s->profile_writes++;
  if (!WritePrivateProfileStringW(wide_section, wide_key, wide_value, s->stage))
    return error(s, GetLastError(), 0), -1;
  return 1;
}
int LM_CALL lmc_store(struct lmc_state *s, const char *section,
                      const void *body, uint32_t n) {
  if (!valid(s) || !section || (!body && n) || n >= 4096)
    return 0;
  EnterCriticalSection(&s->cs);
  if (s->busy || s->blocked) {
    int result = s->blocked ? -1 : 0;
    LeaveCriticalSection(&s->cs);
    return result;
  }
  if (!s->mode || !s->unicode) {
    LeaveCriticalSection(&s->cs);
    return 0;
  }
  s->busy = 1;
  s->last_error = 0;
  s->operations++;
  const unsigned char *text = body;
  for (uint32_t i = 0; i < n; i++)
    if (!text[i]) {
      error(s, 13, 0);
      goto fail;
    }
  s->lock_handle =
      CreateFileW(s->lock_path, 0xc0000000, 0, NULL, 4, 0x04000100, NULL);
  if (s->lock_handle == (void *)UINTPTR_MAX) {
    s->lock_handle = NULL;
    error(s, GetLastError(), 0);
    goto fail;
  }
  if (!s->lock_handle) {
    error(s, 6, 1);
    goto fail;
  }
  if (!read_file(s, s->path, &s->source, &s->source_bytes, 1))
    goto fail;
  if (s->source) {
    if (!allocate(s, &s->plain, s->source_bytes))
      goto fail;
    s->plain_bytes = s->source_bytes;
    uint32_t used = 0;
    if (!lmc_decode(&s->codec, s->mode, s->source, s->source_bytes, s->plain,
                    s->plain_bytes, &used)) {
      error(s, 13, 0);
      goto fail;
    }
    s->plain_bytes = used;
  }
  if (!new_stage(s, s->stage, &s->stage_owned) ||
      !write_stage(s, s->plain, s->plain_bytes))
    goto fail;
  if (!lmp_properties(body, n, section, property, s)) {
    if (!s->last_error)
      error(s, 13, 0);
    goto fail;
  }
  /* A successful cache flush normally returns zero; verify the actual
   * staged file through readback rather than treating that as failure. */
  (void)WritePrivateProfileStringW(NULL, NULL, NULL, s->stage);
  if (!free_buffer(s, &s->plain, &s->plain_bytes))
    goto fail;
  if (!read_file(s, s->stage, &s->plain, &s->plain_bytes, 0))
    goto fail;
  uint32_t plan = lmc_encoded_size(s->mode, s->plain_bytes);
  if ((!plan && (s->plain_bytes || s->mode == 2)) || plan > s->budget) {
    error(s, 223, 0);
    goto fail;
  }
  if (!allocate(s, &s->encoded, plan))
    goto fail;
  s->encoded_bytes = plan;
  uint32_t used = 0;
  if (!lmc_encode(&s->codec, s->mode, s->plain, s->plain_bytes, s->encoded,
                  plan, &used)) {
    error(s, 13, 1);
    goto fail;
  }
  s->encoded_bytes = used;
  if (!new_stage(s, s->encoded_stage, &s->encoded_stage_owned) ||
      !write_stage(s, s->encoded, s->encoded_bytes))
    goto fail;
  int moved;
  if (s->source) {
    if (!new_stage(s, s->backup, &s->backup_owned) || !write_stage(s, NULL, 0))
      goto fail;
    if (!DeleteFileW(s->backup)) {
      error(s, GetLastError(), 1);
      goto fail;
    }
    /* The unique backup namespace is ours; replacement may move the old
     * target here even when it reports failure. Keep it on uncertainty. */
    moved = ReplaceFileW(s->path, s->encoded_stage, s->backup, 0, NULL, NULL);
  } else
    moved = MoveFileExW(s->encoded_stage, s->path, 8);
  if (!moved) {
    error(s, GetLastError(), 1);
    goto fail;
  }
  s->encoded_stage_owned = 0;
  s->encoded_stage[0] = 0;
  s->commits++;
  for (uint32_t mode = 1; mode <= 3; mode++)
    if (mode != s->mode) {
      uint16_t old[260];
      if (filename(s, mode, old) && !DeleteFileW(old) && GetLastError() != 2)
        s->prune_failures++;
    }
  {
    int ok = cleanup(s);
    s->busy = 0;
    LeaveCriticalSection(&s->cs);
    return ok ? 1 : -1;
  }
fail: {
  uint32_t code = s->last_error;
  (void)cleanup(s);
  if (!s->blocked) {
    s->last_error = code;
    SetLastError(code);
  }
  int result = s->blocked ? -1 : 0;
  s->busy = 0;
  LeaveCriticalSection(&s->cs);
  return result;
}
}
#define FORWARD(name, args, call)                                              \
  static int forward_##name args {                                             \
    struct lmc_state *s = ctx;                                                 \
    return s->delegate.name call;                                              \
  }
FORWARD(read_setting, (void *ctx, const char *key, uint32_t *value),
        (s->delegate.context, key, value))
FORWARD(write_setting, (void *ctx, const char *key, uint32_t value),
        (s->delegate.context, key, value))
FORWARD(notify,
        (void *ctx, uint32_t category, uint32_t event, const void *p,
         uint32_t n),
        (s->delegate.context, category, event, p, n))
FORWARD(online, (void *ctx, int value), (s->delegate.context, value))
FORWARD(pending_job, (void *ctx, uint32_t job, uint32_t command),
        (s->delegate.context, job, command))
FORWARD(deleting, (void *ctx), (s->delegate.context))
FORWARD(events, (void *ctx, uint32_t mask), (s->delegate.context, mask))
FORWARD(status, (void *ctx, uint32_t severity, uint32_t mask),
        (s->delegate.context, severity, mask))
FORWARD(class_hook, (void *ctx, const char *p, uint32_t n),
        (s->delegate.context, p, n))
FORWARD(status_gate, (void *ctx), (s->delegate.context))
#undef FORWARD
static int store_effect(void *ctx, const char *section, const void *p,
                        uint32_t n) {
  return lmc_store(ctx, section, p, n);
}
int LM_CALL lmc_worker_initialize(struct lmc_state *s, struct lmw_state *w,
                                  struct lm_state *base, struct lmn_port *port,
                                  const struct lmw_config *c) {
  if (!valid(s) || !w || !c || s->blocked || s->worker || w->magic ||
      w->cs_owned || w->reader || w->queue_thread || w->blocked) {
    SetLastError(5023);
    return 0;
  }
  copy(&s->delegate, &c->effects, sizeof(s->delegate));
  copy(&s->worker_config, c, sizeof(*c));
  struct lmp_effects *e = &s->worker_config.effects;
  e->context = s;
#define SET(name) e->name = s->delegate.name ? forward_##name : NULL
  SET(read_setting);
  SET(write_setting);
  SET(notify);
  SET(online);
  SET(pending_job);
  SET(deleting);
  SET(events);
  SET(status);
  SET(class_hook);
  SET(status_gate);
#undef SET
  e->store_report = store_effect;
  s->worker = w;
  int ok = lmw_initialize(w, base, port, &s->worker_config);
  if (!ok && !w->magic)
    s->worker = NULL;
  return ok;
}
int LM_CALL lmc_release_worker(struct lmc_state *s) {
  if (!valid(s) || !s->worker) {
    SetLastError(87);
    return 0;
  }
  struct lmw_state *w = s->worker;
  if (w->magic || w->cs_owned || w->reader || w->queue_thread || w->port_ref) {
    SetLastError(170);
    return 0;
  }
  s->worker = NULL;
  zero(&s->delegate, sizeof(s->delegate));
  zero(&s->worker_config, sizeof(s->worker_config));
  return 1;
}
int LM_CALL lmc_close(struct lmc_state *s) {
  if (!valid(s))
    return 0;
  EnterCriticalSection(&s->cs);
  if (s->worker || s->busy || s->blocked) {
    LeaveCriticalSection(&s->cs);
    SetLastError(170);
    return 0;
  }
  if (!cleanup(s)) {
    LeaveCriticalSection(&s->cs);
    return 0;
  }
  s->magic = 0;
  LeaveCriticalSection(&s->cs);
  DeleteCriticalSection(&s->cs);
  s->cs_owned = 0;
  return 1;
}
