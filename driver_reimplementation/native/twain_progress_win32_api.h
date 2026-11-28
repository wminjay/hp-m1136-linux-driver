/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PROGRESS_WIN32_API_H
#define M1136_TWAIN_PROGRESS_WIN32_API_H
#include "scanner_win32_api.h"
/* Native MSG, not a packed TWAIN public structure. Windows long is 32 bits. */
struct tw_win32_message {void *window;uint32_t message;uintptr_t w;intptr_t l;uint32_t time;int32_t x,y;};
_Static_assert(sizeof(struct tw_win32_message)==(sizeof(void *)==4?28:48),"MSG size");
struct tw_common_controls {uint32_t size,classes;};
typedef intptr_t (SW_CALL *tw_dialog_procedure)(void *,uint32_t,uintptr_t,intptr_t);
SW_IMPORT int SW_CALL InitCommonControlsEx(const struct tw_common_controls *);
SW_IMPORT void *SW_CALL CreateDialogIndirectParamW(void *,const void *,void *,tw_dialog_procedure,intptr_t);
SW_IMPORT int SW_CALL DestroyWindow(void *);
SW_IMPORT int SW_CALL ShowWindow(void *,int);
SW_IMPORT int SW_CALL IsWindowVisible(void *);
SW_IMPORT void *SW_CALL SetActiveWindow(void *);
SW_IMPORT int SW_CALL IsDialogMessageW(void *,struct tw_win32_message *);
SW_IMPORT intptr_t SW_CALL SendDlgItemMessageW(void *,int,uint32_t,uintptr_t,intptr_t);
SW_IMPORT int SW_CALL SetDlgItemTextW(void *,int,const uint16_t *);
SW_IMPORT int SW_CALL PostMessageW(void *,uint32_t,uintptr_t,intptr_t);
SW_IMPORT int SW_CALL PeekMessageW(struct tw_win32_message *,void *,uint32_t,uint32_t,uint32_t);
SW_IMPORT int SW_CALL TranslateMessage(const struct tw_win32_message *);
SW_IMPORT intptr_t SW_CALL DispatchMessageW(const struct tw_win32_message *);
/* Internal procedure is link-visible for synthetic callback ABI checks only;
 * the data source continues to export DS_Entry alone. */
intptr_t SW_CALL tw_progress_win32_procedure(void *,uint32_t,uintptr_t,intptr_t);
#endif
