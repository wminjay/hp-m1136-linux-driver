/* SPDX-License-Identifier: GPL-2.0-or-later.
 * Compile the unmodified production frontend into this test-only module.
 * The sole transport implementation linked here generates synthetic frames.
 */
#include "test_twain_native_pipeline.h"
#ifdef M1136_ONE_PAGE_PROBE_FIXTURE
#define DS_Entry pipeline_source_entry
#endif
#include "twain_capture_win32.c"
#ifdef M1136_ONE_PAGE_PROBE_FIXTURE
#undef DS_Entry
#endif
void * __cdecl memset(void *p,int v,size_t n) {volatile unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=(unsigned char)v;return p;}
void * __cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
void * __cdecl memmove(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;if((uintptr_t)a<(uintptr_t)b){for(size_t i=0;i<n;i++)a[i]=b[i];}else{while(n){n--;a[n]=b[n];}}return d;}
uint32_t SW_CALL LabPrepare(uint32_t pages,uint32_t delay,uint32_t shared) {
    if(!initialized || source.state!=4 || source.owner==0 || source.async_pending || source.settings_active || source.uncertain)return 1;
    if(shared>2 || twain_capture_set_settings_mode(shared==1,shared==1))return 2;
    /* Explicit fixture-only mode2 exercises the production legacy fallback.
     * Modes0/1 retain the production frontend's normal stream backend. */
    source.stream_backend=shared==2?(struct tw_stream_backend){0}:*tw_bound_stream_backend();
    return pipeline_wire_prepare(pages,delay);
}
#ifdef M1136_ONE_PAGE_PROBE_FIXTURE
uint16_t SW_CALL DS_Entry(const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    if(dg==TWC_CONTROL && dat==TWC_UI && msg==TWC_ENABLEDS && data &&
       !((const struct tw_ui *)data)->show_ui && LabPrepare(1,0,0))return TWC_FAILURE;
    return pipeline_source_entry(origin,dg,dat,msg,data);
}
#endif
uint32_t SW_CALL LabObserve(struct pipeline_observation *o) {
    if(!o || o->bytes!=sizeof(*o) || o->version!=1)return 1;
    struct pipeline_observation next={.bytes=sizeof(*o),.version=1,.state=source.state,
        .condition=source.condition,.uncertain=source.uncertain,.async_pending=source.async_pending,
        .settings_active=source.settings_active};
    pipeline_wire_observe(&next.wire);
    /* Capture globals are read only after the core has collected its worker. */
    next.can_unload=initialized && source.state==3 && !source.owner && !source.uncertain &&
        !source.async_pending && !source.settings_active && !next.wire.live &&
        capture_win32_idle() && !tw_palette_win32_uncertain();
    *o=next;return 0;
}
uint32_t SW_CALL LabRetire(void) {
    struct pipeline_observation o={.bytes=sizeof(o),.version=1};
    if(LabObserve(&o) || !o.can_unload)return 1;
    return pipeline_wire_retire();
}
