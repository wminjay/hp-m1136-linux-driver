/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_CONTROLLER_WIN32_H
#define M1136_STATUS_CONTROLLER_WIN32_H
#include "status_controller.h"
#include "status_ews.h"
#include "status_ews_win32.h"
#include "language_monitor_system.h"
LM_IMPORT int LM_CALL OpenPrinterW(const uint16_t *,void **,void *);
LM_IMPORT int LM_CALL ClosePrinter(void *);
LM_IMPORT uint32_t LM_CALL GetPrinterDataW(void *,const uint16_t *,uint32_t *,void *,uint32_t,uint32_t *);
LM_IMPORT uint32_t LM_CALL SetPrinterDataW(void *,const uint16_t *,uint32_t,const void *,uint32_t);
LM_IMPORT int32_t LM_CALL RegOpenKeyExW(void *,const uint16_t *,uint32_t,uint32_t,void **);
LM_IMPORT int32_t LM_CALL RegCreateKeyExW(void *,const uint16_t *,uint32_t,uint16_t *,uint32_t,uint32_t,void *,void **,uint32_t *);
LM_IMPORT int32_t LM_CALL RegQueryValueExW(void *,const uint16_t *,uint32_t *,uint32_t *,void *,uint32_t *);
LM_IMPORT int32_t LM_CALL RegSetValueExW(void *,const uint16_t *,uint32_t,uint32_t,const void *,uint32_t);
LM_IMPORT int32_t LM_CALL RegCloseKey(void *);
LM_IMPORT int LM_CALL MultiByteToWideChar(uint32_t,uint32_t,const char *,int,uint16_t *,int);
LM_IMPORT void LM_CALL GetSystemTimeAsFileTime(void *);
typedef int (*nsc_show_fn)(void *,const struct nsc_dialog *,const uint16_t *,const uint16_t *);
typedef int (*nsc_hide_fn)(void *,const struct nsc_dialog *);
struct nsc_printer_defaults {const uint16_t *datatype;void *devmode;uint32_t access;};
struct nsc_win32 {
  uint32_t magic,blocked,error;void *printer,*key,*ui;
  nsc_show_fn show;nsc_hide_fn hide;
  struct nsc_services services;
  unsigned char history[NSC_HISTORY_BYTES];
  uint32_t ews_configured,ews_failed;
  struct nse_transport ews_transport;
  struct nse_exchange ews;
  struct nsw_state native_ews;
};
/* UI-thread serialized. Failed ClosePrinter/RegCloseKey retains the handle and
 * blocks reuse; this owner and module must stay resident until process exit.
 * EWS defaults to the native local USB queue/interface owner. Its compatible
 * kernel provider must already be installed; no vendor user DLL is loaded.
 * One explicit transport can override the default before controller Init.
 * That context/code is borrowed through close. An EWS failure is latched;
 * unknown completion retains both native state and exchange through exit. */
int LM_CALL nsc_win32_initialize(struct nsc_win32 *,void *,nsc_show_fn,nsc_hide_fn);
int LM_CALL nsc_win32_ews(struct nsc_win32 *,const struct nse_transport *);
int LM_CALL nsc_win32_close(struct nsc_win32 *);
_Static_assert(sizeof(struct nsc_printer_defaults)==(sizeof(void *)==4?12:24),"PRINTER_DEFAULTSW");
#endif
