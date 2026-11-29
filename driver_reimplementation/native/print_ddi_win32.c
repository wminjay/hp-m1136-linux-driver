/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#if defined(_WIN32)
#define IMP __declspec(dllimport)
/* Freestanding object copies may lower to these CRT-shaped local helpers. */
void *__cdecl memcpy(void *destination,const void *source,size_t n) {
    volatile unsigned char *d=destination;const volatile unsigned char *s=source;for(size_t i=0;i<n;i++)d[i]=s[i];return destination;
}
void *__cdecl memset(void *destination,int value,size_t n) {
    volatile unsigned char *d=destination;for(size_t i=0;i<n;i++)d[i]=(unsigned char)value;return destination;
}
#else
#define IMP
#include <string.h>
#endif
IMP void *PD_CALL GetProcessHeap(void);
IMP void *PD_CALL HeapAlloc(void *,uint32_t,size_t);
IMP int PD_CALL HeapFree(void *,uint32_t,void *);
IMP uint32_t PD_CALL GetPrinterDataA(void *,const char *,uint32_t *,unsigned char *,uint32_t,uint32_t *);
IMP void *PD_CALL EngCreatePalette(uint32_t,uint32_t,const uint32_t *,uint32_t,uint32_t,uint32_t);
IMP int PD_CALL EngDeletePalette(void *);
IMP void *PD_CALL EngCreateBitmap(struct pd_size,int32_t,uint32_t,uint32_t,void *);
IMP int PD_CALL EngAssociateSurface(void *,void *,uint32_t);
IMP int PD_CALL EngDeleteSurface(void *);
/* The independent build binds standard Winspool output. The original route
   uses the GC export, whose standard spool path delegates to Winspool. */
IMP int PD_CALL WritePrinter(void *,const void *,uint32_t,uint32_t *);
IMP int PD_CALL EngCheckAbort(const struct pd_surface *);
IMP void PD_CALL SetLastError(uint32_t);
#ifdef PD_INDEPENDENT_IMF
IMP uint32_t PD_CALL GetLastError(void);
IMP int PD_CALL GetPrinterW(void *,uint32_t,unsigned char *,uint32_t,uint32_t *);

static int queue_value(const unsigned char *data,uint32_t bytes,uint32_t slot,const char *expected) {
    const uint16_t *field;
    memcpy(&field,data+slot*sizeof(field),sizeof(field));
    uintptr_t start=(uintptr_t)data, address=(uintptr_t)field;
    if(address<start||address-start>=bytes||address%sizeof(*field))return 0;
    uint32_t available=(bytes-(uint32_t)(address-start))/sizeof(*field);
    for(uint32_t i=0;i<available;i++) {
        uint16_t actual=field[i];
        char wanted=expected[i];
        if(actual>='A'&&actual<='Z')actual=(uint16_t)(actual+'a'-'A');
        if(actual!=(unsigned char)wanted)return 0;
        if(!wanted)return 1;
    }
    return 0;
}

static uint32_t independent_queue(void *printer) {
    uint32_t needed=0;
    if(GetPrinterW(printer,2,NULL,0,&needed))return 13;
    uint32_t error=GetLastError();
    if(error!=122)return error?error:13;
    const uint32_t minimum=sizeof(void *)==8?136:84; /* PRINTER_INFO_2W */
    if(needed<minimum||needed>1024*1024)return 13;
    uint32_t capacity=needed;
    unsigned char *data=HeapAlloc(GetProcessHeap(),0,capacity);
    if(!data)return 8;
    if(!GetPrinterW(printer,2,data,capacity,&needed)) {
        error=GetLastError();
        if(!error)error=13;
    } else if(needed<minimum||needed>capacity)error=13;
    else error=queue_value(data,needed,9,"m1136imf")&&queue_value(data,needed,10,"imf")?0:50;
    (void)HeapFree(GetProcessHeap(),0,data);
    return error;
}
#endif
static void *allocate(void *c,uint32_t n) {(void)c;return HeapAlloc(GetProcessHeap(),0,n);}
static void release(void *c,void *p) {(void)c;(void)HeapFree(GetProcessHeap(),0,p);}
static uint32_t query(void *c,void *printer) {
    (void)c;uint32_t value=0,type=0,needed=0;
    return !GetPrinterDataA(printer,"OrSdFlags",&type,(unsigned char *)&value,4,&needed)&&type==4&&needed==4?value:0;
}
static void *palette(void *c) {(void)c;return EngCreatePalette(4,0,NULL,0,0,0);}
static uint32_t delete_palette(void *c,void *p) {(void)c;return EngDeletePalette(p)!=0;}
static void *bitmap(void *c,struct pd_size size,int32_t stride,uint32_t format,uint32_t flags,void *bits) {
    /* Hatch storage belongs to the PDEV and outlives EngDeleteSurface.
       A NULL buffer asks GDI to allocate the main drawing surface. */
    (void)c;return EngCreateBitmap(size,stride,format,flags,bits);
}
static uint32_t associate(void *c,void *surface,void *hdev,uint32_t flags) {(void)c;return EngAssociateSurface(surface,hdev,flags)!=0;}
static uint32_t delete_surface(void *c,void *p) {(void)c;return EngDeleteSurface(p)!=0;}
static uint32_t write_printer(void *c,void *p,const unsigned char *data,uint32_t n,uint32_t *done) {(void)c;return WritePrinter(p,data,n,done)!=0;}
static uint32_t check_abort(void *c,const struct pd_surface *p) {(void)c;return EngCheckAbort(p)!=0;}
static void set_error(void *c,uint32_t e) {(void)c;SetLastError(e);}
static uint32_t begin_document(void *c,void *p) {
    (void)c;uint32_t raw=0,type=0,needed=0;
    uint32_t status=GetPrinterDataA(p,"RawMode",&type,(unsigned char *)&raw,4,&needed);
    if(status&&status!=2) {SetLastError(status);return 0;}
    if(!status&&(type!=4||needed!=4)) {SetLastError(87);return 0;}
    if(!status&&raw) {SetLastError(50);return 0;}
#ifdef PD_INDEPENDENT_IMF
    status=independent_queue(p);
    if(status) {SetLastError(status);return 0;}
#endif
    return 1;
}
const struct pd_services *pd_default_services(void) {
    static const struct pd_services services={NULL,allocate,release,query,palette,delete_palette,bitmap,associate,delete_surface,write_printer,check_abort,set_error,begin_document};return &services;
}
