/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_COM_WIN32_H
#define M1136_WIA_COM_WIN32_H
#include "wia_com.h"
int32_t WA_CALL DllGetClassObject(const struct wa_guid *,const struct wa_guid *,void **);
int32_t WA_CALL DllCanUnloadNow(void);
int32_t WA_CALL DllRegisterServer(void);
int32_t WA_CALL DllUnregisterServer(void);
int WA_CALL wc_dll_entry(void *,uint32_t,void *);
#endif
