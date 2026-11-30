/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_win32.h"
static void *resolve(const char *name) {
    void *first=GetModuleHandleA("SPOOLSS");
    if(first) {void *p=GetProcAddress(first,name);if(p)return p;}
    void *second=GetModuleHandleA("WINSPOOL.DRV");
    if(second) {void *p=GetProcAddress(second,name);if(p)return p;}
    SetLastError(first||second?127:126);return NULL;
}
static void set_error(void *context,uint32_t error) {(void)context;SetLastError(error);}
static uint32_t thread(void *context) {(void)context;return GetCurrentThreadId();}
static int open_printer(void *context,const uint16_t *name,int unicode,void **out) {
    (void)context;
    if(!name || (unicode?!*name:!*(const unsigned char *)name))return 0;
    typedef int (LM_CALL *entry)(const void *,void **,void *);entry fn=(entry)resolve(unicode?"OpenPrinterW":"OpenPrinterA");
    return fn?fn(name,out,NULL):0;
}
static int close_printer(void *context,void *printer) {(void)context;typedef int (LM_CALL *entry)(void *);entry fn=(entry)resolve("ClosePrinter");return fn?fn(printer):0;}
static int set_job(void *context,void *printer,uint32_t job,uint32_t command,int unicode) {
    (void)context;typedef int (LM_CALL *entry)(void *,uint32_t,uint32_t,const void *,uint32_t);entry fn=(entry)resolve(unicode?"SetJobW":"SetJobA");
    return fn?fn(printer,job,0,NULL,command):0;
}
static int copy_name(void *context,const uint16_t *name,int unicode,char *out,uint32_t capacity) {
    (void)context;if(!name)return 0;
    if(unicode)return WideCharToMultiByte(0,0,name,-1,out,(int)capacity,NULL,NULL);
    const unsigned char *text=(const void *)name;uint32_t length=0;while(length<capacity && text[length])length++;
    if(length==capacity)return 0;
    for(uint32_t i=0;i<=length;i++)out[i]=(char)text[i];
    return (int)length+1;
}
static const struct lm_backend backend={NULL,set_error,thread,open_printer,close_printer,set_job,copy_name};
static int valid(struct lm_state *s) {if(s && s->magic==LM_MAGIC)return 1;SetLastError(87);return 0;}
int LM_CALL lm_open_win32(struct lm_state *s,const struct lm_monitor *lower,const uint16_t *port,const uint16_t *printer) {
    if(!s||!lower||!lower->open) {SetLastError(87);return 0;}return lm_base_open(s,&backend,lower,port,printer,LM_UNICODE|LM_NT);
}
int LM_CALL lm_open_monitor2_win32(struct lm_state *s,const struct lm_monitor *lower,const uint16_t *port,const uint16_t *printer,const struct lm_port_opener *opener) {
    return lm_base_open_monitor2(s,&backend,lower,port,printer,opener);
}
int LM_CALL lm_start_win32(struct lm_state *s,const uint16_t *name,uint32_t job,uint32_t level,const void *info) {return valid(s)?lm_base_start(s,name,job,level,info):0;}
int LM_CALL lm_write_win32(struct lm_state *s,const void *p,uint32_t n,uint32_t *done) {return valid(s)?lm_base_write(s,p,n,done):0;}
int LM_CALL lm_read_win32(struct lm_state *s,void *p,uint32_t n,uint32_t *done) {return valid(s)?lm_base_read(s,p,n,done):0;}
int LM_CALL lm_end_win32(struct lm_state *s) {return valid(s)?lm_base_end(s):0;}
int LM_CALL lm_close_win32(struct lm_state *s) {return valid(s)?lm_base_close(s):0;}
int LM_CALL lm_data_win32(struct lm_state *s,uint32_t control,const uint16_t *value,const void *in,uint32_t in_n,void *out,uint32_t out_n,uint32_t *done) {return valid(s)?lm_base_data(s,control,value,in,in_n,out,out_n,done):0;}
