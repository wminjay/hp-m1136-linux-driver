/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_EWS_WIN32_H
#define M1136_STATUS_EWS_WIN32_H
#include "language_monitor_system.h"
#include "status_ews.h"
struct nsw_guid {
  uint32_t a;
  uint16_t b, c;
  unsigned char d[8];
};
struct nsw_interface {
  uint32_t size;
  struct nsw_guid guid;
  uint32_t flags;
  uintptr_t reserved;
};
struct nsw_devinfo {
  uint32_t size;
  struct nsw_guid guid;
  uint32_t instance;
  uintptr_t reserved;
};
enum {
  NSW_MAGIC = 0x4e535732,
  NSW_PATH = 260,
  NSW_QUERY_LIMIT = 1024 * 1024,
  NSW_DETAIL_CB = sizeof(void *) == 8 ? 8 : 6
};
LM_IMPORT int LM_CALL OpenPrinterW(const uint16_t *, void **, void *);
LM_IMPORT int LM_CALL ClosePrinter(void *);
LM_IMPORT int LM_CALL GetPrinterW(void *, uint32_t, void *, uint32_t,
                                  uint32_t *);
LM_IMPORT void *LM_CALL SetupDiGetClassDevsW(const struct nsw_guid *,
                                             const uint16_t *, void *,
                                             uint32_t);
LM_IMPORT int LM_CALL SetupDiEnumDeviceInterfaces(void *, struct nsw_devinfo *,
                                                  const struct nsw_guid *,
                                                  uint32_t,
                                                  struct nsw_interface *);
LM_IMPORT int LM_CALL SetupDiGetDeviceInterfaceDetailW(void *,
                                                       struct nsw_interface *,
                                                       void *, uint32_t,
                                                       uint32_t *,
                                                       struct nsw_devinfo *);
LM_IMPORT void *LM_CALL SetupDiCreateDeviceInfoList(const struct nsw_guid *,
                                                    void *);
LM_IMPORT int LM_CALL SetupDiOpenDeviceInfoW(void *, const uint16_t *, void *,
                                             uint32_t, struct nsw_devinfo *);
LM_IMPORT void *LM_CALL SetupDiOpenDevRegKey(void *, struct nsw_devinfo *,
                                             uint32_t, uint32_t, uint32_t,
                                             uint32_t);
LM_IMPORT int LM_CALL SetupDiDestroyDeviceInfoList(void *);
LM_IMPORT uint32_t LM_CALL CM_Get_Parent(uint32_t *, uint32_t, uint32_t);
LM_IMPORT uint32_t LM_CALL CM_Get_Child(uint32_t *, uint32_t, uint32_t);
LM_IMPORT uint32_t LM_CALL CM_Get_Sibling(uint32_t *, uint32_t, uint32_t);
LM_IMPORT uint32_t LM_CALL CM_Get_Device_IDW(uint32_t, uint16_t *, uint32_t,
                                             uint32_t);
LM_IMPORT int32_t LM_CALL RegQueryValueExW(void *, const uint16_t *, uint32_t *,
                                           uint32_t *, void *, uint32_t *);
LM_IMPORT int32_t LM_CALL RegCloseKey(void *);
LM_IMPORT void *LM_CALL CreateMutexW(void *, int, const uint16_t *);
LM_IMPORT int LM_CALL ReleaseMutex(void *);
LM_IMPORT int LM_CALL DeviceIoControl(void *, uint32_t, void *, uint32_t,
                                      void *, uint32_t, uint32_t *, void *);
LM_IMPORT void *LM_CALL CreateFileW(const uint16_t *, uint32_t, uint32_t,
                                    void *, uint32_t, uint32_t, void *);
LM_IMPORT int LM_CALL ReadFile(void *, void *, uint32_t, uint32_t *, void *);
LM_IMPORT int LM_CALL WriteFile(void *, const void *, uint32_t, uint32_t *,
                                void *);
LM_IMPORT int LM_CALL CloseHandle(void *);
LM_IMPORT uint32_t LM_CALL WaitForSingleObject(void *, uint32_t);
struct nsw_state {
  uint32_t magic, busy, blocked, cleanup_failed, pending, error, issuer,
      matched;
  uint32_t needed, query_bytes, detail_bytes, outer_owned, bulk_owned, dirty;
  uint32_t timeout[3], control_input[2], control_output, control_actual,
      io_actual;
  uint32_t mutex_ms, io_ms, writes, reads;
  void *printer, *query, *interfaces, *detail, *child_info, *key, *outer, *bulk,
      *device;
  struct nsw_interface interface_data;
  struct nsw_devinfo device_data, child_data;
  uint16_t port[NSW_PATH], device_port[NSW_PATH], instance[NSW_PATH],
      path[NSW_PATH], mutex_name[NSW_PATH];
  uint32_t visited[64];
};
/* Serialized lifecycle, one synchronous EWS exchange per call. A compatible
 * original-style EWS device interface/kernel must already be installed. This
 * is independent user-mode code, not a kernel driver or an installer.
 * Default mutex/I/O values are 5000ms, explicitly avoiding the original
 * OpenBulk seconds-vs-milliseconds multiplication. Override nonzero fields
 * before first Run if needed. USB single-port local queues only.
 * A failed close/free/restore is quarantined and never automatically repeated.
 * Unexpected ERROR_IO_PENDING retains this state AND the caller's exchange
 * buffers/code until the process boundary; Close cannot release them.
 */
int LM_CALL nsw_run(struct nsw_state *, const uint16_t *, struct nse_exchange *,
                    uint32_t);
int LM_CALL nsw_close(struct nsw_state *);
_Static_assert(sizeof(struct nsw_guid) == 16, "GUID ABI");
_Static_assert(sizeof(struct nsw_interface) == (sizeof(void *) == 8 ? 32 : 28),
               "SP_DEVICE_INTERFACE_DATA ABI");
_Static_assert(sizeof(struct nsw_devinfo) == (sizeof(void *) == 8 ? 32 : 28),
               "SP_DEVINFO_DATA ABI");
_Static_assert(offsetof(struct nsw_interface, reserved) == 24 &&
                   offsetof(struct nsw_devinfo, instance) == 20,
               "SetupAPI field offsets");
#endif
