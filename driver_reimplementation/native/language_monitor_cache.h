/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_CACHE_H
#define M1136_LANGUAGE_MONITOR_CACHE_H
#include "language_monitor_workers.h"
enum { LMC_MAGIC = 0x4c4d4331, LMC_PATH = 260, LMC_LIMIT = 16 * 1024 * 1024 };
struct lmc_cipher {
  uint32_t p[18], s[1024];
};
/* Workspace is caller owned; encode/decode must be serialized. Version 1
 * preserves the acquired 16-byte stride/8-byte logical count. */
struct lmc_codec {
  struct lmc_cipher cipher;
  unsigned char workspace[4096];
};
uint32_t LM_CALL lmc_mode(uint32_t, int, uint32_t);
int LM_CALL lmc_name(const uint16_t *, uint16_t *, uint32_t, uint32_t *);
int LM_CALL lmc_key(struct lmc_codec *, const void *, uint32_t);
int LM_CALL lmc_block(const struct lmc_codec *, void *, int);
uint32_t LM_CALL lmc_encoded_size(uint32_t, uint32_t);
int LM_CALL lmc_encode(struct lmc_codec *, uint32_t, const void *, uint32_t,
                       void *, uint32_t, uint32_t *);
int LM_CALL lmc_decode(struct lmc_codec *, uint32_t, const void *, uint32_t,
                       void *, uint32_t, uint32_t *);
struct lmc_config {
  uint32_t fallback_mode, unicode, os_major, budget;
  const uint16_t *key;
};
struct lmc_osversion {
  uint32_t bytes, major, minor, build, platform;
  char service_pack[128];
  uint16_t service_major, service_minor, suite;
  uint8_t product, reserved;
};
LM_IMPORT void *LM_CALL CreateFileW(const uint16_t *, uint32_t, uint32_t,
                                    void *, uint32_t, uint32_t, void *);
LM_IMPORT uint32_t LM_CALL GetFileSize(void *, uint32_t *);
LM_IMPORT int LM_CALL ReadFile(void *, void *, uint32_t, uint32_t *, void *);
LM_IMPORT int LM_CALL WriteFile(void *, const void *, uint32_t, uint32_t *,
                                void *);
LM_IMPORT int LM_CALL FlushFileBuffers(void *);
LM_IMPORT int LM_CALL DeleteFileW(const uint16_t *);
LM_IMPORT int LM_CALL ReplaceFileW(const uint16_t *, const uint16_t *,
                                   const uint16_t *, uint32_t, void *, void *);
LM_IMPORT int LM_CALL MoveFileExW(const uint16_t *, const uint16_t *, uint32_t);
LM_IMPORT int LM_CALL CreateDirectoryW(const uint16_t *, void *);
LM_IMPORT int LM_CALL MultiByteToWideChar(uint32_t, uint32_t, const char *, int,
                                          uint16_t *, int);
LM_IMPORT int LM_CALL WritePrivateProfileStringW(const uint16_t *,
                                                 const uint16_t *,
                                                 const uint16_t *,
                                                 const uint16_t *);
LM_IMPORT uint32_t LM_CALL GetCurrentProcessId(void);
LM_IMPORT int LM_CALL GetVersionExA(struct lmc_osversion *);
/* Per-port cache owner. Store stages data and preserves an old-data backup
 * during replacement. A failed replacement can move paths; it is never retried
 * automatically. Failed/uncertain close, free, flush or replacement retains
 * state and prevents replay. Keep the worker state alive until ReleaseWorker
 * confirms WorkerClose, then close this owner. */
struct lmc_state {
  uint32_t magic, busy, blocked, cs_owned, mode, unicode, os_major, budget,
      last_error, cleanup_failed;
  uint32_t counter, operations, commits, profile_writes, prune_failures,
      stage_owned, encoded_stage_owned, backup_owned;
  struct lmn_cs cs;
  struct lmc_codec codec;
  char printer[260];
  uint16_t directory[260], basename[261], path[260], lock_path[260], stage[260],
      encoded_stage[260], backup[260];
  void *printer_handle, *read_handle, *write_handle, *lock_handle, *source,
      *plain, *encoded;
  uint32_t source_bytes, plain_bytes, encoded_bytes;
  struct lmp_effects delegate;
  struct lmw_config worker_config;
  struct lmw_state *worker;
};
int LM_CALL lmc_initialize(struct lmc_state *, const char *, const uint16_t *,
                           const struct lmc_config *);
/* >0 committed, 0 ordinary failure/disabled, <0 blocked/uncertain. */
int LM_CALL lmc_store(struct lmc_state *, const char *, const void *, uint32_t);
int LM_CALL lmc_worker_initialize(struct lmc_state *, struct lmw_state *,
                                  struct lm_state *, struct lmn_port *,
                                  const struct lmw_config *);
int LM_CALL lmc_release_worker(struct lmc_state *);
int LM_CALL lmc_close(struct lmc_state *);
_Static_assert(sizeof(struct lmc_cipher) == 4168 &&
                   sizeof(struct lmc_osversion) == 156,
               "Cache ABI");
#endif
