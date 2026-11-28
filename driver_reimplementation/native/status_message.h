/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_MESSAGE_H
#define M1136_STATUS_MESSAGE_H
#include "language_monitor_base.h"
enum { NSM_MAGIC=0x4e534d31,NSM_PAYLOAD_LIMIT=0x100000 };
enum { NSM_ACP=1,NSM_UTF16LE=2 };
enum { NSM_PORT=1,NSM_PRINTER=2,NSM_JOB=4,NSM_DOCUMENT=8,NSM_SEVERITY=16,
       NSM_STATUS=32,NSM_OEM=64,NSM_BLACK_SN=128,NSM_MEDIA=256 };
struct nsm_header {uint32_t magic,category,subcode,printer_id,bytes;};
struct nsm_text {const unsigned char *data;uint32_t bytes,encoding;};
struct nsm_message {
  struct nsm_header header;
  uint32_t fields,defaulted,job,severity,status,black_sn,stored,truncated;
  const unsigned char *raw;
  struct nsm_text port,printer,document,media,serial_text;
  char media_storage[81];
};
struct nsm_stream;
typedef int (*nsm_emit)(void *,const struct nsm_message *);
/* A callback borrows the message/raw/text spans only until it returns. Copy
 * anything retained for asynchronous UI use. Feed is serialized, non-reentrant;
 * a failed callback blocks the stream and is never invoked again for that frame.
 * The acquired decoder saves at most 1 MiB and discards the rest of a declared
 * payload before routing it. capacity may impose an explicit smaller budget.
 */
struct nsm_stream {
  uint32_t magic,busy,blocked,error,printer_id,header_used,remaining,stored;
  uint32_t capacity,frame_active;
  uint64_t input_bytes,frames,delivered,filtered,discarded,emission_attempts;
  unsigned char header[20];
  unsigned char *payload;
  nsm_emit emit;void *context;
  struct nsm_message message;
};
int LM_CALL nsm_header(void *,uint32_t,uint32_t,uint32_t,uint32_t);
int LM_CALL nsm_request_header(void *,uint32_t,uint32_t);
int LM_CALL nsm_initialize(struct nsm_stream *,uint32_t,void *,uint32_t,nsm_emit,void *);
int LM_CALL nsm_feed(struct nsm_stream *,const void *,uint32_t,uint32_t *);
int LM_CALL nsm_finish(struct nsm_stream *);
_Static_assert(sizeof(struct nsm_header)==20,"ZLMS five DWORD header");
#endif
