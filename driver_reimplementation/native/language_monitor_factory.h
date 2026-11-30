/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_FACTORY_H
#define M1136_LANGUAGE_MONITOR_FACTORY_H
#include "language_monitor_cache.h"
#include "language_monitor_ipc.h"
#include "language_monitor_launch.h"
struct lmf_snapshot {
  uint32_t ports, quarantined, broker_refs, broker_state, outstanding, clients;
};
/* Original ordinal 1 returns the common 13-slot table; ordinal 2 returns
 * MONITOREX with a 14-slot NT MONITOR and the upper overrides. */
int LM_CALL InitializeMonitorEx(void *, struct lm_monitor_legacy *);
struct lm_monitor_ex *LM_CALL InitializePrintMonitor(const uint16_t *);
/* MONITORINIT and MONITOR2 through the Windows 8 PowerEvent slot. */
struct lmf_monitor_init {
  uint32_t bytes;
  void *spooler, *registry_root;
  const void *registry;
  int32_t local;
  const uint16_t *server_name;
};
typedef uint32_t (LM_CALL *lmf_bidi_fn)(void *, uint32_t, const uint16_t *, void *, void **);
struct lmf_monitor2 {
  uint32_t bytes;
  void (LM_CALL *enum_ports)(void);
  int (LM_CALL *open)(void *, const uint16_t *, void **);
  int (LM_CALL *open_ex)(void *, void *, const uint16_t *, const uint16_t *, void **, const struct lmf_monitor2 *);
  int (LM_CALL *start)(void *, const uint16_t *, uint32_t, uint32_t, const void *);
  int (LM_CALL *write)(void *, const void *, uint32_t, uint32_t *);
  int (LM_CALL *read)(void *, void *, uint32_t, uint32_t *);
  int (LM_CALL *end)(void *);
  int (LM_CALL *close)(void *);
  void (LM_CALL *add)(void), (LM_CALL *add_ex)(void), (LM_CALL *configure)(void), (LM_CALL *remove)(void);
  int (LM_CALL *data)(void *, uint32_t, const uint16_t *, const void *, uint32_t, void *, uint32_t, uint32_t *);
  int (LM_CALL *timeouts)(void *, const struct lm_timeouts *, uint32_t);
  void (LM_CALL *xcv_open)(void), (LM_CALL *xcv_data)(void), (LM_CALL *xcv_close)(void);
  void (LM_CALL *shutdown)(void *);
  lmf_bidi_fn bidi;
  void (LM_CALL *notify_used)(void), (LM_CALL *notify_unused)(void), (LM_CALL *power_event)(void);
};
_Static_assert(sizeof(struct lmf_monitor_init) == 6 * sizeof(void *), "MONITORINIT ABI");
_Static_assert(sizeof(struct lmf_monitor2) == 23 * sizeof(void *) &&
               offsetof(struct lmf_monitor2, open_ex) == 3 * sizeof(void *) &&
               offsetof(struct lmf_monitor2, bidi) == 19 * sizeof(void *), "MONITOR2 ABI");
const struct lmf_monitor2 *LM_CALL InitializePrintMonitor2(const struct lmf_monitor_init *, void **);
int LM_CALL lmf_snapshot(struct lmf_snapshot *);
LM_IMPORT uint32_t LM_CALL GetSystemDirectoryW(uint16_t *, uint32_t);
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT int LM_CALL GetModuleHandleExW(uint32_t, const uint16_t *, void **);
LM_IMPORT int32_t LM_CALL RegOpenKeyExA(void *, const char *, uint32_t,
                                        uint32_t, void **);
LM_IMPORT int32_t LM_CALL RegEnumKeyExA(void *, uint32_t, char *, uint32_t *,
                                        uint32_t *, char *, uint32_t *, void *);
LM_IMPORT int32_t LM_CALL RegCloseKey(void *);
#endif
