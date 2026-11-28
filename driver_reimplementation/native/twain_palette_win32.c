/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_palette_win32.h"
#if defined(SW_TEST_API)
#define TP_IMPORT
#define TP_CALL
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define TP_IMPORT __declspec(dllimport)
#define TP_CALL __stdcall
#else
#error "Windows x86/x64 or synthetic API tests required"
#endif
TP_IMPORT void *TP_CALL GetDC(void *);
TP_IMPORT int TP_CALL ReleaseDC(void *,void *);
TP_IMPORT int TP_CALL GetDeviceCaps(void *,int);
TP_IMPORT unsigned TP_CALL GetSystemPaletteEntries(void *,unsigned,unsigned,struct tw_win32_palette_entry *);
static void *pending_dc;
static uint16_t read_system(void *context,struct tw_palette_system *out) {
    (void)context;if(!out)return TWC_CC_BADVALUE;
    if(pending_dc)return TWC_CC_OPERATIONERROR;
    void *dc=GetDC(NULL);unsigned n=0,first=0,last=0;uint16_t cc=0;
    struct tw_win32_palette_entry colors[256];
    if(dc) {
        if(GetDeviceCaps(dc,38)&256) {
            uint32_t reserved=(uint32_t)GetDeviceCaps(dc,106);n=reserved<256?reserved:256;
            int total=GetDeviceCaps(dc,104);first=n/2;last=n-first;
            if(total<0 || (unsigned)total<last)cc=TWC_CC_OPERATIONERROR;
            else if(GetSystemPaletteEntries(dc,0,first,colors)!=first ||
                GetSystemPaletteEntries(dc,(unsigned)total-last,last,colors+256-last)!=last)cc=TWC_CC_OPERATIONERROR;
        }
        if(!ReleaseDC(NULL,dc)) {pending_dc=dc;cc=TWC_CC_OPERATIONERROR;}
    }
    if(cc)return cc;
    out->reserved=n;
    for(unsigned i=0;i<256;i++) {
        unsigned char *color=out->colors[i];
        if(i<first || i>=256-last) {color[0]=colors[i].blue;color[1]=colors[i].green;color[2]=colors[i].red;}
        else color[0]=color[1]=color[2]=0;
        color[3]=0;
    }
    return 0;
}
const struct tw_palette_system_backend *tw_palette_win32_backend(void) {
    static const struct tw_palette_system_backend backend={NULL,read_system};return &backend;
}
int tw_palette_win32_uncertain(void) {return pending_dc!=NULL;}
