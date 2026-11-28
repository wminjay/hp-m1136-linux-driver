/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads; synthetic pipes. */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_ipc.h"
#define LM_WORKERS_FIXTURE_LINKAGE static __attribute__((unused))
#define main old_workers_main
#define CreateThread old_CreateThread
#define CloseHandle old_CloseHandle
#include "test_language_monitor_workers.c"
#undef main
#undef CreateThread
#undef CloseHandle
#undef LM_WORKERS_FIXTURE_LINKAGE
struct pipe {
  unsigned type, closed, connected, canceled, complete, accepted;
  uint32_t result, bytes;
  struct lmi_overlapped *io;
  pthread_t issuer;
  const unsigned char *borrowed;
  unsigned char expected[4096];
  uint32_t length;
  unsigned messages;
  struct {
    uint32_t size;
    unsigned char bytes[4096];
  } data[128];
};
static struct {
  struct lmi_state broker;
  struct lmi_binding binding;
  struct lmp_effects effects;
  struct pipe *pipes[64];
  unsigned pipes_n, creates, connects, writes, cancels, pipe_closes,
      descriptor_calls;
  _Atomic unsigned permit;
  unsigned create_fail, connect_fail, descriptor_fail, async_connect,
      connected_race, write_fail, write_short, write_over, async_write,
      write_hang, cancel_hang, close_fail, observe_invalid, wait_multiple_fail,
      thread_close_fail;
  unsigned listener_calls, ui_calls;
} g;
void *CreateThread(void *a, size_t b, lmw_thread_proc c, void *d, uint32_t e,
                   uint32_t *f) {
  uint32_t id;
  return old_CreateThread(a, b, c, d, e, f ? f : &id);
}
int CloseHandle(void *handle) {
  unsigned type = *(unsigned *)handle;
  if (type != 3) {
    if (type == 2 && g.thread_close_fail) {
      SetLastError(6);
      return 0;
    }
    return old_CloseHandle(handle);
  }
  struct pipe *p = handle;
  assert(!pthread_mutex_lock(&h.mutex));
  assert(!p->closed && (!p->io || p->complete));
  unsigned n = ++g.pipe_closes;
  if (n == g.close_fail) {
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(6);
    return 0;
  }
  p->closed = 1;
  assert(!pthread_mutex_unlock(&h.mutex));
  return 1;
}
int ConvertStringSecurityDescriptorToSecurityDescriptorA(const char *text,
                                                         uint32_t revision,
                                                         void **out,
                                                         uint32_t *size) {
  assert(revision == 1 && out && !size);
  assert(!strcmp(
      text,
      "D:(D;;GA;;;NU)(A;;GA;;;SY)(A;;GA;;;BA)(A;;GA;;;OW)(A;;0x120189;;;AU)"));
  g.descriptor_calls++;
  if (g.descriptor_fail) {
    SetLastError(5);
    return 0;
  }
  *out = LocalAlloc(0x40, 64);
  return *out != NULL;
}
void *CreateNamedPipeA(const char *name, uint32_t access, uint32_t mode,
                       uint32_t max, uint32_t out, uint32_t in,
                       uint32_t timeout, void *security) {
  assert(!strcmp(name, "\\\\.\\pipe\\m1136-fixture"));
  struct lmi_security *s = security;
  assert(s && s->bytes == sizeof(*s) && s->descriptor == g.broker.descriptor &&
         !s->inherit);
  assert(mode == 6 && max == 255 && out == 4096 && in == 4096 &&
         timeout == 1000);
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned n = ++g.creates;
  assert(access == (2u | 0x40000000u | ((!g.broker.peers) ? 0x80000u : 0)));
  if (n == g.create_fail) {
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(5);
    return (void *)(intptr_t)-1;
  }
  assert(g.pipes_n < 64);
  struct pipe *p = calloc(1, sizeof(*p));
  assert(p);
  p->type = 3;
  g.pipes[g.pipes_n++] = p;
  assert(!pthread_mutex_unlock(&h.mutex));
  return p;
}
int ConnectNamedPipe(void *handle, struct lmi_overlapped *io) {
  struct pipe *p = handle;
  assert(io && io->event);
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned n = ++g.connects;
  if (g.connect_fail == n) {
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(232);
    return 0;
  }
  p->io = io;
  p->issuer = pthread_self();
  if (g.permit) {
    g.permit--;
    p->connected = 1;
    p->complete = 1;
    p->accepted = 1;
  }
  if (p->connected && !g.async_connect) {
    int race = g.connected_race;
    assert(!pthread_mutex_unlock(&h.mutex));
    if (race) {
      SetLastError(535);
      return 0;
    }
    return 1;
  }
  if (p->connected)
    assert(SetEvent(io->event));
  assert(!pthread_mutex_unlock(&h.mutex));
  SetLastError(997);
  return 0;
}
uint32_t WaitForMultipleObjects(uint32_t n, void *const *handles, int all,
                                uint32_t ms) {
  assert(n == 2 && !all && ms == UINT32_MAX);
  if (g.wait_multiple_fail) {
    SetLastError(6);
    return UINT32_MAX;
  }
  for (;;) {
    for (unsigned i = 0; i < n; i++)
      if (WaitForSingleObject(handles[i], 0) == 0)
        return i;
    assert(!pthread_mutex_lock(&h.mutex));
    for (unsigned i = 0; i < g.pipes_n; i++) {
      struct pipe *p = g.pipes[i];
      if (!p->closed && !p->connected && p->io && g.permit) {
        g.permit--;
        p->connected = 1;
        p->complete = 1;
        p->accepted = 1;
        assert(SetEvent(p->io->event));
        break;
      }
    }
    assert(!pthread_mutex_unlock(&h.mutex));
    Sleep(1);
  }
}
int WriteFile(void *handle, const void *data, uint32_t n, uint32_t *actual,
              void *ov) {
  struct pipe *p = handle;
  assert(p && p->type == 3 && !p->closed && p->connected && actual && n &&
         n <= 4096 && ov);
  *actual = 0xdeadbeef; /* Deliberately unreliable asynchronous API count. */
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned call = ++g.writes;
  p->io = ov;
  p->issuer = pthread_self();
  p->borrowed = data;
  memcpy(p->expected, data, n);
  p->length = n;
  p->result = 0;
  p->canceled = 0;
  if (call == g.write_fail) {
    p->complete = 1;
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(109);
    return 0;
  }
  p->bytes = call == g.write_short ? n - 1 : call == g.write_over ? n + 1 : n;
  p->complete = !g.write_hang;
  if (p->complete) {
    assert(p->messages < 128);
    p->data[p->messages].size = n;
    memcpy(p->data[p->messages++].bytes, data, n);
    assert(SetEvent(((struct lmi_overlapped *)ov)->event));
  }
  int async = g.async_write || g.write_hang;
  assert(!pthread_mutex_unlock(&h.mutex));
  if (async) {
    SetLastError(997);
    return 0;
  }
  return 1;
}
int GetOverlappedResult(void *handle, struct lmi_overlapped *io, uint32_t *n,
                        int wait) {
  struct pipe *p = handle;
  assert(p->io == io && n && !wait && !p->closed);
  assert(!pthread_mutex_lock(&h.mutex));
  if (g.observe_invalid) {
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(6);
    return 0;
  }
  if (!p->complete) {
    assert(!pthread_mutex_unlock(&h.mutex));
    SetLastError(996);
    return 0;
  }
  if (p->length)
    assert(!memcmp(p->borrowed, p->expected, p->length));
  *n = p->bytes;
  uint32_t e = p->result;
  assert(!pthread_mutex_unlock(&h.mutex));
  if (e) {
    SetLastError(e);
    return 0;
  }
  return 1;
}
int CancelIo(void *handle) {
  struct pipe *p = handle;
  assert(!pthread_mutex_lock(&h.mutex));
  assert(p->io && !p->closed && pthread_equal(p->issuer, pthread_self()));
  g.cancels++;
  if (!g.cancel_hang) {
    p->complete = 1;
    p->result = 995;
    p->canceled = 1;
    assert(SetEvent(p->io->event));
  }
  assert(!pthread_mutex_unlock(&h.mutex));
  return 1;
}
static void until_peers(unsigned target) {
  uint32_t start = GetTickCount();
  for (;;) {
    EnterCriticalSection(&g.broker.cs);
    unsigned n = g.broker.peers;
    LeaveCriticalSection(&g.broker.cs);
    if (n == target)
      return;
    assert(GetTickCount() - start < 3000);
    Sleep(1);
  }
}
static void start(unsigned peers) {
  g.permit = peers;
  struct lmi_config config = {10, 10, 3000};
  assert(lmi_initialize(&g.broker, "m1136-fixture", &config));
  until_peers(peers);
}
static int listener(void *ctx, void *handle) {
  assert(ctx == &g && handle == (void *)(uintptr_t)0x44);
  g.listener_calls++;
  return 1;
}
static void ui(void *ctx, void *target, uint32_t code) {
  assert(ctx == &g && target == (void *)(uintptr_t)0x55 && code == 3);
  g.ui_calls++;
}
static void attach(void) {
  h.all_done = CreateEventW(NULL, 1, 0, NULL);
  struct lmn_config cfg = {0};
  cfg.os_major = 6;
  cfg.port_id = 0x98765432;
  cfg.all_done = h.all_done;
  cfg.callbacks.context = &g;
  cfg.callbacks.listener_close = listener;
  cfg.callbacks.ui_notify = ui;
  assert(lmn_port_initialize(&h.port, "Printer", &cfg));
  struct lmw_config w = config();
  assert(lmi_attach(&g.binding, &g.broker, &h.port, &w.effects, &g.effects));
  h.port.notifications = 1;
}
static struct pipe *connected(unsigned index) {
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned n = 0;
  for (unsigned i = 0; i < g.pipes_n; i++)
    if (g.pipes[i]->accepted && !g.pipes[i]->closed) {
      if (n++ == index) {
        struct pipe *p = g.pipes[i];
        assert(!pthread_mutex_unlock(&h.mutex));
        return p;
      }
    }
  assert(0);
  return NULL;
}
static void normal_close(void) {
  if (g.binding.magic) {
    assert(lmn_port_close(&h.port));
    assert(lmi_release(&g.binding));
  }
  assert(lmi_close(&g.broker));
}
static void *sender(void *ctx) {
  uint32_t id = (uint32_t)(uintptr_t)ctx;
  for (uint32_t n = 0; n < 10; n++) {
    uint32_t body[2] = {id, n};
    assert(lmi_notify(&g.binding, 2, 18, body, 8) == 2);
  }
  return NULL;
}
static void wait_connect(void) {
  uint32_t tick = GetTickCount();
  for (;;) {
    assert(!pthread_mutex_lock(&h.mutex));
    unsigned n = g.connects;
    assert(!pthread_mutex_unlock(&h.mutex));
    if (n)
      break;
    assert(GetTickCount() - tick < 3000);
    Sleep(1);
  }
}
static void cleanup(void) {
  /* Synthetic-only teardown after retained ownership assertions. */
  if (g.broker.thread) {
    g.broker.stopping = 1;
    assert(SetEvent(g.broker.stop));
    assert(!WaitForSingleObject(g.broker.thread, 3000));
  }
  teardown();
  for (unsigned i = 0; i < g.pipes_n; i++)
    free(g.pipes[i]);
}
#ifndef LM_IPC_FIXTURE_MAIN
#define LM_IPC_FIXTURE_MAIN main
#endif
#ifndef LM_IPC_FIXTURE_LINKAGE
#define LM_IPC_FIXTURE_LINKAGE
#endif
LM_IPC_FIXTURE_LINKAGE int LM_IPC_FIXTURE_MAIN(int argc, char **argv) {
  assert(argc == 2);
  const char *s = argv[1];
  assert(!pthread_mutex_init(&h.mutex, NULL) &&
         !pthread_cond_init(&h.cv, NULL));
  if (!strcmp(s, "invalid")) {
    struct lmi_config c = {0};
    struct lmp_effects d = {0}, out;
    assert(!lmi_initialize(NULL, NULL, NULL));
    assert(!lmi_initialize(&g.broker, "a/b", &c));
    assert(!lmi_initialize(&g.broker, "", &c));
    assert(!lmi_header(NULL, 0, 0, 0, 0));
    assert(!lmi_notify(NULL, 0, 0, NULL, 0));
    assert(!lmi_attach(NULL, NULL, NULL, &d, &out));
    assert(!lmi_release(NULL) && !lmi_stop(NULL, 1) && !lmi_close(NULL));
  } else if (!strcmp(s, "header")) {
    unsigned char bytes[20],
        expected[20] = {0x5a, 0x4c, 0x4d, 0x53, 2,    0,    0,
                        0,    18,   0,    0,    0,    0x32, 0x54,
                        0x76, 0x98, 0xff, 0xff, 0xff, 0xff};
    assert(lmi_header(bytes, 2, 18, 0x98765432, UINT32_MAX) &&
           !memcmp(bytes, expected, 20));
  } else if (!strcmp(s, "descriptor-fail") || !strcmp(s, "create-fail") ||
             !strcmp(s, "event-fail") || !strcmp(s, "thread-fail")) {
    if (!strcmp(s, "descriptor-fail"))
      g.descriptor_fail = 1;
    if (!strcmp(s, "create-fail"))
      g.create_fail = 1;
    if (!strcmp(s, "event-fail"))
      h.event_fail = 2;
    if (!strcmp(s, "thread-fail"))
      h.thread_fail = 1;
    struct lmi_config c = {0};
    assert(!lmi_initialize(&g.broker, "m1136-fixture", &c));
    assert(!g.broker.magic && !g.broker.descriptor && !g.broker.accepting);
  } else if (!strcmp(s, "empty") || !strcmp(s, "accept-cancel-pending") ||
             !strcmp(s, "wait-fail")) {
    if (!strcmp(s, "wait-fail"))
      g.wait_multiple_fail = 1;
    start(0);
    wait_connect();
    if (!strcmp(s, "accept-cancel-pending")) {
      g.cancel_hang = 1;
      assert(lmi_stop(&g.broker, 3000));
      assert(g.broker.blocked && g.broker.accepting && !lmi_close(&g.broker));
    } else if (!strcmp(s, "wait-fail")) {
      uint32_t tick = GetTickCount();
      while (!g.broker.exited) {
        assert(GetTickCount() - tick < 3000);
        Sleep(1);
      }
      assert(g.broker.blocked && g.broker.last_error == 6 &&
             !lmi_close(&g.broker));
    } else {
      normal_close();
      assert(g.cancels == 1);
    }
  } else if (!strcmp(s, "connect-fail")) {
    g.connect_fail = 1;
    start(1);
    normal_close();
  } else {
    if (!strcmp(s, "async-connect"))
      g.async_connect = 1;
    if (!strcmp(s, "connected-race"))
      g.connected_race = 1;
    start(2);
    attach();
    if (!strcmp(s, "disabled")) {
      h.port.notifications = 0;
      assert(!lmi_notify(&g.binding, 2, 0, "a", 1));
      assert(!g.writes);
    } else if (!strcmp(s, "references")) {
      assert(!lmi_close(&g.broker) && GetLastError() == 170 &&
             !g.broker.stopping);
      assert(!lmi_release(&g.binding));
    } else if (!strcmp(s, "attach-busy")) {
      struct lmi_binding b = {0};
      h.port.active = 1;
      assert(!lmi_attach(&b, &g.broker, &h.port, &g.effects, &g.effects));
      h.port.active = 0;
    } else if (!strcmp(s, "attach-twice")) {
      struct lmi_binding b = {0};
      assert(!lmi_attach(&b, &g.broker, &h.port, &g.effects, &g.effects));
      assert(g.broker.references == 1);
    } else if (!strcmp(s, "bad-payload")) {
      assert(!lmi_notify(&g.binding, 2, 18, NULL, 1) &&
             !lmi_notify(&g.binding, 2, 18, "a", 4097) && !g.writes);
    } else if (!strcmp(s, "stop-reobserve") || !strcmp(s, "stop-exit-fail")) {
      void *thread = g.broker.thread;
      if (!strcmp(s, "stop-reobserve")) {
        h.worker.reader = thread;
        h.wait_fail = 1;
      } else
        h.exit_fail = 1;
      assert(!lmi_stop(&g.broker, 3000) && g.broker.thread == thread);
      h.worker.reader = NULL;
      h.wait_fail = 0;
      h.exit_fail = 0;
    } else if (!strcmp(s, "stop-close-fail")) {
      g.thread_close_fail = 1;
      assert(!lmi_stop(&g.broker, 3000));
      assert(g.broker.thread && g.broker.blocked && g.broker.close_failed);
    } else if (!strcmp(s, "concurrent")) {
      pthread_t threads[4];
      for (uintptr_t i = 0; i < 4; i++)
        assert(!pthread_create(&threads[i], NULL, sender, (void *)i));
      for (unsigned i = 0; i < 4; i++)
        assert(!pthread_join(threads[i], NULL));
      for (unsigned i = 0; i < 2; i++) {
        struct pipe *p = connected(i);
        assert(p->messages == 80);
        unsigned seen[4][10] = {{0}};
        for (unsigned j = 0; j < 80; j += 2) {
          assert(p->data[j].size == 20 && p->data[j + 1].size == 8);
          uint32_t body[2];
          memcpy(body, p->data[j + 1].bytes, 8);
          assert(body[0] < 4 && body[1] < 10 && !seen[body[0]][body[1]]++);
        }
      }
    } else if (!strcmp(s, "completion")) {
      h.port.current_job = 0x89abcdef;
      uint32_t packet[5] = {0x534d4c5a, 0, 4, 0x98765432, 4};
      assert(h.port.callbacks.broadcast(h.port.callbacks.context, packet, 20) ==
             2);
      assert(h.port.callbacks.job_signal(h.port.callbacks.context,
                                         0x89abcdef) == 1);
      for (unsigned i = 0; i < 2; i++) {
        struct pipe *p = connected(i);
        assert(p->messages == 2 && p->data[1].size == 4 &&
               !memcmp(p->data[1].bytes, "\xef\xcd\xab\x89", 4));
      }
    } else if (!strcmp(s, "forwarding")) {
      assert(g.effects.read_setting && g.effects.write_setting &&
             g.effects.online && g.effects.deleting && g.effects.status &&
             g.effects.store_report);
      h.port.callbacks.ui_notify(h.port.callbacks.context,
                                 (void *)(uintptr_t)0x55, 3);
      assert(h.port.callbacks.listener_close(h.port.callbacks.context,
                                             (void *)(uintptr_t)0x44));
      assert(g.ui_calls == 1 && g.listener_calls == 1);
    } else if (!strcmp(s, "worker") || !strcmp(s, "worker-completion")) {
      job(123, 1);
      struct lmw_config c = config();
      c.effects = g.effects;
      assert(lmw_initialize(&h.worker, &h.base, &h.port, &c) &&
             lmw_start(&h.worker));
      if (!strcmp(s, "worker-completion")) {
        atomic_store(&h.port.outstanding, 1);
        h.port.listener = (void *)(uintptr_t)0x44;
        h.port.ui_target = (void *)(uintptr_t)0x55;
        assert(lmw_bind(&h.worker, &h.system, &h.end, &h.stream, NULL));
        language();
        finish_deferred();
        feed("@PJL USTATUS JOB\r\nEND NAME=\"123\"\r\n\f");
        until_completed(1);
        assert(lmw_unbind(&h.worker));
        assert(g.writes == 10 && g.listener_calls == 1 && g.ui_calls == 1 &&
               !g.binding.job_ack);
        for (unsigned i = 0; i < 2; i++) {
          struct pipe *p = connected(i);
          assert(p->messages == 5 && p->data[0].bytes[8] == 1 &&
                 p->data[2].bytes[8] == 10 && p->data[3].bytes[8] == 4 &&
                 p->data[4].size == 4 && p->data[4].bytes[0] == 123);
        }
      } else {
        feed("@PJL USTATUS JOB\r\nSTART NAME=\"123\"\r\n\f");
        until_frames(1);
        assert(g.writes == 4);
      }
      assert(lmw_stop(&h.worker, 1) && lmw_close(&h.worker));
    } else {
      if (!strcmp(s, "async-write"))
        g.async_write = 1;
      if (!strcmp(s, "broken-header"))
        g.write_fail = 1;
      if (!strcmp(s, "broken-payload"))
        g.write_fail = 2;
      if (!strcmp(s, "short-header"))
        g.write_short = 1;
      if (!strcmp(s, "short-payload"))
        g.write_short = 2;
      if (!strcmp(s, "overcount"))
        g.write_over = 1;
      if (!strcmp(s, "timeout") || !strcmp(s, "cancel-pending"))
        g.write_hang = 1;
      if (!strcmp(s, "cancel-pending"))
        g.cancel_hang = 1;
      if (!strcmp(s, "close-fail")) {
        g.write_fail = 1;
        g.close_fail = 1;
      }
      if (!strcmp(s, "free-fail")) {
        g.write_fail = 1;
        h.free_fail = 1;
      }
      int r = lmi_notify(&g.binding, 2, 18, "payload", 7);
      int fatal = !strcmp(s, "overcount") || !strcmp(s, "cancel-pending") ||
                  !strcmp(s, "close-fail") || !strcmp(s, "free-fail");
      if (fatal) {
        assert(r < 0 && g.broker.blocked);
        unsigned n = g.writes;
        assert(lmi_notify(&g.binding, 2, 18, "retry", 5) < 0 && g.writes == n);
      } else if (!strcmp(s, "timeout")) {
        assert(!r && g.broker.timeouts == 2 && g.broker.dropped == 2);
      } else if (g.write_fail || g.write_short) {
        assert(r == 1 && g.broker.dropped == 1);
      } else {
        assert(r == 2 && g.writes == 4);
        for (unsigned i = 0; i < 2; i++) {
          struct pipe *p = connected(i);
          assert(p->messages == 2 && p->data[0].size == 20 &&
                 p->data[1].size == 7 &&
                 !memcmp(p->data[1].bytes, "payload", 7));
        }
      }
    }
    if (g.broker.blocked) {
      assert(lmn_port_close(&h.port) && lmi_release(&g.binding));
      assert(!lmi_close(&g.broker));
    } else
      normal_close();
  }
  cleanup();
  printf("%s language monitor IPC passed; pthread pipe model only\n", s);
  return 0;
}
