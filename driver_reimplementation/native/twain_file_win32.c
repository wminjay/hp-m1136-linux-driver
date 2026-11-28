/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_file_win32.h"
#include "twain_bmp.h"
#include "scanner_win32_api.h"
SW_IMPORT int SW_CALL MultiByteToWideChar(uint32_t,uint32_t,const char *,int,uint16_t *,int);
SW_IMPORT uint32_t SW_CALL GetTempPathW(uint32_t,uint16_t *);
SW_IMPORT uint32_t SW_CALL GetTempFileNameW(const uint16_t *,const uint16_t *,uint32_t,uint16_t *);
struct file_context {void *handle,*row,*heap;unsigned uncertain;};
static struct file_context file;
static int invalid(void *h) {return h==(void *)(uintptr_t)UINTPTR_MAX;}
static uint16_t close_file(struct file_context *c,uint16_t result) {
    if(!CloseHandle(c->handle)) {c->uncertain=1;return TWC_FILE_UNCERTAIN;}
    c->handle=NULL;return result;
}
static uint16_t prepare(void *ctx,const char *name,uint16_t *path) {
    struct file_context *c=ctx;if(c->uncertain)return TWC_FILE_UNCERTAIN;
    unsigned n=0;while(n<256 && name[n])n++;
    if(!n || n==256 || !MultiByteToWideChar(0,0,name,(int)n+1,path,260))return TWC_CC_BADVALUE;
    void *h=CreateFileW(path,0xc0000000,0,NULL,2,0x80,NULL);
    if(invalid(h))return TWC_CC_BADVALUE;
    c->handle=h;return close_file(c,0);
}
static uint16_t temporary(void *ctx,uint16_t *path) {
    struct file_context *c=ctx;if(c->uncertain)return TWC_FILE_UNCERTAIN;
    uint16_t folder[256];for(unsigned i=0;i<256;i++)folder[i]=0;
    uint32_t n=GetTempPathW(256,folder);
    const uint16_t prefix[]={'H','P','T',0};
    if(!n || n>=256 || !GetTempFileNameW(folder,prefix,0,path))return TWC_CC_FILEWRITEERROR;
    return 0;
}
static uint16_t write_bytes(void *ctx,const void *data,uint32_t size) {
    struct file_context *c=ctx;const unsigned char *p=data;
    while(size) {
        uint32_t written=0;
        if(!WriteFile(c->handle,p,size,&written,NULL) || !written || written>size)return TWC_CC_FILEWRITEERROR;
        p+=written;size-=written;
    }
    return 0;
}
static uint16_t write_palette(void *ctx,const uint16_t *path,const struct tw_page *page,const struct tw_palette *palette) {
    struct file_context *c=ctx;if(c->uncertain)return TWC_FILE_UNCERTAIN;
    uint32_t bytes,stride;uint16_t cc=tw_bmp_palette_size(page,palette,&bytes,&stride);if(cc)return cc;
    (void)bytes;
    void *heap=GetProcessHeap();if(!heap)return TWC_CC_LOWMEMORY;
    void *row=HeapAlloc(heap,0,stride);if(!row)return TWC_CC_LOWMEMORY;
    c->row=row;c->heap=heap;
    void *h=CreateFileW(path,0xc0000000,0,NULL,2,0x80,NULL);
    if(invalid(h))cc=TWC_CC_FILEWRITEERROR;
    else {c->handle=h;cc=tw_bmp_palette_encode(page,palette,row,stride,c,write_bytes);cc=close_file(c,cc);}
    /* Synchronous WriteFile returned before the borrowed row is released. */
    if(HeapFree(heap,0,row)) {c->row=NULL;c->heap=NULL;}
    else {c->uncertain=1;cc=TWC_FILE_UNCERTAIN;}
    return cc;
}
static uint16_t write_page(void *ctx,const uint16_t *path,const struct tw_page *page) {
    return write_palette(ctx,path,page,NULL);
}
uint16_t tw_file_win32_palette_write(const struct tw_palette *palette,const uint16_t *path,const struct tw_page *page) {
    return write_palette(&file,path,page,palette);
}
const struct tw_file_backend *tw_file_win32_backend(void) {
    static const struct tw_file_backend backend={&file,prepare,temporary,write_page};return &backend;
}
