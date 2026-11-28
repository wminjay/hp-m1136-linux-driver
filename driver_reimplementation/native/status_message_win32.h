/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_MESSAGE_WIN32_H
#define M1136_STATUS_MESSAGE_WIN32_H
#include "status_message.h"
#include "language_monitor_ipc.h"
LM_IMPORT int LM_CALL WaitNamedPipeW(const uint16_t *,uint32_t);
LM_IMPORT void *LM_CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
LM_IMPORT int LM_CALL SetNamedPipeHandleState(void *,uint32_t *,uint32_t *,uint32_t *);
LM_IMPORT int LM_CALL ReadFile(void *,void *,uint32_t,uint32_t *,void *);
enum { NSM_CLIENT_MAGIC=0x4e534331,NSM_FRAME=1,NSM_FILTERED=2,NSM_EOF=0,NSM_ERROR=-1,NSM_STOPPED=-2 };
struct nsm_client_config {
  const uint16_t *input_pipe,*output_pipe;
  uint32_t printer_id,connect_ms,read_ms,write_ms,cancel_ms;
  nsm_emit emit;void *context;
};
struct nsm_io {
  void *handle;struct lmi_overlapped io;
  _Atomic(uint32_t) busy;
  uint32_t pending,blocked,requested,actual,error,api_count,issuer;
  unsigned char bytes[4096];
};
/* Next and Request may run simultaneously on their independent channels.
 * Stop can signal both while those calls are live. Lifecycle Open/Close/Settle
 * must be coordinated with callers: Close never races the start of new calls.
 * Keep the caller-owned client, callbacks and code resident until Close succeeds.
 * Callback views are borrowed; GUI consumers must copy before asynchronously
 * posting. Stop is cooperative, not a callback completion barrier.
 */
struct nsm_client {
  uint32_t magic,cleanup_failed,eof;
  _Atomic(uint32_t) stopping,last_error;
  void *stop,*payload;
  struct nsm_stream stream;
  struct nsm_io read,write;
  struct nsm_client_config config;
  uint16_t paths[2][272];
};
int LM_CALL nsm_client_open(struct nsm_client *,const struct nsm_client_config *);
int LM_CALL nsm_client_next(struct nsm_client *);
int LM_CALL nsm_client_request(struct nsm_client *,uint32_t,uint32_t);
int LM_CALL nsm_client_stop(struct nsm_client *);
/* Observe/cancel a retained request without issuing or replaying it. The
 * channel remains blocked after uncertainty; this only permits safe release. */
int LM_CALL nsm_client_settle(struct nsm_client *,uint32_t,uint32_t);
int LM_CALL nsm_client_close(struct nsm_client *);
#endif
