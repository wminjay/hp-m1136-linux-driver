#include "driver_reimplementation/native/scanner_memory_abi.h"
#include "driver_reimplementation/native/scanner_owner.h"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); abort(); } } while (0)
#define OK(x) CHECK((x)==NS_OK)
static unsigned cases;
static uint64_t create(int claim) { uint64_t id=0; OK(nb_create(&id)); CHECK(id); if (claim) OK(nb_claim(id,5000)); return id; }
static void close_owner(uint64_t id) { OK(nb_close(id,5000)); CHECK(nb_lease(id)==0); OK(nb_close(id,5000)); OK(nb_forget(id)); OK(nb_forget(id)); OK(nb_wait_empty(5000)); }
static void observed(uint64_t id,uint64_t seq,uint64_t *out) { OK(nb_observe(id,seq,5000,out,NB_WORDS)); CHECK(out[1] && !out[3]); }
static void basic_write(void) {
    uint64_t id=create(1),r[NB_WORDS];
    OK(nb_bind(id,1,NS_WRITE,3)); OK(nb_start(id,1,"abc",3,1,3,0,0,1)); observed(id,1,r);
    CHECK(r[0] && r[6] && r[7]==3 && r[8] && !r[9]); OK(nb_finish(id,1)); OK(nb_finish(id,1));
    uint64_t stats[4]; OK(nb_stats(id,stats,4)); CHECK(stats[0]==1 && stats[2]==1); close_owner(id); ++cases;
}
static void embedded_zero_read(void) {
    uint64_t id=create(1),r[NB_WORDS],copied=99; char data[4]={1,0,2,3},out[8]; memset(out,7,8);
    OK(nb_bind(id,1,NS_READ,4)); OK(nb_start(id,1,data,4,1,4,0,0,1)); observed(id,1,r);
    CHECK(nb_copy(id,1,out,3,&copied)==NS_RESULT); CHECK(copied==99 && out[0]==7);
    OK(nb_copy(id,1,out,8,&copied)); CHECK(copied==4 && !memcmp(out,data,4) && out[4]==7);
    OK(nb_finish(id,1)); CHECK(nb_copy(id,1,out,8,&copied)==NS_STALE); close_owner(id); ++cases;
}
static void cancel_gate(int honor) {
    uint64_t id=create(1),r[NB_WORDS];
    OK(nb_bind(id,1,NS_WRITE,8)); OK(nb_start(id,1,"abcdefgh",8,1,3,0,1,(uint32_t)honor));
    OK(nb_observe(id,1,5,r,NB_WORDS)); CHECK(!r[1]); CHECK(nb_close(id,5000)==NS_BUSY);
    OK(nb_cancel(id,1)); CHECK(nb_cancel(id,1)==NS_STATE);
    if (!honor) { OK(nb_observe(id,1,5,r,NB_WORDS)); CHECK(!r[1]); OK(nb_unblock(id,1)); }
    observed(id,1,r); CHECK(r[7]==3 && r[9]==(honor?77u:0u) && r[5]);
    OK(nb_finish(id,1)); close_owner(id); ++cases;
}
static void unsubmitted(int bind) {
    uint64_t id=create(1),r[NB_WORDS]; if (bind) OK(nb_bind(id,1,NS_READ,8));
    observed(id,1,r); CHECK(!r[0] && r[6] && !r[7]); OK(nb_finish(id,1));
    CHECK(nb_bind(id,1,NS_READ,8)==NS_ARGUMENT); close_owner(id); ++cases;
}
static void untrusted_count(int known) {
    uint64_t id=create(1),r[NB_WORDS],copied=0; char out[8];
    OK(nb_bind(id,1,NS_READ,8)); OK(nb_start(id,1,"abcdefgh",8,(uint32_t)known,known?9:0,0,0,1));
    observed(id,1,r); CHECK(!r[8]); CHECK(nb_copy(id,1,out,8,&copied)==NS_RESULT);
    OK(nb_finish(id,1)); CHECK(nb_bind(id,2,NS_READ,1)==NS_STATE); close_owner(id); ++cases;
}
static void bad_sequence(void) {
    uint64_t id=create(1),r[NB_WORDS]; OK(nb_bind(id,1,NS_READ,1));
    CHECK(nb_start(id,2,"a",1,1,1,0,0,1)==NS_STALE);
    CHECK(nb_observe(id,2,5000,r,NB_WORDS)==NS_STALE); CHECK(nb_finish(id,2)==NS_STALE);
    OK(nb_finish(id,1)); close_owner(id); ++cases;
}
static void uninitialized_read_not_exported(void) {
    uint64_t id=create(1),r[NB_WORDS]; OK(nb_bind(id,1,NS_READ,8));
    CHECK(nb_start(id,1,"ab",2,1,3,0,0,1)==NS_ARGUMENT);
    observed(id,1,r); CHECK(!r[0]); OK(nb_finish(id,1)); close_owner(id); ++cases;
}
static void *foreign_thread(void *arg) { uint64_t id=*(uint64_t *)arg; CHECK(nb_close(id,5000)==NS_STALE); return NULL; }
static void thread_affinity(void) {
    uint64_t id=create(1); pthread_t t; CHECK(!pthread_create(&t,NULL,foreign_thread,&id));
    CHECK(!pthread_join(t,NULL)); CHECK(nb_lease(id)==1); close_owner(id); ++cases;
}
static void copied_input(void) {
    uint64_t id=create(1),r[NB_WORDS],copied=0; char data[]="abcdef",out[6];
    OK(nb_bind(id,1,NS_READ,6)); OK(nb_start(id,1,data,6,1,6,0,1,0)); memset(data,'X',6);
    OK(nb_unblock(id,1)); observed(id,1,r); OK(nb_copy(id,1,out,6,&copied)); CHECK(!memcmp(out,"abcdef",6));
    OK(nb_finish(id,1)); close_owner(id); ++cases;
}
static void limits(void) {
    uint64_t id=create(1),r[NB_WORDS]; CHECK(nb_bind(id,0,NS_READ,1)==NS_ARGUMENT);
    CHECK(nb_bind(id,1,NS_READ,65537)==NS_ARGUMENT); OK(nb_bind(id,1,NS_READ,1));
    CHECK(nb_observe(id,1,0,r,NB_WORDS)==NS_ARGUMENT); CHECK(nb_observe(id,1,1,r,NB_WORDS-1)==NS_ARGUMENT);
    OK(nb_finish(id,1)); close_owner(id); ++cases;
}
static void stress(void) {
    uint64_t id=create(1),r[NB_WORDS];
    for (uint64_t seq=1;seq<=200;++seq) {
        OK(nb_bind(id,seq,NS_WRITE,8)); OK(nb_start(id,seq,"abcdefgh",8,1,8,0,0,1));
        observed(id,seq,r); CHECK(r[7]==8); OK(nb_finish(id,seq));
    }
    close_owner(id); ++cases;
}
static void registry_bound(void) {
    uint64_t ids[64],extra=0;
    for (int i=0;i<64;++i) ids[i]=create(0);
    CHECK(nb_create(&extra)==NS_LIMIT && extra==0);
    for (int i=0;i<64;++i) close_owner(ids[i]);
    ++cases;
}
int main(void) {
    CHECK(nb_abi()==NB_ABI);
    basic_write(); embedded_zero_read(); cancel_gate(1); cancel_gate(0);
    unsubmitted(0); unsubmitted(1); untrusted_count(1); untrusted_count(0);
    bad_sequence(); uninitialized_read_not_exported(); thread_affinity(); copied_input(); limits(); stress(); registry_bound();
    CHECK(!nb_registry_count()); OK(nb_wait_empty(5000));
    printf("{\"native_abi_cases\":%u,\"stress_transfers\":200,\"owners_remaining\":0}\n",cases);
    return 0;
}
