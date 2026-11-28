/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_INIT_WIN32_H
#define M1136_WIA_INIT_WIN32_H
#include "wia_init.h"
#include "wia_tree_win32.h"
WA_IMPORT int32_t WA_CALL wiasGetDrvItem(void *,struct wt_item **);
WA_IMPORT int32_t WA_CALL wiasGetContextFromName(void *,int32_t,const uint16_t *,void **);
WA_IMPORT int32_t WA_CALL wiasSetItemPropNames(void *,int32_t,uint32_t *,const uint16_t **);
WA_IMPORT int32_t WA_CALL wiasSetItemPropAttribs(void *,int32_t,const struct wa_propspec *,const struct wi_info *);
WA_IMPORT uint32_t WA_CALL CharUpperBuffW(uint16_t *,uint32_t);
void wi_win32_configure(struct wi_state *);
#endif
