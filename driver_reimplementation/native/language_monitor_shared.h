/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_SHARED_H
#define M1136_LANGUAGE_MONITOR_SHARED_H
#include "language_monitor_ipc.h"
enum { LMH_MAGIC = 0x4c4d4831, LMH_DOCUMENT_LIMIT = 4096 };
struct lmh_memory {
  void *base, *allocation;
  uint32_t allocation_protect;
  size_t bytes;
  uint32_t state, protect, type;
};
_Static_assert(sizeof(struct lmh_memory)==(sizeof(void *)==8?48:28) &&
               offsetof(struct lmh_memory,bytes)==(sizeof(void *)==8?24:12),
               "MEMORY_BASIC_INFORMATION native layout");
LM_IMPORT void *LM_CALL OpenFileMappingA(uint32_t,int,const char *);
LM_IMPORT void *LM_CALL MapViewOfFile(void *,uint32_t,uint32_t,uint32_t,size_t);
LM_IMPORT int LM_CALL UnmapViewOfFile(const void *);
LM_IMPORT size_t LM_CALL VirtualQuery(const void *,struct lmh_memory *,size_t);
LM_IMPORT void *LM_CALL OpenProcess(uint32_t,int,uint32_t);
LM_IMPORT int LM_CALL GetExitCodeProcess(void *,uint32_t *);
LM_IMPORT void *LM_CALL OpenEventA(uint32_t,int,const char *);
LM_IMPORT uint32_t LM_CALL GetSecurityInfo(void *,uint32_t,uint32_t,void **,
                                          void **,void **,void **,void **);
LM_IMPORT int LM_CALL EqualSid(const void *,const void *);
struct lmh_config {
  const uint16_t *document;
  void *context;
  int (*read)(void *,void *,uint32_t,uint32_t *);
  int (*write)(void *,const void *,uint32_t,uint32_t *);
  uint32_t join_ms;
};
/* A single HTTP job owns the mapped view, process, five peer events, local
 * stop event and read-thread handle. Lifecycle calls are serialized; stop may
 * be called concurrently to request shutdown. Callbacks and their immutable
 * lower port/code references remain resident until a confirmed join.
 * A failed/timed-out observation retains the same handle and view. No I/O
 * replay, thread termination or inferred successful cleanup is performed.
 */
struct lmh_state {
  uint32_t magic, started, cleanup_failed, thread_close_failed, peer_pid;
  _Atomic(uint32_t) pump_active, stopping, blocked, last_error, read_exited;
  uint32_t pump_result, read_id, requests[2];
  uint64_t transferred[2];
  void *mapping, *view, *peer, *events[5], *stop, *reader;
  void *owner_descriptor, *owner_sid, *temporary_descriptor;
  size_t mapped_bytes, metadata_end;
  struct lmh_config config;
  char names[5][260], document[LMH_DOCUMENT_LIMIT];
};
int LM_CALL lmh_initialize(struct lmh_state *,const struct lmh_config *);
int LM_CALL lmh_pump(struct lmh_state *);
int LM_CALL lmh_stop(struct lmh_state *);
int LM_CALL lmh_join(struct lmh_state *,uint32_t);
int LM_CALL lmh_close(struct lmh_state *);
#endif
