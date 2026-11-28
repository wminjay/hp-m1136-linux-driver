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
