/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_RUNTIME_WIN32_H
#define M1136_STATUS_RUNTIME_WIN32_H
#include "status_runtime.h"
#include "status_message_win32.h"
enum { NSA_RUNTIME_MAGIC=0x4e535231,NSA_EMPTY=2,NSA_LEASE=1,NSA_DONE=0,NSA_ERROR=-1,NSA_STOPPED=-2 };
struct nsa_node;
struct nsa_runtime_config {uint32_t queue_bytes,connect_ms,read_ms,write_ms,cancel_ms,join_ms;};
/* Open/Join/Close are serialized by the application with Request/Take/Release;
 * Stop may run concurrently with receiver/request actors. The caller owns this
 * object and code residency. ready is a borrowed manual event for a GUI wait.
 * Take leases a fully owned immutable message; Release must succeed before
 * Close. The queue budget includes queued AND leased messages. Close signals
 * stop, confirms thread exit and original I/O completion, then requires drained
 * queues. Failed observations retain the original thread and I/O objects.
 * No callback executes on the UI thread and no borrowed frame is posted to it.
 */
struct nsa_runtime {
  uint32_t magic,cs_owned,thread_id;
  _Atomic(uint32_t) stopping,exited,last_error,failed,cleanup_failed;
  struct lmn_cs cs;
  void *ready,*thread;
  int terminal;
  uint32_t queued,leased,owned_bytes;
  uint64_t received,taken,released;
  struct nsa_node *head,*tail,*leases,*orphan;
  struct nsa_runtime_config config;
  uint16_t output_pipe[256];
  struct nsm_client client;
};
int LM_CALL nsa_runtime_open(struct nsa_runtime *,const struct nsa_options *,const struct nsa_runtime_config *);
int LM_CALL nsa_runtime_take(struct nsa_runtime *,const struct nsm_message **);
int LM_CALL nsa_runtime_release(struct nsa_runtime *,const struct nsm_message *);
int LM_CALL nsa_runtime_request(struct nsa_runtime *,uint32_t,uint32_t);
int LM_CALL nsa_runtime_stop(struct nsa_runtime *);
int LM_CALL nsa_runtime_join(struct nsa_runtime *,uint32_t);
int LM_CALL nsa_runtime_close(struct nsa_runtime *);
#endif
