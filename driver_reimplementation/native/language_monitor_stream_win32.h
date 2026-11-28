/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_STREAM_WIN32_H
#define M1136_LANGUAGE_MONITOR_STREAM_WIN32_H
#include "language_monitor_win32.h"
#include "language_monitor_stream.h"
LM_IMPORT uint32_t LM_CALL GetLastError(void);
LM_IMPORT uint32_t LM_CALL GetTickCount(void);
LM_IMPORT void LM_CALL GetLocalTime(struct lms_time *);
struct lms_printer_defaults {const char *datatype;void *devmode;uint32_t access;};
_Static_assert(sizeof(struct lms_printer_defaults)==(sizeof(void *)==4?12:24) && offsetof(struct lms_printer_defaults,access)==2*sizeof(void *),"PRINTER_DEFAULTSA ABI");
/* After base StartDoc succeeds; class/reader state still supplied by caller.
 * No original monitor factory, worker, IPC or EndDoc override is claimed.
 */
int LM_CALL lms_begin_win32(struct lms_state *,struct lm_state *,uint32_t,uint32_t,uint32_t);
int LM_CALL lms_write_win32(struct lms_state *,const void *,uint32_t,uint32_t *);
int LM_CALL lms_read_win32(struct lms_state *,void *,uint32_t,uint32_t *);
#endif
