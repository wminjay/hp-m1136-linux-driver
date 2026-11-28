/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_LAUNCH_H
#define M1136_LANGUAGE_MONITOR_LAUNCH_H
#include "language_monitor_workers.h"
enum {
  LML_MAGIC = 0x4c4d4c31,
  LML_PATH = 260,
  LML_COMMAND = 1024,
  LML_CALLER = 1,
  LML_SELF = 2,
  LML_CONSOLE = 3
};
struct lml_startup {
  uint32_t bytes;
  uint16_t *reserved, *desktop, *title;
  uint32_t x, y, width, height, columns, rows, fill, flags;
  uint16_t show, reserved_bytes;
  unsigned char *reserved_data;
  void *input, *output, *error;
};
struct lml_process {
  void *process, *thread;
  uint32_t pid, tid;
};
struct lml_plan {
  uint16_t image[LML_PATH], directory[LML_PATH], command[LML_COMMAND];
  uint16_t pipe[256];
  uint32_t printer_id;
};
struct lml_identity {
  uint32_t session, service, bytes;
  unsigned char sid[68];
};
/* Calls are serialized by the owner. A worker owns token/environment/process
 * results until an actual join. No caller impersonation, desktop ACL or token
 * privileges are modified. The child inherits no handles. It is independent
 * once process creation returns; launch success does not prove GUI readiness.
 * Unknown native cleanup or creation results retain this object/code until
 * the process boundary. Join may reobserve the same worker, never recreate it.
 */
struct lml_state {
  uint32_t magic, selection, local_fallback, thread_close_failed,
      cleanup_failed, uncertain, worker_id;
  _Atomic uint32_t exited, blocked, error, requested, launched, skipped;
  void *worker, *source_token, *primary, *environment;
  struct lml_process child;
  struct lml_plan plan;
  struct lml_identity target;
};
LM_IMPORT uint32_t LM_CALL GetModuleFileNameW(void *, uint16_t *, uint32_t);
LM_IMPORT void *LM_CALL GetCurrentProcess(void);
LM_IMPORT void *LM_CALL GetCurrentThread(void);
LM_IMPORT int LM_CALL OpenThreadToken(void *, uint32_t, int, void **);
LM_IMPORT int LM_CALL OpenProcessToken(void *, uint32_t, void **);
LM_IMPORT int LM_CALL GetTokenInformation(void *, uint32_t, void *, uint32_t,
                                          uint32_t *);
LM_IMPORT int LM_CALL DuplicateTokenEx(void *, uint32_t, void *, uint32_t,
                                       uint32_t, void **);
LM_IMPORT uint32_t LM_CALL WTSGetActiveConsoleSessionId(void);
LM_IMPORT int LM_CALL WTSQueryUserToken(uint32_t, void **);
LM_IMPORT int LM_CALL CreateEnvironmentBlock(void **, void *, int);
LM_IMPORT int LM_CALL DestroyEnvironmentBlock(void *);
LM_IMPORT int LM_CALL CreateProcessAsUserW(void *, const uint16_t *, uint16_t *,
                                           void *, void *, int, uint32_t,
                                           void *, const uint16_t *,
                                           struct lml_startup *,
                                           struct lml_process *);
LM_IMPORT int LM_CALL CreateProcessW(const uint16_t *, uint16_t *, void *,
                                     void *, int, uint32_t, void *,
                                     const uint16_t *, struct lml_startup *,
                                     struct lml_process *);
int LM_CALL lml_plan(void *, const char *, uint32_t, struct lml_plan *);
int LM_CALL lml_start(struct lml_state *, void *, const char *, uint32_t);
int LM_CALL lml_join(struct lml_state *, uint32_t);
int LM_CALL lml_close(struct lml_state *, uint32_t);
_Static_assert(sizeof(struct lml_startup) == (sizeof(void *) == 4 ? 68 : 104) &&
                   offsetof(struct lml_startup, desktop) ==
                       2 * sizeof(void *) &&
                   offsetof(struct lml_startup, reserved_data) ==
                       (sizeof(void *) == 4 ? 52 : 72),
               "STARTUPINFOW ABI");
_Static_assert(sizeof(struct lml_process) == (sizeof(void *) == 4 ? 16 : 24),
               "PROCESS_INFORMATION ABI");
#endif
