/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_IPC_H
#define M1136_LANGUAGE_MONITOR_IPC_H
#include "language_monitor_workers.h"
/* Internal layout ABI 2. Use the matching v2 probe DLL and headers together;
 * the original spooler MONITOR/MONITOREX interface is unchanged. */
enum { LMI_MAGIC = 0x4c4d4932, LMI_BINDING = 0x4c4d3242, LMI_BYTES = 4096,
       LMI_CONTEXT_UNITS = 260, LMI_CONTEXT_BYTES = 1044 };
struct lmi_overlapped {
  uintptr_t internal, internal_high;
  uint32_t offset, offset_high;
  void *event;
};
struct lmi_security {
  uint32_t bytes;
  void *descriptor;
  int inherit;
};
struct lmi_config {
  uint32_t write_ms, cancel_ms, join_ms;
};
struct lmi_peer;
struct lmi_binding;
/* Fresh zero storage, serialized lifecycle calls. Send/broker callbacks are
 * serialized internally. Keep this object/code alive until Close succeeds.
 * Pending overlapped requests, buffers and handles survive failed cancellation.
 * Stop may reobserve its original thread handle, never restart the listener.
 */
struct lmi_state {
  uint32_t magic, cs_owned, references, peers, close_failed;
  _Atomic(uint32_t) blocked, stopping, exited, last_error;
  struct lmn_cs cs;
  struct lmi_config config;
  struct lmi_security security;
  char name[256];
  void *stop, *thread, *descriptor;
  struct lmi_peer *head, *accepting;
  uint32_t accepted, deliveries, dropped, short_writes, timeouts;
  struct lmi_binding *bindings;
  uint32_t context_updates, context_replays;
};
/* Attach before worker initialization. Callback owners remain borrowed.
 * Release after WorkerClose and SystemPortClose, while both objects still live.
 * This supplies notify/broadcast/job_signal and forwards other effects/hooks.
 */
struct lmi_binding {
  uint32_t magic, job_ack, job;
  struct lmi_state *broker;
  struct lmn_port *port;
  struct lmn_callbacks callbacks;
  struct lmp_effects delegate;
  struct lmi_binding *next;
  uint32_t context_job, context_bytes;
  unsigned char context_header[20], context_data[LMI_CONTEXT_BYTES];
};
LM_IMPORT void *LM_CALL CreateNamedPipeA(const char *, uint32_t, uint32_t,
                                         uint32_t, uint32_t, uint32_t, uint32_t,
                                         void *);
LM_IMPORT int LM_CALL ConnectNamedPipe(void *, struct lmi_overlapped *);
LM_IMPORT int LM_CALL GetOverlappedResult(void *, struct lmi_overlapped *,
                                          uint32_t *, int);
LM_IMPORT int LM_CALL CancelIo(void *);
LM_IMPORT uint32_t LM_CALL WaitForMultipleObjects(uint32_t, void *const *, int,
                                                  uint32_t);
LM_IMPORT int LM_CALL ConvertStringSecurityDescriptorToSecurityDescriptorA(
    const char *, uint32_t, void **, uint32_t *);
LM_IMPORT int LM_CALL WriteFile(void *, const void *, uint32_t, uint32_t *,
                                void *);
int LM_CALL lmi_header(void *, uint32_t, uint32_t, uint32_t, uint32_t);
int LM_CALL lmi_initialize(struct lmi_state *, const char *,
                           const struct lmi_config *);
int LM_CALL lmi_notify(struct lmi_binding *, uint32_t, uint32_t, const void *,
                       uint32_t);
int LM_CALL lmi_attach(struct lmi_binding *, struct lmi_state *,
                       struct lmn_port *, const struct lmp_effects *,
                       struct lmp_effects *);
/* Copy UTF-16 port/printer identity, send it before later notifications and
 * replay it to newly accepted peers. Both NULL disables the saved context.
 * EndDoc clears only the matching job's context. Caller serializes this with
 * binding lifecycle; broker locking also covers sends, accept and release.
 * Positive means registered even when no client received it; negative means
 * uncertain I/O/cleanup and retains the original peer request and buffer. */
int LM_CALL lmi_context(struct lmi_binding *, const uint16_t *,
                        const uint16_t *, uint32_t);
int LM_CALL lmi_release(struct lmi_binding *);
int LM_CALL lmi_stop(struct lmi_state *, uint32_t);
int LM_CALL lmi_close(struct lmi_state *);
_Static_assert(sizeof(struct lmi_overlapped) == (sizeof(void *) == 4 ? 20 : 32),
               "OVERLAPPED ABI");
_Static_assert(sizeof(struct lmi_security) == (sizeof(void *) == 4 ? 12 : 24),
               "SECURITY_ATTRIBUTES ABI");
#endif
