/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_GUI_WIN32_H
#define M1136_STATUS_GUI_WIN32_H
#include "status_controller.h"
#include "language_monitor_system.h"
typedef intptr_t(LM_CALL *nsg_wndproc)(void *,uint32_t,uintptr_t,intptr_t);
struct nsg_class {uint32_t style;nsg_wndproc procedure;int32_t class_extra,window_extra;void *instance,*icon,*cursor,*brush;const uint16_t *menu,*name;};
struct nsg_msg {void *window;uint32_t message;uintptr_t wparam;intptr_t lparam;uint32_t time;int32_t x,y;};
LM_IMPORT uint16_t LM_CALL RegisterClassW(const struct nsg_class *);
LM_IMPORT int LM_CALL UnregisterClassW(const uint16_t *,void *);
LM_IMPORT void *LM_CALL CreateWindowExW(uint32_t,const uint16_t *,const uint16_t *,uint32_t,int,int,int,int,void *,void *,void *,void *);
LM_IMPORT int LM_CALL DestroyWindow(void *);
LM_IMPORT intptr_t LM_CALL DefWindowProcW(void *,uint32_t,uintptr_t,intptr_t);
#if UINTPTR_MAX>UINT32_MAX
LM_IMPORT intptr_t LM_CALL SetWindowLongPtrW(void *,int,intptr_t);
LM_IMPORT intptr_t LM_CALL GetWindowLongPtrW(void *,int);
#define nsg_set_long SetWindowLongPtrW
#define nsg_get_long GetWindowLongPtrW
#else
LM_IMPORT intptr_t LM_CALL SetWindowLongW(void *,int,intptr_t);
LM_IMPORT intptr_t LM_CALL GetWindowLongW(void *,int);
#define nsg_set_long SetWindowLongW
#define nsg_get_long GetWindowLongW
#endif
LM_IMPORT intptr_t LM_CALL SendMessageW(void *,uint32_t,uintptr_t,intptr_t);
LM_IMPORT int LM_CALL ShowWindow(void *,int);
LM_IMPORT int LM_CALL SetForegroundWindow(void *);
LM_IMPORT void *LM_CALL LoadCursorW(void *,const uint16_t *);
LM_IMPORT int LM_CALL MessageBoxW(void *,const uint16_t *,const uint16_t *,uint32_t);
LM_IMPORT int LM_CALL PeekMessageW(struct nsg_msg *,void *,uint32_t,uint32_t,uint32_t);
LM_IMPORT int LM_CALL TranslateMessage(const struct nsg_msg *);
LM_IMPORT intptr_t LM_CALL DispatchMessageW(const struct nsg_msg *);
LM_IMPORT int LM_CALL IsDialogMessageW(void *,struct nsg_msg *);
LM_IMPORT uint32_t LM_CALL MsgWaitForMultipleObjectsEx(uint32_t,void *const *,uint32_t,uint32_t,uint32_t);
LM_IMPORT void *LM_CALL GetModuleHandleW(const uint16_t *);
LM_IMPORT const uint16_t *LM_CALL GetCommandLineW(void);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
struct nsg_gui;
struct nsg_view {struct nsg_gui *owner;void *window,*controls[6];uint32_t type,quarantined;uint64_t generation;uint16_t text[768];};
/* One native class per process/module instance. Views stay resident through
 * WM_NCDESTROY; failed destruction keeps both state and callback code live.
 * This is an independent English text UI, not original bitmaps/dialog assets. */
struct nsg_gui {uint32_t magic,registered,error;void *instance;struct nsc_state *controller;struct nsg_view views[34];};
int LM_CALL nsg_initialize(struct nsg_gui *,struct nsc_state *,void *);
int LM_CALL nsg_show(struct nsg_gui *,const struct nsc_dialog *,const uint16_t *,const uint16_t *);
int LM_CALL nsg_hide(struct nsg_gui *,const struct nsc_dialog *);
int LM_CALL nsg_close(struct nsg_gui *);
_Static_assert(sizeof(struct nsg_class)==(sizeof(void *)==4?40:72),"WNDCLASSW");
_Static_assert(sizeof(struct nsg_msg)==(sizeof(void *)==4?28:48),"Windows MSG; lPrivate is _MAC-only in the SDK header");
#endif
