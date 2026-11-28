/* SPDX-License-Identifier: GPL-2.0-or-later. SDK ABI facts, not PE execution.
 * Reference: Microsoft win32metadata WinSDK/RecompiledIdlHeaders/um/WinUser.h,
 * WNDCLASSW and Windows MSG (the lPrivate extension is guarded by _MAC).
 */
#include "status_gui_win32.h"
#include "status_controller_win32.h"
#define OFFSET(type,field,x86,x64) _Static_assert(offsetof(struct type,field)==(sizeof(void *)==4?(x86):(x64)),#type "." #field)
OFFSET(nsg_class,style,0,0);
OFFSET(nsg_class,procedure,4,8);
OFFSET(nsg_class,class_extra,8,16);
OFFSET(nsg_class,window_extra,12,20);
OFFSET(nsg_class,instance,16,24);
OFFSET(nsg_class,icon,20,32);
OFFSET(nsg_class,cursor,24,40);
OFFSET(nsg_class,brush,28,48);
OFFSET(nsg_class,menu,32,56);
OFFSET(nsg_class,name,36,64);
OFFSET(nsg_msg,window,0,0);
OFFSET(nsg_msg,message,4,8);
OFFSET(nsg_msg,wparam,8,16);
OFFSET(nsg_msg,lparam,12,24);
OFFSET(nsg_msg,time,16,32);
OFFSET(nsg_msg,x,20,36);
OFFSET(nsg_msg,y,24,40);
OFFSET(nsc_printer_defaults,datatype,0,0);
OFFSET(nsc_printer_defaults,devmode,4,8);
OFFSET(nsc_printer_defaults,access,8,16);
OFFSET(nsc_cart,id,0,0);
OFFSET(nsc_cart,first,8,8);
OFFSET(nsc_cart,due0,16,16);
OFFSET(nsc_cart,flags,24,24);
OFFSET(nsc_cart,due1,40,40);
OFFSET(nsc_cart,due2,48,48);
OFFSET(nsw_guid,a,0,0);
OFFSET(nsw_guid,b,4,4);
OFFSET(nsw_guid,c,6,6);
OFFSET(nsw_guid,d,8,8);
OFFSET(nsw_interface,size,0,0);
OFFSET(nsw_interface,guid,4,4);
OFFSET(nsw_interface,flags,20,20);
OFFSET(nsw_interface,reserved,24,24);
OFFSET(nsw_devinfo,size,0,0);
OFFSET(nsw_devinfo,guid,4,4);
OFFSET(nsw_devinfo,instance,20,20);
OFFSET(nsw_devinfo,reserved,24,24);
#if defined(_WIN64)
#pragma pack(push,8)
#else
#pragma pack(push,1)
#endif
struct nsw_sdk_detail {uint32_t size;uint16_t path[1];};
#pragma pack(pop)
OFFSET(nsw_sdk_detail,path,4,4);
_Static_assert(sizeof(struct nsw_sdk_detail)==NSW_DETAIL_CB,"SDK SetupAPI detail size");
int nsg_layout_check(void) {return 1;}
