/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_launch.h"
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
static int error(struct lml_state *s, uint32_t code, int fatal) {
  if (!code)
    code = 1;
  if (s) {
    s->error = code;
    if (fatal)
      s->blocked = 1;
  }
  SetLastError(code);
  return fatal ? -1 : 0;
}
static int uncertain(struct lml_state *s, uint32_t code) {
  s->uncertain = 1;
  return error(s, code, 1);
}
static int append(uint16_t *out, uint32_t *at, uint32_t cap,
                  const uint16_t *text) {
  while (*text) {
    if (*at + 1 >= cap)
      return 0;
    out[(*at)++] = *text++;
  }
  out[*at] = 0;
  return 1;
}
static int command(struct lml_plan *p) {
  uint32_t at = 0;
  uint16_t number[11], reverse[10];
  uint32_t used = 0, id = p->printer_id;
  do {
    reverse[used++] = (uint16_t)('0' + id % 10);
    id /= 10;
  } while (id);
  for (uint32_t i = 0; i < used; i++)
    number[i] = reverse[used - i - 1];
  number[used] = 0;
  return append(p->command, &at, LML_COMMAND, u"\"") &&
         append(p->command, &at, LML_COMMAND, p->image) &&
         append(p->command, &at, LML_COMMAND, u"\" inputPipe=") &&
         append(p->command, &at, LML_COMMAND, p->pipe) &&
         append(p->command, &at, LML_COMMAND, u" printerid=") &&
         append(p->command, &at, LML_COMMAND, number);
}
int LM_CALL lml_plan(void *module, const char *pipe, uint32_t id,
                     struct lml_plan *p) {
  if (!module || !pipe || !p) {
    SetLastError(87);
    return 0;
  }
  zero(p, sizeof(*p));
  static const char prefix[] = "\\\\.\\pipe\\";
  uint32_t i = 0;
  for (; i < 9; i++)
    if (pipe[i] != prefix[i]) {
      SetLastError(123);
      return 0;
    }
  for (i = 0; i < 256 && pipe[i]; i++) {
    unsigned char c = (unsigned char)pipe[i];
    if (c < 33 || c > 126 || c == '"' || (i >= 9 && (c == '\\' || c == '/'))) {
      SetLastError(123);
      return 0;
    }
    p->pipe[i] = c;
  }
  if (i <= 9 || i == 256) {
    SetLastError(111);
    return 0;
  }
  p->printer_id = id;
  uint32_t n = GetModuleFileNameW(module, p->image, LML_PATH);
  if (!n || n >= LML_PATH) {
    SetLastError(n ? 122 : GetLastError());
    return 0;
  }
  if (!((p->image[0] >= 'A' && p->image[0] <= 'Z') ||
        (p->image[0] >= 'a' && p->image[0] <= 'z')) ||
      p->image[1] != ':' || p->image[2] != '\\') {
    SetLastError(123);
    return 0;
  }
  uint32_t end = 0;
  for (i = 0; i < n; i++) {
    if (p->image[i] < 32 || p->image[i] == '"') {
      SetLastError(123);
      return 0;
    }
    if (p->image[i] == '\\')
      end = i + 1;
  }
  if (end < 3) {
    SetLastError(123);
    return 0;
  }
  for (i = 0; i < end; i++)
    p->directory[i] = p->image[i];
  p->directory[end == 3 ? 3 : end - 1] = 0;
  p->image[end] = 0;
  if (!append(p->image, &end, LML_PATH, u"m1136-status.exe") || !command(p)) {
    SetLastError(111);
    return 0;
  }
  return 1;
}
static int close_handle(struct lml_state *s, void **handle) {
  if (!*handle)
    return 1;
  if (!CloseHandle(*handle)) {
    s->cleanup_failed = 1;
    return error(s, GetLastError(), 1);
  }
  *handle = NULL;
  return 1;
}
static int cleanup(struct lml_state *s) {
  if (s->cleanup_failed || s->uncertain)
    return 0;
  if (s->environment) {
    if (!DestroyEnvironmentBlock(s->environment)) {
      s->cleanup_failed = 1;
      return error(s, GetLastError(), 1);
    }
    s->environment = NULL;
  }
  return close_handle(s, &s->child.thread) > 0 &&
         close_handle(s, &s->child.process) > 0 &&
         close_handle(s, &s->primary) > 0 &&
         close_handle(s, &s->source_token) > 0;
}
static int identity(struct lml_state *s, void *token, struct lml_identity *id) {
  union {
    uintptr_t alignment;
    unsigned char bytes[128];
  } buffer;
  uint32_t needed = 0;
  zero(id, sizeof(*id));
  zero(&buffer, sizeof(buffer));
  if (!GetTokenInformation(token, 1, buffer.bytes, sizeof(buffer.bytes),
                           &needed))
    return error(s, GetLastError(), 0);
  struct token_user {
    void *sid;
    uint32_t attributes;
  };
  if (needed < sizeof(struct token_user) || needed > sizeof(buffer.bytes))
    return error(s, 13, 0);
  void *sid = NULL;
  copy(&sid, buffer.bytes, sizeof(sid));
  uintptr_t begin = (uintptr_t)buffer.bytes, at = (uintptr_t)sid;
  if (at < begin + sizeof(struct token_user) || at > begin + needed ||
      begin + needed - at < 8)
    return error(s, 13, 0);
  const unsigned char *p = sid;
  uint32_t bytes = 8 + 4u * p[1];
  if (p[0] != 1 || p[1] > 15 || bytes > begin + needed - at)
    return error(s, 13, 0);
  id->bytes = bytes;
  copy(id->sid, p, bytes);
  if (bytes == 12 && p[2] == 0 && p[3] == 0 && p[4] == 0 && p[5] == 0 &&
      p[6] == 0 && p[7] == 5) {
    uint32_t value = (uint32_t)p[8] | (uint32_t)p[9] << 8 |
                     (uint32_t)p[10] << 16 | (uint32_t)p[11] << 24;
    if (value >= 18 && value <= 20)
      id->service = value;
  }
  needed = 0;
  if (!GetTokenInformation(token, 12, &id->session, 4, &needed))
    return error(s, GetLastError(), 0);
  return needed == 4 ? 1 : error(s, 13, 0);
}
static int same(const struct lml_identity *a, const struct lml_identity *b) {
  if (a->session != b->session || a->bytes != b->bytes)
    return 0;
  for (uint32_t i = 0; i < a->bytes; i++)
    if (a->sid[i] != b->sid[i])
      return 0;
  return 1;
}
static int primary(struct lml_state *s) {
  if (!DuplicateTokenEx(s->source_token, 0xb, NULL, 2, 1, &s->primary)) {
    uint32_t code = GetLastError();
    return s->primary ? uncertain(s, code) : error(s, code, 0);
  }
  if (!s->primary)
    return error(s, 6, 1);
  return close_handle(s, &s->source_token);
}
static int capture(struct lml_state *s) {
  struct lml_identity caller, process;
  int got = OpenThreadToken(GetCurrentThread(), 0xa, 1, &s->source_token);
  if (!got) {
    uint32_t code = GetLastError();
    if (s->source_token)
      return uncertain(s, code);
    if (code != 1008)
      return error(s, code, 0);
  } else {
    if (!s->source_token)
      return error(s, 6, 1);
    if (!identity(s, s->source_token, &caller))
      return 0;
    if (!caller.service && caller.session) {
      s->target = caller;
      s->selection = LML_CALLER;
      return primary(s);
    }
    if (caller.service != 18 || caller.session)
      return error(s, 5, 0);
    if (close_handle(s, &s->source_token) <= 0)
      return -1;
  }
  if (!OpenProcessToken(GetCurrentProcess(), 0xa, &s->source_token))
    return s->source_token ? uncertain(s, GetLastError())
                           : error(s, GetLastError(), 0);
  if (!s->source_token)
    return error(s, 6, 1);
  if (!identity(s, s->source_token, &process))
    return 0;
  if (!process.service && process.session) {
    s->target = process;
    s->selection = LML_SELF;
    s->local_fallback = 1;
    return primary(s);
  }
  if (process.service != 18 || process.session)
    return error(s, 5, 0);
  if (close_handle(s, &s->source_token) <= 0)
    return -1;
  uint32_t session = WTSGetActiveConsoleSessionId();
  if (!session || session == UINT32_MAX)
    return error(s, 1008, 0);
  if (!WTSQueryUserToken(session, &s->source_token))
    return s->source_token ? uncertain(s, GetLastError())
                           : error(s, GetLastError(), 0);
  if (!s->source_token)
    return error(s, 6, 1);
  if (!identity(s, s->source_token, &s->target))
    return 0;
  if (s->target.service || s->target.session != session)
    return error(s, 5, 0);
  s->selection = LML_CONSOLE;
  return primary(s);
}
static uint32_t LM_CALL launch_worker(void *context) {
  struct lml_state *s = context;
  void *unexpected = NULL;
  if (OpenThreadToken(GetCurrentThread(), 8, 1, &unexpected)) {
    s->source_token = unexpected;
    error(s, 1309, 1);
    goto done;
  }
  if (unexpected) {
    s->source_token = unexpected;
    uncertain(s, 1309);
    goto done;
  }
  if (GetLastError() != 1008) {
    error(s, 1309, 1);
    goto done;
  }
  if (s->selection == LML_CONSOLE &&
      WTSGetActiveConsoleSessionId() != s->target.session) {
    error(s, 1008, 0);
    goto done;
  }
  if (!CreateEnvironmentBlock(&s->environment, s->primary, 0)) {
    if (s->environment)
      uncertain(s, GetLastError());
    else
      error(s, GetLastError(), 0);
    goto done;
  }
  if (!s->environment) {
    error(s, 13, 1);
    goto done;
  }
  struct lml_startup startup;
  zero(&startup, sizeof(startup));
  startup.bytes = sizeof(startup);
  startup.desktop = (uint16_t *)u"winsta0\\default";
  int launched = CreateProcessAsUserW(
      s->primary, s->plan.image, s->plan.command, NULL, NULL, 0, 0x400,
      s->environment, s->plan.directory, &startup, &s->child);
  uint32_t code = GetLastError();
  if (!launched &&
      (s->child.process || s->child.thread || s->child.pid || s->child.tid)) {
    uncertain(s, code);
    goto done;
  }
  if (!launched && code == 1314 && s->local_fallback) {
    struct lml_identity current;
    if (!OpenProcessToken(GetCurrentProcess(), 8, &s->source_token)) {
      if (s->source_token)
        uncertain(s, GetLastError());
      else
        error(s, GetLastError(), 0);
      goto done;
    }
    if (!s->source_token || !identity(s, s->source_token, &current) ||
        !same(&current, &s->target) || current.service) {
      error(s, 5, 0);
      goto done;
    }
    if (!command(&s->plan)) {
      error(s, 111, 0);
      goto done;
    }
    launched =
        CreateProcessW(s->plan.image, s->plan.command, NULL, NULL, 0, 0x400,
                       s->environment, s->plan.directory, &startup, &s->child);
    code = GetLastError();
    if (!launched &&
        (s->child.process || s->child.thread || s->child.pid || s->child.tid)) {
      uncertain(s, code);
      goto done;
    }
  }
  if (launched) {
    if (!s->child.process || !s->child.thread || !s->child.pid || !s->child.tid)
      uncertain(s, 13);
    else {
      s->launched++;
      s->error = 0;
    }
  } else
    error(s, code, 0);
done:
  (void)cleanup(s);
  s->exited = 1;
  return 0;
}
int LM_CALL lml_join(struct lml_state *s, uint32_t ms) {
  if (!s || s->magic != LML_MAGIC)
    return error(NULL, 87, 0);
  if (s->worker) {
    if (s->thread_close_failed)
      return error(s, 5023, 1);
    uint32_t wait = WaitForSingleObject(s->worker, ms);
    if (wait != 0)
      return error(s,
                   wait == 258          ? 170
                   : wait == UINT32_MAX ? GetLastError()
                                        : 13,
                   0);
    uint32_t code = 259;
    if (!GetExitCodeThread(s->worker, &code) || code != 0 || !s->exited)
      return error(s, 5023, 0);
    if (!CloseHandle(s->worker)) {
      s->thread_close_failed = 1;
      return error(s, GetLastError(), 1);
    }
    s->worker = NULL;
  }
  return s->blocked ? -1 : 1;
}
int LM_CALL lml_start(struct lml_state *s, void *module, const char *pipe,
                      uint32_t id) {
  if (!s)
    return error(NULL, 87, 0);
  if (!s->magic) {
    zero(s, sizeof(*s));
    s->magic = LML_MAGIC;
  }
  if (s->magic != LML_MAGIC)
    return error(s, 87, 0);
  int joined = lml_join(s, 0);
  if (joined <= 0)
    return joined;
  if (!lml_plan(module, pipe, id, &s->plan))
    return error(s, GetLastError(), 0);
  s->requested++;
  s->selection = s->local_fallback = 0;
  s->error = 0;
  s->exited = 0;
  zero(&s->child, sizeof(s->child));
  int captured = capture(s);
  if (captured <= 0) {
    (void)cleanup(s);
    s->skipped++;
    return s->blocked ? -1 : 0;
  }
  s->worker = CreateThread(NULL, 0, launch_worker, s, 0, &s->worker_id);
  if (!s->worker) {
    uint32_t code = GetLastError();
    (void)cleanup(s);
    return error(s, code, s->blocked != 0);
  }
  return 1;
}
int LM_CALL lml_close(struct lml_state *s, uint32_t ms) {
  if (!s)
    return error(NULL, 87, 0);
  if (!s->magic)
    return 1;
  if (lml_join(s, ms) <= 0 || !cleanup(s))
    return 0;
  s->magic = 0;
  return 1;
}
