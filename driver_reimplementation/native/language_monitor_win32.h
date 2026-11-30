/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_WIN32_H
#define M1136_LANGUAGE_MONITOR_WIN32_H
#include "language_monitor_base.h"
LM_IMPORT void *LM_CALL GetModuleHandleA(const char *);
LM_IMPORT void *LM_CALL GetProcAddress(void *,const char *);
LM_IMPORT uint32_t LM_CALL GetCurrentThreadId(void);
LM_IMPORT void LM_CALL SetLastError(uint32_t);
LM_IMPORT int LM_CALL WideCharToMultiByte(uint32_t,uint32_t,const uint16_t *,int,char *,int,const char *,int *);
int LM_CALL lm_open_win32(struct lm_state *,const struct lm_monitor *,const uint16_t *,const uint16_t *);
int LM_CALL lm_open_monitor2_win32(struct lm_state *,const struct lm_monitor *,const uint16_t *,const uint16_t *,const struct lm_port_opener *);
int LM_CALL lm_start_win32(struct lm_state *,const uint16_t *,uint32_t,uint32_t,const void *);
int LM_CALL lm_write_win32(struct lm_state *,const void *,uint32_t,uint32_t *);
int LM_CALL lm_read_win32(struct lm_state *,void *,uint32_t,uint32_t *);
int LM_CALL lm_end_win32(struct lm_state *);
int LM_CALL lm_close_win32(struct lm_state *);
int LM_CALL lm_data_win32(struct lm_state *,uint32_t,const uint16_t *,const void *,uint32_t,void *,uint32_t,uint32_t *);
#endif
