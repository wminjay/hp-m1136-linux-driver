/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic identities/processes
 * only. No native token, child process, privilege or desktop operation is
 * performed. */
#ifndef M1136_LAUNCH_FAKES_H
#define M1136_LAUNCH_FAKES_H
#include "language_monitor_launch.h"
static struct {
  unsigned thread_user, process_user, deny_thread, worker_user, duplicate_fail,
      token_invalid, token_session_fail, wts_fail, wts_wrong, wts_service,
      environment_fail, environment_null, environment_uncertain, destroy_fail,
      process_fail, process_uncertain, process_partial, fallback_fail,
      fallback_uncertain, identity_change, open_uncertain, duplicate_uncertain;
  const uint16_t *module;
  _Atomic unsigned console, console_calls, console_switch, process_opens,
      thread_opens, duplicates, wts, environment_creates, environment_destroys,
      as_user, as_self, entered, hold;
  uint16_t environment[4], last_command[LML_COMMAND];
  struct {
    void *handle;
    unsigned user, session;
  } tokens[128];
  unsigned tokens_n;
} la;
static void *launch_token(unsigned user, unsigned session) {
  assert(la.tokens_n < 128);
  unsigned n = la.tokens_n++;
  void *p = CreateEventW(NULL, 1, 0, NULL);
  assert(p);
  la.tokens[n].handle = p;
  la.tokens[n].user = user;
  la.tokens[n].session = session;
  return p;
}
static unsigned launch_session(unsigned user) {
  return user == 1 ? 7 : user == 3 ? 8 : 0;
}
uint32_t GetModuleFileNameW(void *module, uint16_t *out, uint32_t cap) {
  assert(module && out && cap == LML_PATH);
  const uint16_t *path = la.module ? la.module : u"C:\\Driver Lab\\monitor.dll";
  uint32_t n = 0;
  while (path[n])
    n++;
  if (n >= cap) {
    SetLastError(122);
    return cap;
  }
  memcpy(out, path, (n + 1) * 2);
  return n;
}
void *GetCurrentProcess(void) { return (void *)(uintptr_t)1136; }
void *GetCurrentThread(void) { return (void *)(intptr_t)-2; }
int OpenThreadToken(void *thread, uint32_t access, int self, void **out) {
  assert(thread == GetCurrentThread() && (access == 0xa || access == 8) &&
         self == 1 && out && !*out);
  la.thread_opens++;
  unsigned user = current_thread ? la.worker_user : la.thread_user;
  if (!current_thread && la.open_uncertain) {
    *out = launch_token(1, 7);
    SetLastError(5);
    return 0;
  }
  if (!user) {
    SetLastError(!current_thread && la.deny_thread ? 5 : 1008);
    return 0;
  }
  *out = launch_token(user, launch_session(user));
  return 1;
}
int OpenProcessToken(void *process, uint32_t access, void **out) {
  assert(process == GetCurrentProcess() && (access == 0xa || access == 8) &&
         out && !*out);
  la.process_opens++;
  if (!la.process_user) {
    SetLastError(5);
    return 0;
  }
  unsigned user = la.process_user;
  if (current_thread && la.identity_change)
    user = 3;
  *out = launch_token(user, launch_session(user));
  return 1;
}
int GetTokenInformation(void *token, uint32_t kind, void *data, uint32_t cap,
                        uint32_t *needed) {
  unsigned n = 0;
  while (n < la.tokens_n && la.tokens[n].handle != token)
    n++;
  assert(n < la.tokens_n && data && needed);
  if (kind == 12) {
    assert(cap == 4);
    if (la.token_session_fail) {
      SetLastError(5);
      return 0;
    }
    memcpy(data, &la.tokens[n].session, 4);
    *needed = 4;
    return 1;
  }
  assert(kind == 1 && cap == 128);
  struct token_user {
    void *sid;
    uint32_t attributes;
  };
  unsigned char *sid = (unsigned char *)data + sizeof(struct token_user);
  unsigned service = la.tokens[n].user >= 18;
  unsigned char value[16] = {
      1, service ? 1 : 2, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0};
  value[8] = (unsigned char)(service ? la.tokens[n].user : 21);
  value[12] = (unsigned char)la.tokens[n].user;
  memcpy(sid, value, service ? 12 : 16);
  void *address = la.token_invalid ? (void *)((uintptr_t)data + 127) : sid;
  memcpy(data, &address, sizeof(address));
  *needed = (uint32_t)sizeof(struct token_user) + (service ? 12 : 16);
  return 1;
}
int DuplicateTokenEx(void *token, uint32_t access, void *security,
                     uint32_t level, uint32_t type, void **out) {
  assert(token && access == 0xb && !security && level == 2 && type == 1 &&
         out && !*out);
  la.duplicates++;
  if (la.duplicate_fail || la.duplicate_uncertain) {
    if (la.duplicate_uncertain)
      *out = launch_token(1, 7);
    SetLastError(5);
    return 0;
  }
  unsigned n = 0;
  while (n < la.tokens_n && la.tokens[n].handle != token)
    n++;
  assert(n < la.tokens_n);
  *out = launch_token(la.tokens[n].user, la.tokens[n].session);
  return 1;
}
uint32_t WTSGetActiveConsoleSessionId(void) {
  unsigned call = ++la.console_calls;
  return la.console_switch && call > 1 ? 8 : la.console;
}
int WTSQueryUserToken(uint32_t session, void **out) {
  assert(session && session != UINT32_MAX && out && !*out);
  la.wts++;
  if (la.wts_fail) {
    SetLastError(1314);
    return 0;
  }
  *out = launch_token(la.wts_service ? 18 : 1,
                      la.wts_wrong ? session + 1 : session);
  return 1;
}
int CreateEnvironmentBlock(void **out, void *token, int inherit) {
  assert(out && !*out && token && !inherit);
  la.environment_creates++;
  if (la.environment_fail || la.environment_uncertain) {
    if (la.environment_uncertain)
      *out = la.environment;
    SetLastError(8);
    return 0;
  }
  if (!la.environment_null)
    *out = la.environment;
  return 1;
}
int DestroyEnvironmentBlock(void *environment) {
  assert(environment == la.environment);
  la.environment_destroys++;
  if (la.destroy_fail) {
    SetLastError(6);
    return 0;
  }
  return 1;
}
static int launch_process(int self, const uint16_t *image, uint16_t *cmd,
                          void *ps, void *ts, int inherit, uint32_t flags,
                          void *env, const uint16_t *dir,
                          struct lml_startup *startup,
                          struct lml_process *child) {
  assert(image && cmd && !ps && !ts && !inherit && flags == 0x400 &&
         env == la.environment && dir && startup && child);
  assert(!child->process && !child->thread && !child->pid && !child->tid);
  assert(startup->bytes == sizeof(*startup) && !startup->flags &&
         !startup->input && !startup->output && !startup->error);
  assert(!memcmp(startup->desktop, u"winsta0\\default", 30));
  struct lml_plan expected;
  assert(lml_plan((void *)(uintptr_t)4, "\\\\.\\pipe\\launch-model", 0,
                  &expected));
  assert(!memcmp(image, expected.image, sizeof(expected.image)) &&
         !memcmp(dir, expected.directory, sizeof(expected.directory)));
  uint32_t n = 0;
  while (cmd[n]) {
    assert(n + 1 < LML_COMMAND);
    la.last_command[n] = cmd[n];
    n++;
  }
  la.last_command[n] = 0;
  assert(cmd[0] == '"');
  if (self)
    la.as_self++;
  else
    la.as_user++;
  la.entered = 1;
  uint32_t start = GetTickCount();
  while (la.hold) {
    assert(GetTickCount() - start < 10000);
    Sleep(1);
  }
  unsigned failed = self ? la.fallback_fail : la.process_fail;
  unsigned unknown = self ? la.fallback_uncertain : la.process_uncertain;
  /* Windows may mutate the command line even when creation fails. */
  if (failed || unknown) {
    cmd[0] = '!';
    if (unknown)
      child->process = CreateEventW(NULL, 1, 0, NULL);
    SetLastError(failed ? failed : 1314);
    return 0;
  }
  child->process = CreateEventW(NULL, 1, 0, NULL);
  child->thread = CreateEventW(NULL, 1, 0, NULL);
  child->pid = 1136;
  child->tid = la.process_partial ? 0 : 1137;
  return 1;
}
int CreateProcessAsUserW(void *token, const uint16_t *image, uint16_t *cmd,
                         void *ps, void *ts, int inherit, uint32_t flags,
                         void *env, const uint16_t *dir,
                         struct lml_startup *startup,
                         struct lml_process *child) {
  assert(token);
  return launch_process(0, image, cmd, ps, ts, inherit, flags, env, dir,
                        startup, child);
}
int CreateProcessW(const uint16_t *image, uint16_t *cmd, void *ps, void *ts,
                   int inherit, uint32_t flags, void *env, const uint16_t *dir,
                   struct lml_startup *startup, struct lml_process *child) {
  return launch_process(1, image, cmd, ps, ts, inherit, flags, env, dir,
                        startup, child);
}
#endif
