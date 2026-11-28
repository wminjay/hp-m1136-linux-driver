#include "scanner_usb_sim_abi.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>

static uint64_t make(unsigned read,int actual,int status,int hold,int submit,int cancel,int event) {
    uint64_t id=0; unsigned char source[164]; memset(source,0x5a,sizeof source);
    assert(sb_create(&id,read,read?32:3,512,source,read?164:3,status,actual,submit,cancel,event,hold,0)==0 && id); return id;
}
static void snapshot(uint64_t id,int64_t *w) { assert(sb_snapshot(id,w,SB_WORDS)==0); }
static void close_slot(uint64_t id) { assert(sb_close(id)==0 && sb_close(id)==0 && sb_forget(id)==0 && sb_forget(id)==0); }
static void test_roundtrip(void) {
    uint64_t id=make(1,164,0,0,0,0,0); int64_t w[SB_WORDS]; unsigned char out[512]; uint32_t n=0;
    assert(sb_submit(id,1000)==0 && sb_pump(id,1000)==0); snapshot(id,w);
    assert(w[4] && w[5] && !w[6] && w[14]==32 && w[15]==512 && w[16]==164);
    assert(sb_copy(id,out,sizeof out,&n)==0 && n==512 && out[163]==0x5a && !out[164]);
    assert(sb_close(id)==0); snapshot(id,w); assert(w[20]==1 && w[16]==164); close_slot(id);
}
static void test_pending_cancel(void) {
    uint64_t id=make(1,7,3,1,0,0,0); int64_t w[SB_WORDS];
    assert(sb_submit(id,1000)==0 && sb_cancel(id,1000)==0 && sb_pump(id,1000)==0);
    snapshot(id,w); assert(!w[4] && w[19]==1 && w[23]==1);
    assert(sb_close(id)==3 && sb_forget(id)==2 && sb_cancel(id,1000)==2);
    assert(sb_ready_for_test(id)==0 && sb_pump(id,1000)==0); snapshot(id,w);
    assert(w[4] && w[5] && w[6] && w[16]==7); close_slot(id);
}
static void test_short_write(void) {
    uint64_t id=make(0,2,0,0,0,0,0); int64_t w[SB_WORDS];
    assert(sb_submit(id,1000)==0 && sb_pump(id,1000)==0); snapshot(id,w);
    assert(w[15]==3 && w[16]==2 && w[6] && !w[22] && sb_submit(id,1000)==2); close_slot(id);
}
static void test_definite_reject(void) {
    uint64_t id=make(1,3,0,0,-4,0,0); int64_t w[SB_WORDS]; assert(sb_submit(id,1000)==6); snapshot(id,w);
    assert(w[2] && w[4] && w[5] && !w[16] && !w[3]); close_slot(id);
}
static void test_uncertain_submit(void) {
    uint64_t id=make(1,3,0,0,-6,0,0); int64_t w[SB_WORDS]; assert(sb_submit(id,1000)==6 && sb_close(id)==3);
    assert(sb_pump(id,1000)==0); snapshot(id,w); assert(w[4] && w[6] && w[12]==-6 && w[16]==3); close_slot(id);
}
static void test_overflow_and_event_error(void) {
    for (int status=0;status<=6;status+=6) {
        uint64_t id=make(1,32,status,0,0,0,-1); int64_t w[SB_WORDS];
        assert(sb_submit(id,1000)==0 && sb_pump(id,1000)==6); snapshot(id,w);
        assert(w[4] && w[6] && w[12]==-1 && w[5]==(status==0) && w[8]==32); close_slot(id);
    }
}
static void *foreign(void *arg) {
    uint64_t id=*(uint64_t *)arg, own=make(1,3,0,0,0,0,0); int64_t w[SB_WORDS];
    assert(sb_snapshot(id,w,SB_WORDS)==1 && sb_close(id)==2 && sb_forget(id)==2);
    close_slot(own); return NULL;
}
static void test_affinity(void) {
    uint64_t id=make(1,3,0,0,0,0,0); pthread_t thread;
    assert(!pthread_create(&thread,NULL,foreign,&id) && !pthread_join(thread,NULL)); close_slot(id);
}
static void test_registry_limit(void) {
    uint64_t ids[64]; for (unsigned i=0;i<64;++i) ids[i]=make(1,3,0,0,0,0,0);
    uint64_t extra=0; assert(sb_create(&extra,1,32,512,"a",1,0,1,0,0,0,0,0)==2 && !extra);
    assert(sb_registry_count()==64); for (unsigned i=0;i<64;++i) close_slot(ids[i]);
}
static void test_invalid_arguments(void) {
    uint64_t id=0; assert(sb_create(&id,1,32,512,"a",1,0,2,0,0,0,0,0)==1 && !id);
    assert(sb_create(&id,1,32,511,"a",1,0,1,0,0,0,0,0)==1);
    id=make(1,3,0,0,0,0,0); assert(sb_submit(id,0)==1 && sb_submit(id,30001)==1); close_slot(id);
}
static void test_stress(void) { for (unsigned i=0;i<200;++i) { uint64_t id=make(1,3,0,0,0,0,0); assert(!sb_submit(id,1000) && !sb_pump(id,1000)); close_slot(id); } }
int main(void) {
    assert(sb_abi()==SB_ABI && !sb_registry_count()); test_roundtrip(); test_pending_cancel(); test_short_write();
    test_definite_reject(); test_uncertain_submit(); test_overflow_and_event_error(); test_affinity(); test_registry_limit(); test_invalid_arguments(); test_stress();
    assert(!sb_registry_count()); puts("10 ABI scenarios; 200 serial transfers; registry empty; no USB"); return 0;
}
