/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_EVENTS_WIN32_H
#define M1136_TWAIN_EVENTS_WIN32_H
#include "twain_core.h"
#if defined(SW_TEST_API)
#define TWE_IMPORT
#define TWE_CALL
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define TWE_IMPORT __declspec(dllimport)
#define TWE_CALL __stdcall
#else
#error "Windows x86/x64 or synthetic API tests required"
#endif
typedef uint16_t (TWE_CALL *tw_dsm_entry)(const struct tw_identity *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
enum { TWE_DSM2=0x10000000 };
/* One LoadLibrary/GetProcAddress/optional DSM_Entry/FreeLibrary sequence per
 * notification. DF_DSM2 in the saved application identity selects TWAINDSM;
 * otherwise retain the acquired TWAIN_32 contract. No module is retained
 * across callbacks and a failed notification never switches managers. */
const struct tw_event_backend *tw_events_win32_backend(void);
#endif
