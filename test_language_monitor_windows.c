/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic lower port; no spooler job. */
#include "language_monitor_base.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT void *LM_CALL GetProcAddress(void *,const char *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
LM_IMPORT int LM_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
LM_IMPORT uint32_t LM_CALL GetLastError(void);
typedef int (LM_CALL *open_entry)(struct lm_state *,const struct lm_monitor *,const uint16_t *,const uint16_t *);
typedef int (LM_CALL *start_entry)(struct lm_state *,const uint16_t *,uint32_t,uint32_t,const void *);
typedef int (LM_CALL *write_entry)(struct lm_state *,const void *,uint32_t,uint32_t *);
typedef int (LM_CALL *read_entry)(struct lm_state *,void *,uint32_t,uint32_t *);
typedef int (LM_CALL *one_entry)(struct lm_state *);
typedef int (LM_CALL *data_entry)(struct lm_state *,uint32_t,const uint16_t *,const void *,uint32_t,void *,uint32_t,uint32_t *);
static uintptr_t opaque(void) {return sizeof(void *)==8?(uintptr_t)UINT64_C(0x123400001136):0x1136;}
static int LM_CALL port_open(const uint16_t *name,void **out) {if(!name||!*name||!out)return 0;*out=(void *)opaque();return 1;}
static int LM_CALL port_write(void *p,const void *data,uint32_t n,uint32_t *done) {if(p!=(void *)opaque()||!data||n!=4||!done)return 0;*done=4;return 1;}
static int LM_CALL port_read(void *p,void *data,uint32_t n,uint32_t *done) {if(p!=(void *)opaque()||!data||n!=4||!done)return 0;unsigned char *b=data;for(uint32_t i=0;i<4;i++)b[i]=(unsigned char)(i+1);*done=4;return 1;}
static int LM_CALL port_close(void *p) {return p==(void *)opaque();}
static int LM_CALL port_data(void *p,uint32_t control,const uint16_t *value,const void *in,uint32_t in_n,void *out,uint32_t out_n,uint32_t *done) {
    if(p!=(void *)opaque()||control!=0x1234||value||!in||in_n!=2||!out||out_n!=4||!done)return 0;
    return port_read(p,out,out_n,done);
}
void lm_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_language_monitor_base_partial.dll");if(!module) {ExitProcess(2);return;}
    open_entry open=(open_entry)GetProcAddress(module,"M1136LMOpen");start_entry start=(start_entry)GetProcAddress(module,"M1136LMStart");
    write_entry write=(write_entry)GetProcAddress(module,"M1136LMWrite");read_entry read=(read_entry)GetProcAddress(module,"M1136LMRead");
    one_entry end=(one_entry)GetProcAddress(module,"M1136LMEnd"),close=(one_entry)GetProcAddress(module,"M1136LMClose");data_entry data=(data_entry)GetProcAddress(module,"M1136LMData");
    int pass=open&&start&&write&&read&&end&&close&&data;
    struct lm_state state;unsigned char *bytes=(void *)&state;for(size_t i=0;i<sizeof(state);i++)bytes[i]=0;
    struct lm_monitor lower;bytes=(void *)&lower;for(size_t i=0;i<sizeof(lower);i++)bytes[i]=0;
    lower.open=port_open;lower.write=port_write;lower.read=port_read;lower.close=port_close;lower.data=port_data;
    unsigned char output[4]={0};uint32_t done=0;
    if(pass) {
        pass=!start(NULL,NULL,0,0,NULL) && GetLastError()==87 && !end(NULL) && GetLastError()==87;
        pass=pass && open(&state,&lower,L"synthetic-port",NULL)==1 && state.magic==LM_MAGIC;
        if(state.magic==LM_MAGIC) {
            pass=pass && write(&state,"test",4,&done)==1 && done==4;
            pass=pass && read(&state,output,4,&done)==1 && done==4 && output[0]==1 && output[3]==4;
            pass=pass && data(&state,0x1234,NULL,"in",2,output,4,&done)==1 && done==4;
            pass=close(&state)==1 && !state.magic && pass;
        }
    }
    if(!FreeLibrary(module)) {ExitProcess(3);return;}
    if(!pass) {ExitProcess(1);return;}
    const char text[]="{\"result\":\"passed\",\"profile\":\"partial-language-monitor-base-ABI\"}\r\n";
    if(!WriteFile(GetStdHandle((uint32_t)-11),text,sizeof(text)-1,&done,NULL)||done!=sizeof(text)-1) {ExitProcess(4);return;}ExitProcess(0);
}
