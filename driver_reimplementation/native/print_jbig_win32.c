/* SPDX-License-Identifier: GPL-2.0-or-later. Ordinary user-mode heap only. */
#include "print_jbig_abi.h"
#include <stddef.h>
__declspec(dllimport) void *__stdcall GetProcessHeap(void);
__declspec(dllimport) void *__stdcall HeapAlloc(void *,uint32_t,size_t);
__declspec(dllimport) int __stdcall HeapFree(void *,uint32_t,void *);
void *jb_allocate(uint32_t n) {return HeapAlloc(GetProcessHeap(),0,n);}
void jb_release(void *p) {if(p)(void)HeapFree(GetProcessHeap(),0,p);}
