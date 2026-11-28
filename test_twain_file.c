/* SPDX-License-Identifier: GPL-2.0-or-later. No filesystem/device/Windows calls. */
#include "twain_core.h"
#include "twain_file_win32.h"
#include "twain_bmp.h"
#include "scanner_win32_api.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { NORMAL, SHORT, WRITE_FAIL, ZERO_WRITE, OVERCOUNT, CREATE_FAIL, CLOSE_FAIL, ALLOC_FAIL, TEMP_PATH_FAIL, TEMP_NAME_FAIL, CONVERT_FAIL, PREPARE_CLOSE_FAIL, FREE_FAIL, PARTIAL_FAIL, ROW_FAIL };
static struct {
    int mode;unsigned creates,closes,writes,temps,allocated,freed,acquired,released,file_open;
    unsigned char file[128],pixels[18];unsigned used;uint16_t path[260];
} f;
void *GetProcessHeap(void) {return (void *)10;}
void *HeapAlloc(void *h,uint32_t flags,size_t n) {assert(h==(void *)10 && !flags);if(f.mode==ALLOC_FAIL)return NULL;f.allocated++;return malloc(n);}
int HeapFree(void *h,uint32_t flags,void *p) {assert(h==(void *)10 && !flags && p);if(f.mode==FREE_FAIL)return 0;f.freed++;free(p);return 1;}
int MultiByteToWideChar(uint32_t cp,uint32_t flags,const char *s,int n,uint16_t *out,int cap) {
    assert(!cp && !flags && n==(int)strlen(s)+1 && cap==260);if(f.mode==CONVERT_FAIL)return 0;
    for(int i=0;i<n;i++)out[i]=(unsigned char)s[i];
    return n;
}
uint32_t GetTempPathW(uint32_t n,uint16_t *p) {assert(n==256);if(f.mode==TEMP_PATH_FAIL)return 256;const char path[]="C:\\Temp\\";for(unsigned i=0;i<sizeof(path);i++)p[i]=(unsigned char)path[i];return sizeof(path)-1;}
uint32_t GetTempFileNameW(const uint16_t *folder,const uint16_t *prefix,uint32_t unique,uint16_t *p) {
    assert(folder[0]=='C' && prefix[0]=='H' && prefix[1]=='P' && prefix[2]=='T' && !prefix[3] && !unique);
    if(f.mode==TEMP_NAME_FAIL)return 0;
    const char name[]="C:\\Temp\\HPT0001.tmp";for(unsigned i=0;i<sizeof(name);i++)p[i]=(unsigned char)name[i];p[14]=(uint16_t)('0'+(++f.temps));return f.temps;
}
void *CreateFileW(const uint16_t *path,uint32_t access,uint32_t share,void *security,uint32_t disposition,uint32_t flags,void *template) {
    assert(path[0]=='C' && access==0xc0000000 && !share && !security && disposition==2 && flags==0x80 && !template && !f.file_open);
    f.creates++;if(f.mode==CREATE_FAIL && f.acquired)return (void *)(uintptr_t)UINTPTR_MAX;
    memcpy(f.path,path,sizeof(f.path));f.used=0;f.file_open=1;return (void *)60;
}
int CloseHandle(void *h) {
    assert(h==(void *)60 && f.file_open);f.closes++;
    if(f.mode==PREPARE_CLOSE_FAIL || (f.mode==CLOSE_FAIL && f.acquired))return 0;
    f.file_open=0;return 1;
}
int WriteFile(void *h,const void *data,uint32_t n,uint32_t *written,struct sw_overlapped *o) {
    assert(h==(void *)60 && f.file_open && !o && n && n<=sizeof(f.file)-f.used);f.writes++;
    if(f.mode==WRITE_FAIL || (f.mode==PARTIAL_FAIL && f.writes>1) || (f.mode==ROW_FAIL && f.writes==3)) {*written=0xdeadbeef;return 0;}
    if(f.mode==ZERO_WRITE) {*written=0;return 1;}
    if(f.mode==OVERCOUNT) {*written=n+1;return 1;}
    uint32_t actual=(f.mode==SHORT || f.mode==PARTIAL_FAIL) && n>3?3:n;memcpy(f.file+f.used,data,actual);f.used+=actual;*written=actual;return 1;
}
static void *allocate(void *c,uint32_t n) {(void)c;return malloc(n);}
static void *lock(void *c,void *p) {(void)c;return p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void free_memory(void *c,void *p) {(void)c;free(p);}
static uint16_t acquire(void *ctx,struct tw_page *p) {
    struct tw_source *s=ctx;f.acquired++;for(unsigned i=0;i<18;i++)f.pixels[i]=(unsigned char)('a'+i);
    uint32_t stride=s->profile.pixel_type==1?3:9;
    const struct tw_page page={f.pixels,f.pixels,2*stride,3,2,stride,150,150,s->profile.pixel_type};*p=page;return 0;
}
static int release(void *c,const struct tw_page *p) {(void)c;assert(p->lease==f.pixels);f.released++;return 0;}
static int event(void *c,const void *p) {(void)c;return p==(void *)1;}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(s,&app,dg,dat,msg,p);}
static uint16_t condition(struct tw_source *s) {struct tw_status status;assert(call(s,1,8,1,&status)==0);return status.condition;}
static uint16_t set(struct tw_source *s,uint16_t cap,uint16_t type,uint16_t item) {struct tw_onevalue v={type,item};struct tw_capability c={cap,5,&v};return call(s,1,1,TWC_SET,&c);}
static void open_source(struct tw_source *s,unsigned pixel) {
    const struct tw_backend b={s,acquire,release,event,allocate,lock,unlock,free_memory};const struct tw_profile p={2,150,150};
    tw_source_initialize(s,&b,p);assert(tw_source_enable_scan_settings(s));assert(tw_source_enable_file_transfer(s,tw_file_win32_backend()));
    assert(!tw_source_enable_file_transfer(s,tw_file_win32_backend()));assert(call(s,1,3,TWC_OPENDS,&identity)==0);
    assert(set(s,0x103,4,1)==0 && set(s,0x101,4,(uint16_t)pixel)==0);
}
static void ready(struct tw_source *s) {struct tw_ui ui={0};assert(call(s,1,9,TWC_ENABLEDS,&ui)==0);struct tw_event e={(void *)1,0};assert(call(s,1,2,TWC_PROCESSEVENT,&e)==4);}
static struct tw_setup_file setup(void) {struct tw_setup_file x={0};memcpy(x.name,"C:\\scan\\output.bmp",19);x.format=0xffff;x.volume=-7;return x;}
static uint32_t le32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void bitmap(unsigned pixel) {
    assert(f.used==78 && f.file[0]=='B' && f.file[1]=='M' && le32(f.file+2)==78 && le32(f.file+10)==54 && le32(f.file+14)==40);
    assert(le32(f.file+18)==3 && le32(f.file+22)==2 && f.file[26]==1 && f.file[28]==24 && !le32(f.file+30) && le32(f.file+34)==24);
    for(unsigned y=0;y<2;y++)for(unsigned x=0;x<3;x++)for(unsigned c=0;c<3;c++) {
        unsigned expected=pixel==1?(unsigned)'a'+(1-y)*3+x:(unsigned)'a'+(1-y)*9+x*3+2-c;
        assert(f.file[54+y*12+x*3+c]==expected);
    }
    assert(!f.file[63] && !f.file[64] && !f.file[65] && !f.file[75] && !f.file[76] && !f.file[77]);
}
static void normal(void) {
    unsigned groups=0;struct tw_source s;open_source(&s,2);assert(s.file_setup_format==2 && !s.file_path[0]);groups++;
    struct tw_capability c={0x110c,0,NULL};assert(call(&s,1,1,TWC_GET,&c)==0 && c.container==4);
    unsigned char *p=c.handle;assert(p[0]==1 && le32(p+2)==1 && !le32(p+6) && !le32(p+10) && p[14]==2);free(c.handle);
    c.cap=0x103;c.handle=NULL;assert(call(&s,1,1,TWC_GET,&c)==0 && le32((unsigned char *)c.handle+2)==3);free(c.handle);
    c.cap=0x1005;c.handle=NULL;assert(call(&s,1,1,TWC_GET,&c)==0 && le32((unsigned char *)c.handle+2)==18);free(c.handle);groups++;
    assert(set(&s,0x110c,4,2)==0 && set(&s,0x110c,1,2)==0);
    assert(set(&s,0x110c,1,4)==1 && condition(&s)==10);groups++;
    struct tw_setup_file x=setup();char original[256];memcpy(original,x.name,256);
    assert(call(&s,1,TWC_SETUP_FILE,TWC_GET,&x)==0 && x.format==4 && x.volume==-7 && !memcmp(x.name,original,256) && f.temps==1);
    uint16_t previous=s.file_path[14];assert(call(&s,1,TWC_SETUP_FILE,TWC_GETDEFAULT,&x)==0 && f.temps==2 && s.file_path[14]!=previous);groups++;
    assert(call(&s,1,TWC_SETUP_FILE,TWC_RESET,&x)==0 && f.temps==3 && x.format==4 && !memcmp(x.name,original,256));groups++;
    x=setup();assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==0 && s.file_setup_format==0xffff && f.creates==1 && f.closes==1 && !f.used);groups++;
    unsigned creates=f.creates;x.name[0]=0;assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==1 && condition(&s)==10 && f.creates==creates);
    memset(x.name,'X',256);assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==1 && condition(&s)==10 && f.creates==creates);
    assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,NULL)==1 && condition(&s)==10);groups++;
    struct tw_ui ui={0};assert(call(&s,1,9,TWC_ENABLEDS,&ui)==0 && s.state==5);x=setup();assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==0);
    assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==1 && condition(&s)==11 && !f.writes);
    struct tw_event e={(void *)1,0};assert(call(&s,1,2,TWC_PROCESSEVENT,&e)==4);assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==0);groups++;
    assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && s.state==7 && s.held && s.done && !f.released);bitmap(2);groups++;
    unsigned writes=f.writes;assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==1 && condition(&s)==11 && f.writes==writes);
    assert(call(&s,1,TWC_SETUP_FILE,TWC_GET,&x)==1 && condition(&s)==11);
    struct tw_pending pending={0};assert(call(&s,1,5,TWC_ENDXFER,&pending)==0 && f.released==1);
    assert(call(&s,1,9,TWC_DISABLEDS,&ui)==0 && call(&s,1,3,TWC_CLOSEDS,NULL)==0);groups++;
    assert(call(&s,1,3,TWC_OPENDS,&identity)==0 && !s.file_path[0] && s.file_setup_format==2 && s.xfer_mech==0);
    assert(set(&s,0x103,4,1)==0 && set(&s,0x101,4,1)==0);ready(&s);
    assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==1 && condition(&s)==10 && s.state==6 && f.writes==writes);groups++;
    x=setup();assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==0);void *dib=NULL;
    assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==1 && condition(&s)==9 && !dib);
    assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==6);bitmap(1);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0 && f.released==2 && !f.file_open && f.allocated==f.freed);groups++;
    assert(groups==12);
}
int main(int argc,char **argv) {
    const char *names[]={"normal","short","write-fail","zero-write","overcount","create-fail","close-fail","alloc-fail","temp-path-fail","temp-name-fail","convert-fail","prepare-close-fail","free-fail","partial-fail","row-fail"};assert(argc==2);
    int found=0;for(unsigned i=0;i<15;i++)if(!strcmp(argv[1],names[i])) {f.mode=(int)i;found=1;}assert(found);
    if(f.mode==NORMAL)normal();
    else {
        struct tw_source s;open_source(&s,1);struct tw_setup_file x=setup();
        if(f.mode==TEMP_PATH_FAIL || f.mode==TEMP_NAME_FAIL) {
            assert(call(&s,1,TWC_SETUP_FILE,TWC_GET,&x)==1 && condition(&s)==22 && !s.file_path[0] && x.format==0xffff);
            assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0 && !f.creates && !f.acquired);
        } else if(f.mode==CONVERT_FAIL || f.mode==PREPARE_CLOSE_FAIL) {
            assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==1 && condition(&s)==(f.mode==CONVERT_FAIL?10:5));
            assert(call(&s,1,3,TWC_CLOSEDS,NULL)==(f.mode==CONVERT_FAIL?0:1) && !f.acquired);
        } else {
            assert(call(&s,1,TWC_SETUP_FILE,TWC_SET,&x)==0);ready(&s);uint16_t result=call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL);
            if(f.mode==SHORT) {assert(result==6 && !f.file_open && f.writes>3);bitmap(1);}
            else {assert(result==1 && condition(&s)==(f.mode==ALLOC_FAIL?2:(f.mode==CLOSE_FAIL || f.mode==FREE_FAIL)?5:22) && s.state==6 && s.held && !s.done);}
            unsigned creates=f.creates,writes=f.writes,closes=f.closes;
            if(f.mode==CLOSE_FAIL || f.mode==FREE_FAIL) {
                assert(s.uncertain && f.file_open==(f.mode==CLOSE_FAIL) && call(&s,1,3,TWC_CLOSEDS,NULL)==1 && !f.released);
                assert(call(&s,2,TWC_IMAGE_FILE,TWC_GET,NULL)==1 && f.creates==creates && f.writes==writes && f.closes==closes);
            } else {assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0 && f.released==1 && !f.file_open);}
            if(f.mode==WRITE_FAIL || f.mode==ZERO_WRITE || f.mode==OVERCOUNT)assert(f.writes==1);
            if(f.mode==PARTIAL_FAIL)assert(f.writes==2 && f.used==3);
            if(f.mode==ROW_FAIL)assert(f.writes==3 && f.used==66);
        }
    }
    assert(f.allocated==f.freed+(f.mode==FREE_FAIL?1u:0));printf("%s file transfer passed; synthetic API only\n",argv[1]);return 0;
}
