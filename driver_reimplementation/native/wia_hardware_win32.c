/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_hardware_win32.h"
WA_IMPORT int32_t WA_CALL RegOpenKeyExW(void *,const uint16_t *,uint32_t,uint32_t,void **);
WA_IMPORT int32_t WA_CALL RegQueryValueExW(void *,const uint16_t *,uint32_t *,uint32_t *,void *,uint32_t *);
WA_IMPORT int32_t WA_CALL RegCloseKey(void *);
WA_IMPORT uint32_t WA_CALL GetWindowsDirectoryW(uint16_t *,uint32_t);
WA_IMPORT int WA_CALL PathAppendW(uint16_t *,const uint16_t *);
WA_IMPORT void *WA_CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
WA_IMPORT void *WA_CALL CreateEventW(void *,int,int,const uint16_t *);
WA_IMPORT uint32_t WA_CALL GetLastError(void);
WA_IMPORT int WA_CALL CloseHandle(void *);
static int32_t open_key(void *c,void *parent,void **key) {(void)c;return RegOpenKeyExW(parent,u"DeviceData",0,0x20019,key);}
static int32_t query(void *c,void *key,const uint16_t *name,uint32_t *type,void *data,uint32_t *bytes) {(void)c;return RegQueryValueExW(key,name,NULL,type,data,bytes);}
static int32_t close_key(void *c,void *key) {(void)c;return RegCloseKey(key);}
static uint32_t windows_directory(void *c,uint16_t *text,uint32_t n) {(void)c;return GetWindowsDirectoryW(text,n);}
static int append(void *c,uint16_t *text,const uint16_t *more) {(void)c;return PathAppendW(text,more);}
static int32_t port(void *c,void *control,uint16_t *text,uint32_t n) {(void)c;struct wh_control *p=control;return p->vt->port(p,text,n);}
static int32_t open_file(void *c,const uint16_t *name,void **out) {
    (void)c;void *file=CreateFileW(name,0xc0000000,0,NULL,3,0x40000004,NULL);uint32_t error=GetLastError();
    if(file==(void *)(intptr_t)-1)return (int32_t)(error|0x80070000u);
    if(!file)return WA_UNEXPECTED;
    *out=file;return 0;
}
static int32_t create_event(void *c,void **out) {(void)c;void *event=CreateEventW(NULL,0,0,NULL);if(!event)return (int32_t)(GetLastError()|0x80070000u);*out=event;return 0;}
static int close_handle(void *c,void *handle) {(void)c;return CloseHandle(handle)?0:1;}
void wh_win32_configure(struct wh_state *s) {s->services=(struct wh_services){NULL,open_key,query,close_key,windows_directory,append,port,open_file,create_event,close_handle};}
