/* SPDX-License-Identifier: GPL-2.0-or-later. ABI probe; synthetic handles only. */
#include "language_monitor_stream_win32.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
LM_IMPORT int LM_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int (LM_CALL *prefix_entry)(const struct lms_job *,const struct lms_settings *,const struct lms_time *,char *,uint32_t,struct lms_plan *);
typedef int (LM_CALL *begin_entry)(struct lms_state *,struct lm_state *,uint32_t,uint32_t,uint32_t);
typedef int (LM_CALL *write_entry)(struct lms_state *,const void *,uint32_t,uint32_t *);
typedef int (LM_CALL *read_entry)(struct lms_state *,void *,uint32_t,uint32_t *);
static int LM_CALL port_write(void *p,const void *data,uint32_t n,uint32_t *done) {if(p!=(void *)(uintptr_t)0x1136||!data||!done||n>4096u-((uintptr_t)data&4095u))return 0;*done=n;return 1;}
static int LM_CALL port_read(void *p,void *data,uint32_t n,uint32_t *done) {if(p!=(void *)(uintptr_t)0x1136||n!=4||!data||!done)return 0;unsigned char *b=data;for(uint32_t i=0;i<4;i++)b[i]=(unsigned char)i;*done=4;return 1;}
static int equal(const char *a,const char *b,uint32_t n) {for(uint32_t i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
void lm_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_language_monitor_stream_partial.dll");if(!module) {ExitProcess(2);return;}
    prefix_entry prefix=(prefix_entry)GetProcAddress(module,"M1136LMPrefix");begin_entry begin=(begin_entry)GetProcAddress(module,"M1136LMStreamBegin");
    write_entry write=(write_entry)GetProcAddress(module,"M1136LMStreamWrite");read_entry read=(read_entry)GetProcAddress(module,"M1136LMStreamRead");
    int pass=prefix&&begin&&write&&read;uint32_t done=99;
    struct lms_job job={3,0,1,0x80000000,60,60};struct lms_settings settings={0};struct lms_time time={2026,11,4,26,13,45,9,0};struct lms_plan plan={0};char output[32];
    struct lm_state base;unsigned char *b=(void *)&base;for(size_t i=0;i<sizeof(base);i++)b[i]=0;
    struct lms_state state;b=(void *)&state;for(size_t i=0;i<sizeof(state);i++)b[i]=0;
    if(pass) {
        pass=!begin(NULL,NULL,0,0,0)&&GetLastError()==87&&!write(NULL,NULL,0,&done)&&GetLastError()==87&&!read(NULL,NULL,0,&done)&&GetLastError()==87;
        const char expected[]="\x1b%-12345X\n@PJL JOB\n";
        pass=pass&&prefix(&job,&settings,&time,output,sizeof(output),&plan)&&plan.bytes==sizeof(expected)-1&&plan.named_job==1&&equal(output,expected,plan.bytes);
        base.magic=LM_MAGIC;base.port_owned=1;base.printer_owned=1;base.port=(void *)(uintptr_t)0x1136;base.job=123;base.lower.write=port_write;base.lower.read=port_read;
        state.magic=LMS_MAGIC;state.phase=3;state.base=&base;state.job.job_id=123;
        pass=pass&&write(&state,"test",4,&done)&&done==4&&state.confirmed_user==4&&state.reported_user==4;
        pass=pass&&read(&state,output,4,&done)&&done==4&&output[0]==0&&output[3]==3;
    }
    if(!FreeLibrary(module)) {ExitProcess(3);return;}if(!pass) {ExitProcess(1);return;}
    const char text[]="{\"result\":\"passed\",\"profile\":\"partial-language-monitor-stream-ABI\"}\r\n";
    if(!WriteFile(GetStdHandle((uint32_t)-11),text,sizeof(text)-1,&done,NULL)||done!=sizeof(text)-1) {ExitProcess(4);return;}ExitProcess(0);
}
