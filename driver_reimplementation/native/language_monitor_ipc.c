/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_ipc.h"
struct lmi_peer {
  struct lmi_peer *next;
  void *pipe;
  struct lmi_overlapped io;
  uint32_t pending, length, api_count;
  unsigned char bytes[LMI_BYTES];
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
static int fail(struct lmi_state *s, uint32_t error, int fatal) {
  if (s) {
    s->last_error = error;
    if (fatal)
      s->blocked = 1;
  }
  SetLastError(error);
  return fatal ? -1 : 0;
}
static int valid(struct lmi_state *s) {
  if (!s || s->magic != LMI_MAGIC) {
    SetLastError(87);
    return 0;
  }
  return 1;
}
int LM_CALL lmi_header(void *output, uint32_t category, uint32_t event,
                       uint32_t port, uint32_t bytes) {
  if (!output) {
    SetLastError(87);
    return 0;
  }
  uint32_t words[5] = {0x534d4c5a, category, event, port, bytes};
  unsigned char *d = output;
  for (uint32_t i = 0; i < 5; i++)
    for (uint32_t j = 0; j < 4; j++)
      d[4 * i + j] = (unsigned char)(words[i] >> (8 * j));
  return 1;
}
static int close_handle(struct lmi_state *s, void **h) {
  if (!*h)
    return 1;
  if (!CloseHandle(*h))
    return fail(s, GetLastError(), 1);
  *h = NULL;
  return 1;
}
static int destroy(struct lmi_state *s, struct lmi_peer **where) {
  struct lmi_peer *p = *where;
  if (!p)
    return 1;
  if (p->pending)
    return fail(s, 996, 1);
  if (close_handle(s, &p->pipe) < 0 || close_handle(s, &p->io.event) < 0)
    return -1;
  struct lmi_peer *next = p->next;
  if (LocalFree(p))
    return fail(s, GetLastError(), 1);
  *where = next;
  return 1;
}
static struct lmi_peer *peer(struct lmi_state *s, int first) {
  struct lmi_peer *p = LocalAlloc(0x40, sizeof(*p));
  if (!p) {
    fail(s, 8, 0);
    return NULL;
  }
  /* Retain a partially constructed peer until cleanup is confirmed. */
  s->accepting = p;
  p->io.event = CreateEventW(NULL, 1, 0, NULL);
  if (!p->io.event) {
    fail(s, GetLastError(), 0);
    return NULL;
  }
  p->pipe = CreateNamedPipeA(s->name, 2u | 0x40000000u | (first ? 0x80000u : 0),
                             6, 255, 4096, 4096, 1000, &s->security);
  if (p->pipe == (void *)(intptr_t)-1) {
    p->pipe = NULL;
    fail(s, GetLastError(), 0);
    return NULL;
  }
  return p;
}
/* >0 completed, 0 completed with an I/O failure, <0 completion unknown.
 * ERROR_IO_INCOMPLETE retains the request. Invalid arguments/handles are also
 * uncertain; no caller buffer or OVERLAPPED ever resides on the stack. */
static int observe(struct lmi_state *s, struct lmi_peer *p, int writing) {
  uint32_t n = 0;
  int ok = GetOverlappedResult(p->pipe, &p->io, &n, 0);
  uint32_t e = ok ? 0 : GetLastError();
  if (!ok && (e == 996 || e == 6 || e == 87))
    return fail(s, e, 1);
  p->pending = 0;
  if (!ok)
    return fail(s, e, 0);
  if (writing && n > p->length)
    return fail(s, 13, 1);
  if (writing && n != p->length) {
    s->short_writes++;
    return fail(s, 29, 0);
  }
  return 1;
}
static int cancel(struct lmi_state *s, struct lmi_peer *p, int writing) {
  (void)CancelIo(
      p->pipe); /* Issuing thread only; cancellation is not completion. */
  (void)WaitForSingleObject(p->io.event, s->config.cancel_ms);
  return observe(s, p, writing);
}
static int write_message(struct lmi_state *s, struct lmi_peer *p,
                         const void *data, uint32_t n) {
  if (p->pending)
    return fail(s, 996, 1);
  copy(p->bytes, data, n);
  p->length = n;
  void *event = p->io.event;
  zero(&p->io, sizeof(p->io));
  p->io.event = event;
  if (!ResetEvent(event))
    return fail(s, GetLastError(), 1);
  p->pending = 1;
  /* Windows 7 requires this pointer even for overlapped writes. Its immediate
   * value is never used as a completion count; keep its storage owned too. */
  int ok = WriteFile(p->pipe, p->bytes, n, &p->api_count, &p->io);
  uint32_t e = ok ? 0 : GetLastError();
  if (!ok && e != 997) {
    p->pending = 0;
    return fail(s, e, 0);
  }
  if (!ok) {
    uint32_t wait = WaitForSingleObject(event, s->config.write_ms);
    if (wait != 0) {
      if (wait == 258)
        s->timeouts++;
      return cancel(s, p, 1);
    }
  }
  return observe(s, p, 1);
}
/* The broker lock covers the entire header/payload pair and context replay. */
static int send_locked(struct lmi_state *s, const void *header, const void *data,
                uint32_t n) {
  int delivered = 0;
  struct lmi_peer **where = &s->head;
  while (*where) {
    struct lmi_peer *p = *where;
    int r = write_message(s, p, header, 20);
    if (r > 0 && n)
      r = write_message(s, p, data, n);
    if (r < 0) {
      delivered = -1;
      break;
    }
    if (!r) {
      if (destroy(s, where) < 0) {
        delivered = -1;
        break;
      }
      s->peers--;
      s->dropped++;
    } else {
      delivered++;
      s->deliveries++;
      where = &p->next;
    }
  }
  return delivered;
}
static int replay_contexts(struct lmi_state *s, struct lmi_peer *p) {
  for (struct lmi_binding *b = s->bindings; b; b = b->next) {
    if (s->stopping || s->blocked)
      return 0;
    if (!b->context_bytes)
      continue;
    int result = write_message(s, p, b->context_header, 20);
    if (result > 0)
      result = write_message(s, p, b->context_data, b->context_bytes);
    if (result <= 0)
      return result;
    s->deliveries++;
    s->context_replays++;
  }
  return s->stopping || s->blocked ? 0 : 1;
}
static uint32_t LM_CALL server(void *context) {
  struct lmi_state *s = context;
  while (!s->stopping && !s->blocked) {
    if (!s->accepting) {
      EnterCriticalSection(&s->cs);
      uint32_t n = s->peers;
      LeaveCriticalSection(&s->cs);
      if (n >= 255) {
        uint32_t wait = WaitForSingleObject(s->stop, 50);
        if (wait == 0)
          break;
        if (wait != 258) {
          fail(s, GetLastError(), 1);
          break;
        }
        continue;
      }
      EnterCriticalSection(&s->cs);
      struct lmi_peer *created = peer(s, s->peers == 0);
      LeaveCriticalSection(&s->cs);
      if (!created) {
        if (s->accepting && destroy(s, &s->accepting) < 0)
          break;
        uint32_t r = WaitForSingleObject(s->stop, 1000);
        if (r == 0)
          break;
        if (r != 258) {
          fail(s, GetLastError(), 1);
          break;
        }
        continue;
      }
    }
    struct lmi_peer *p = s->accepting;
    p->pending = 1;
    int r = ConnectNamedPipe(p->pipe, &p->io);
    uint32_t e = r ? 0 : GetLastError();
    if (r || e == 535) {
      p->pending = 0;
      r = 1;
    } else if (e == 997) {
      void *handles[2] = {s->stop, p->io.event};
      uint32_t wait = WaitForMultipleObjects(2, handles, 0, 0xffffffffu);
      uint32_t wait_error = wait == 0xffffffffu ? GetLastError() : 13;
      if (wait == 1)
        r = observe(s, p, 0);
      else {
        r = cancel(s, p, 0);
        if (wait != 0)
          fail(s, wait_error, 1);
      }
    } else {
      p->pending = 0;
      r = fail(s, e, 0);
    }
    if (r < 0)
      break;
    if (!r || s->stopping || s->blocked) {
      if (destroy(s, &s->accepting) < 0)
        break;
    } else {
      EnterCriticalSection(&s->cs);
      r = s->stopping || s->blocked ? 0 : replay_contexts(s, p);
      if (r > 0) {
        p->next = s->head;
        s->head = p;
        s->accepting = NULL;
        s->peers++;
        s->accepted++;
      } else if (!r) {
        if (destroy(s, &s->accepting) < 0)
          r = -1;
        else
          s->dropped++;
      }
      LeaveCriticalSection(&s->cs);
      if (r < 0)
        break;
    }
  }
  s->exited = 1;
  return 0;
}
int LM_CALL lmi_initialize(struct lmi_state *s, const char *name,
                           const struct lmi_config *config) {
  if (!s || s->magic || !name || !name[0] || !config) {
    SetLastError(87);
    return 0;
  }
  size_t n = 0;
  for (; name[n] && n < 247; n++)
    if ((unsigned char)name[n] < 32 || name[n] == '\\' || name[n] == '/') {
      SetLastError(123);
      return 0;
    }
  if (!n || n == 247) {
    SetLastError(123);
    return 0;
  }
  zero(s, sizeof(*s));
  if (!InitializeCriticalSectionAndSpinCount(&s->cs, 0))
    return 0;
  s->cs_owned = 1;
  s->magic = LMI_MAGIC;
  s->config.write_ms = config->write_ms ? config->write_ms : 1000;
  s->config.cancel_ms = config->cancel_ms ? config->cancel_ms : 1000;
  s->config.join_ms = config->join_ms ? config->join_ms : 5000;
  if (s->config.write_ms == 0xffffffffu || s->config.cancel_ms == 0xffffffffu ||
      s->config.join_ms == 0xffffffffu) {
    fail(s, 87, 0);
    goto failed;
  }
  copy(s->name, "\\\\.\\pipe\\", 9);
  copy(s->name + 9, name, n + 1);
  /* No remote/anonymous access, no client right to create server instances.
   * Owner/LocalSystem/Admin retain full access; authenticated local readers
   * also receive FILE_WRITE_ATTRIBUTES for selecting message-read mode. */
  if (!ConvertStringSecurityDescriptorToSecurityDescriptorA(
          "D:(D;;GA;;;NU)(A;;GA;;;SY)(A;;GA;;;BA)(A;;GA;;;OW)(A;;0x120189;;;"
          "AU)",
          1, &s->descriptor, NULL)) {
    fail(s, GetLastError(), 0);
    goto failed;
  }
  s->security.bytes = sizeof(s->security);
  s->security.descriptor = s->descriptor;
  s->security.inherit = 0;
  s->stop = CreateEventW(NULL, 1, 0, NULL);
  if (!s->stop) {
    fail(s, GetLastError(), 0);
    goto failed;
  }
  if (!peer(s, 1))
    goto failed;
  s->thread = CreateThread(NULL, 0, server, s, 0, NULL);
  if (!s->thread) {
    fail(s, GetLastError(), 0);
    goto failed;
  }
  return 1;
failed: {
  uint32_t e = s->last_error;
  (void)lmi_close(s);
  SetLastError(e);
  return 0;
}
}
int LM_CALL lmi_notify(struct lmi_binding *b, uint32_t category, uint32_t event,
                       const void *data, uint32_t n) {
  if (!b || b->magic != LMI_BINDING || !valid(b->broker) || !b->port ||
      b->port->magic != LMN_PORT_MAGIC || n > LMI_BYTES || (!data && n)) {
    SetLastError(87);
    return 0;
  }
  if (!b->port->notifications)
    return 0;
  unsigned char header[20];
  (void)lmi_header(header, category, event, b->port->port_id, n);
  struct lmi_state *s = b->broker;
  EnterCriticalSection(&s->cs);
  if (s->blocked || s->stopping) {
    int r = fail(s, s->blocked ? 5023 : 995, s->blocked != 0);
    LeaveCriticalSection(&s->cs);
    return r;
  }
  if (!category && event == 4 && n == 4) {
    const unsigned char *p = data;
    uint32_t job = (uint32_t)p[0] | (uint32_t)p[1] << 8 |
                   (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
    if (b->context_bytes && b->context_job == job)
      b->context_bytes = 0;
  }
  int result = send_locked(s, header, data, n);
  LeaveCriticalSection(&s->cs);
  return result;
}
int LM_CALL lmi_context(struct lmi_binding *b, const uint16_t *port,
                        const uint16_t *printer, uint32_t job) {
  if (!b || b->magic != LMI_BINDING || !valid(b->broker) || !b->port ||
      b->port->magic != LMN_PORT_MAGIC || (!port != !printer)) {
    SetLastError(87);
    return 0;
  }
  uint32_t lengths[2] = {0, 0};
  const uint16_t *names[2] = {port, printer};
  if (port) {
    for (unsigned i = 0; i < 2; i++) {
      while (lengths[i] < LMI_CONTEXT_UNITS && names[i][lengths[i]])
        lengths[i]++;
      if (!lengths[i] || lengths[i] == LMI_CONTEXT_UNITS) {
        SetLastError(111);
        return 0;
      }
      lengths[i]++;
    }
  }
  struct lmi_state *s = b->broker;
  EnterCriticalSection(&s->cs);
  if (s->blocked || s->stopping) {
    int r = fail(s, s->blocked ? 5023 : 995, s->blocked != 0);
    LeaveCriticalSection(&s->cs);
    return r;
  }
  b->context_bytes = 0;
  if (!port) {
    LeaveCriticalSection(&s->cs);
    return 1;
  }
  uint32_t at = 0;
  for (unsigned i = 0; i < 2; i++)
    for (uint32_t j = 0; j < lengths[i]; j++) {
      b->context_data[at++] = (unsigned char)names[i][j];
      b->context_data[at++] = (unsigned char)(names[i][j] >> 8);
    }
  /* Both acquired variants append a four-byte zero after the two strings. */
  for (unsigned i = 0; i < 4; i++)
    b->context_data[at++] = 0;
  b->context_job = job;
  b->context_bytes = at;
  (void)lmi_header(b->context_header, 0, 1, b->port->port_id, at);
  s->context_updates++;
  int result = send_locked(s, b->context_header, b->context_data, at);
  LeaveCriticalSection(&s->cs);
  return result < 0 ? result : 1;
}
static int notify(void *ctx, uint32_t category, uint32_t event,
                  const void *data, uint32_t n) {
  return lmi_notify(ctx, category, event, data, n);
}
static int broadcast(void *ctx, const uint32_t *packet, uint32_t n) {
  struct lmi_binding *b = ctx;
  if (n != 20 || !packet || packet[0] != 0x534d4c5a || packet[1] ||
      packet[3] != b->port->port_id)
    return fail(b->broker, 87, 1);
  b->job_ack = 0;
  if (packet[2] == 4 && packet[4] == 4) {
    b->job = b->port->current_job;
    unsigned char payload[4];
    for (uint32_t i = 0; i < 4; i++)
      payload[i] = (unsigned char)(b->job >> (8 * i));
    int r = lmi_notify(b, 0, 4, payload, 4);
    if (r > 0)
      b->job_ack = 1;
    return r;
  }
  if (packet[4])
    return fail(b->broker, 87, 1);
  return lmi_notify(b, packet[1], packet[2], NULL, 0);
}
static int job_signal(void *ctx, uint32_t job) {
  struct lmi_binding *b = ctx;
  if (!b->job_ack || job != b->job)
    return fail(b->broker, 5023, 1);
  b->job_ack = 0;
  return 1; /* Payload already sent atomically with its header. */
}
static int listener_close(void *ctx, void *listener) {
  struct lmi_binding *b = ctx;
  return b->callbacks.listener_close(b->callbacks.context, listener);
}
static void ui_notify(void *ctx, void *target, uint32_t code) {
  struct lmi_binding *b = ctx;
  b->callbacks.ui_notify(b->callbacks.context, target, code);
}
static int read_setting(void *ctx, const char *n, uint32_t *v) {
  struct lmi_binding *b = ctx;
  return b->delegate.read_setting(b->delegate.context, n, v);
}
static int write_setting(void *ctx, const char *n, uint32_t v) {
  struct lmi_binding *b = ctx;
  return b->delegate.write_setting(b->delegate.context, n, v);
}
static int online(void *ctx, int v) {
  struct lmi_binding *b = ctx;
  return b->delegate.online(b->delegate.context, v);
}
static int pending_job(void *ctx, uint32_t job, uint32_t command) {
  struct lmi_binding *b = ctx;
  return b->delegate.pending_job(b->delegate.context, job, command);
}
static int deleting(void *ctx) {
  struct lmi_binding *b = ctx;
  return b->delegate.deleting(b->delegate.context);
}
static int events(void *ctx, uint32_t bits) {
  struct lmi_binding *b = ctx;
  return b->delegate.events(b->delegate.context, bits);
}
static int status(void *ctx, uint32_t severity, uint32_t mask) {
  struct lmi_binding *b = ctx;
  return b->delegate.status(b->delegate.context, severity, mask);
}
static int store_report(void *ctx, const char *section, const void *data,
                        uint32_t n) {
  struct lmi_binding *b = ctx;
  return b->delegate.store_report(b->delegate.context, section, data, n);
}
static int class_hook(void *ctx, const char *data, uint32_t n) {
  struct lmi_binding *b = ctx;
  return b->delegate.class_hook(b->delegate.context, data, n);
}
static int status_gate(void *ctx) {
  struct lmi_binding *b = ctx;
  return b->delegate.status_gate(b->delegate.context);
}
int LM_CALL lmi_attach(struct lmi_binding *b, struct lmi_state *s,
                       struct lmn_port *p, const struct lmp_effects *delegate,
                       struct lmp_effects *out) {
  if (!b || b->magic || !valid(s) || !p || p->magic != LMN_PORT_MAGIC ||
      !delegate || !out || (p->listener && !p->callbacks.listener_close) ||
      (p->ui_target && !p->callbacks.ui_notify)) {
    SetLastError(87);
    return 0;
  }
  EnterCriticalSection(&p->cs);
  EnterCriticalSection(&s->cs);
  if (p->active || p->busy || p->blocked ||
      p->callbacks.broadcast == broadcast || s->blocked || s->stopping ||
      s->references == UINT32_MAX) {
    LeaveCriticalSection(&s->cs);
    LeaveCriticalSection(&p->cs);
    SetLastError(170);
    return 0;
  }
  zero(b, sizeof(*b));
  b->broker = s;
  b->port = p;
  copy(&b->callbacks, &p->callbacks, sizeof(b->callbacks));
  copy(&b->delegate, delegate, sizeof(b->delegate));
  b->magic = LMI_BINDING;
  b->next = s->bindings;
  s->bindings = b;
  s->references++;
  p->callbacks.context = b;
  p->callbacks.broadcast = broadcast;
  p->callbacks.job_signal = job_signal;
  p->callbacks.listener_close =
      b->callbacks.listener_close ? listener_close : NULL;
  p->callbacks.ui_notify = b->callbacks.ui_notify ? ui_notify : NULL;
  zero(out, sizeof(*out));
  out->context = b;
  out->notify = notify;
  out->read_setting = b->delegate.read_setting ? read_setting : NULL;
  out->write_setting = b->delegate.write_setting ? write_setting : NULL;
  out->online = b->delegate.online ? online : NULL;
  out->pending_job = b->delegate.pending_job ? pending_job : NULL;
  out->deleting = b->delegate.deleting ? deleting : NULL;
  out->events = b->delegate.events ? events : NULL;
  out->status = b->delegate.status ? status : NULL;
  out->store_report = b->delegate.store_report ? store_report : NULL;
  out->class_hook = b->delegate.class_hook ? class_hook : NULL;
  out->status_gate = b->delegate.status_gate ? status_gate : NULL;
  LeaveCriticalSection(&s->cs);
  LeaveCriticalSection(&p->cs);
  return 1;
}
int LM_CALL lmi_release(struct lmi_binding *b) {
  if (!b || b->magic != LMI_BINDING || !valid(b->broker)) {
    SetLastError(87);
    return 0;
  }
  if (b->port->magic || b->port->active || b->port->cs_owned) {
    SetLastError(170);
    return 0;
  }
  EnterCriticalSection(&b->broker->cs);
  struct lmi_binding **where = &b->broker->bindings;
  while (*where && *where != b)
    where = &(*where)->next;
  if (!*where || !b->broker->references) {
    (void)fail(b->broker, 13, 1);
    LeaveCriticalSection(&b->broker->cs);
    return 0;
  }
  *where = b->next;
  b->next = NULL;
  b->context_bytes = 0;
  b->broker->references--;
  LeaveCriticalSection(&b->broker->cs);
  b->magic = 0;
  return 1;
}
int LM_CALL lmi_stop(struct lmi_state *s, uint32_t ms) {
  if (!valid(s))
    return 0;
  s->stopping = 1;
  if (s->stop && !SetEvent(s->stop))
    return fail(s, GetLastError(), 1);
  if (!s->thread)
    return 1;
  if (s->close_failed)
    return fail(s, 5023, 1);
  uint32_t r = WaitForSingleObject(s->thread, ms ? ms : s->config.join_ms);
  if (r != 0)
    return fail(s, r == 258 ? 1460 : GetLastError(), 0);
  uint32_t code;
  if (!GetExitCodeThread(s->thread, &code))
    return fail(s, GetLastError(), 0);
  if (code == 259)
    return fail(s, 5023, 0);
  if (close_handle(s, &s->thread) < 0) {
    s->close_failed = 1;
    return 0;
  }
  return 1;
}
int LM_CALL lmi_close(struct lmi_state *s) {
  if (!valid(s))
    return 0;
  EnterCriticalSection(&s->cs);
  uint32_t refs = s->references;
  LeaveCriticalSection(&s->cs);
  if (refs) {
    SetLastError(170);
    return 0;
  }
  if (s->bindings) {
    (void)fail(s, 13, 1);
    return 0;
  }
  if (lmi_stop(s, 0) <= 0 || s->blocked)
    return 0;
  if (destroy(s, &s->accepting) < 0)
    return 0;
  while (s->head) {
    if (destroy(s, &s->head) < 0)
      return 0;
    s->peers--;
  }
  if (close_handle(s, &s->stop) < 0)
    return 0;
  if (s->descriptor) {
    if (LocalFree(s->descriptor)) {
      (void)fail(s, GetLastError(), 1);
      return 0;
    }
    s->descriptor = NULL;
  }
  DeleteCriticalSection(&s->cs);
  s->cs_owned = 0;
  s->magic = 0;
  return 1;
}
