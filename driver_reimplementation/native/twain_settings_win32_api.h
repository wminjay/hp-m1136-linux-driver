/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SETTINGS_WIN32_API_H
#define M1136_TWAIN_SETTINGS_WIN32_API_H
#include "twain_progress_win32_api.h"
#include "twain_selection.h"
struct ts_draw_item {uint32_t type,id,item,action,state;void *window,*dc;struct ts_rect area;uintptr_t data;};
_Static_assert(sizeof(struct ts_draw_item)==(sizeof(void *)==4?48:64),"DRAWITEMSTRUCT ABI");
typedef void (SW_CALL *ts_timer_procedure)(void *,uint32_t,uintptr_t,uint32_t);
SW_IMPORT void *SW_CALL GetDlgItem(void *,int);
SW_IMPORT int SW_CALL GetClientRect(void *,struct ts_rect *);
SW_IMPORT int SW_CALL EnableWindow(void *,int);
SW_IMPORT int SW_CALL MessageBoxW(void *,const uint16_t *,const uint16_t *,uint32_t);
SW_IMPORT uintptr_t SW_CALL SetTimer(void *,uintptr_t,uint32_t,ts_timer_procedure);
SW_IMPORT int SW_CALL KillTimer(void *,uintptr_t);
SW_IMPORT int16_t SW_CALL GetKeyState(int);
SW_IMPORT int SW_CALL InvalidateRect(void *,const struct ts_rect *,int);
SW_IMPORT uint32_t SW_CALL GetDlgItemInt(void *,int,int *,int);
SW_IMPORT int SW_CALL SetDlgItemInt(void *,int,uint32_t,int);
SW_IMPORT int SW_CALL FillRect(void *,const struct ts_rect *,void *);
SW_IMPORT void *SW_CALL GetStockObject(int);
SW_IMPORT int SW_CALL StretchDIBits(void *,int,int,int,int,int,int,int,int,const void *,const void *,uint32_t,uint32_t);
typedef intptr_t (SW_CALL *ts_subclass_procedure)(void *,uint32_t,uintptr_t,intptr_t,uintptr_t,uintptr_t);
SW_IMPORT int SW_CALL SetWindowSubclass(void *,ts_subclass_procedure,uintptr_t,uintptr_t);
SW_IMPORT int SW_CALL RemoveWindowSubclass(void *,ts_subclass_procedure,uintptr_t);
SW_IMPORT intptr_t SW_CALL DefSubclassProc(void *,uint32_t,uintptr_t,intptr_t);
SW_IMPORT void *SW_CALL SetCapture(void *);
SW_IMPORT void *SW_CALL GetCapture(void);
SW_IMPORT int SW_CALL ReleaseCapture(void);
SW_IMPORT uint32_t SW_CALL GetDlgItemTextW(void *,int,uint16_t *,int);
SW_IMPORT int SW_CALL DrawFocusRect(void *,const struct ts_rect *);
SW_IMPORT void *SW_CALL LoadCursorW(void *,const uint16_t *);
SW_IMPORT void *SW_CALL SetCursor(void *);
SW_IMPORT void *SW_CALL SetFocus(void *);
SW_IMPORT int SW_CALL GetWindowTextLengthW(void *);
#if defined(_WIN32) && !defined(_WIN64)
SW_IMPORT intptr_t SW_CALL SetWindowLongW(void *,int,intptr_t);
#define ts_set_window_long SetWindowLongW
#else
SW_IMPORT intptr_t SW_CALL SetWindowLongPtrW(void *,int,intptr_t);
#define ts_set_window_long SetWindowLongPtrW
#endif
SW_IMPORT int SW_CALL GetStringTypeW(uint32_t,const uint16_t *,int,uint16_t *);
intptr_t SW_CALL tw_settings_win32_procedure(void *,uint32_t,uintptr_t,intptr_t);
intptr_t SW_CALL tw_settings_win32_pane_procedure(void *,uint32_t,uintptr_t,intptr_t,uintptr_t,uintptr_t);
#endif
