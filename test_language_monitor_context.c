/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads, synthetic Windows APIs. */
#define LM_IPC_FIXTURE_MAIN old_context_ipc_main
#define LM_IPC_FIXTURE_LINKAGE static __attribute__((unused))
#define WriteFile old_context_WriteFile
#include "test_language_monitor_ipc.c"
#undef WriteFile
#undef LM_IPC_FIXTURE_MAIN
#undef LM_IPC_FIXTURE_LINKAGE
#include "status_controller.h"

static struct nsc_state controller;
static struct nsm_stream decoder;
static unsigned queries, shown, decoded;
static const uint16_t *expected_printer = u"Printer";
static _Atomic uint32_t stop_after_write;
int WriteFile(void *handle,const void *data,uint32_t bytes,uint32_t *done,void *io) {
  int result=old_context_WriteFile(handle,data,bytes,done,io);
  uint32_t stop_at=stop_after_write;
  if(stop_at&&g.writes==stop_at) {g.broker.stopping=1;assert(SetEvent(g.broker.stop));}
  return result;
}
static uint32_t ctxword(const unsigned char *p) {
  return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static int textequal(const uint16_t *a,const uint16_t *b) {
  while(*a&&*a==*b) {a++;b++;}return *a==*b;
}
static int ctxtext(void *c,struct nsm_text t,uint16_t *out,uint32_t cap) {
  (void)c;assert(t.encoding==NSM_UTF16LE&&!(t.bytes&1)&&t.bytes/2<cap);
  for(uint32_t i=0;i<t.bytes/2;i++)out[i]=(uint16_t)(t.data[2*i]|(uint16_t)t.data[2*i+1]<<8);
  out[t.bytes/2]=0;return 1;
}
static int ctxread(void *c,const uint16_t *name,uint32_t kind,uint32_t *out) {
  (void)c;(void)kind;(void)out;assert(textequal(name,expected_printer));return 2;
}
static int ctxwrite(void *c,const uint16_t *n,uint32_t k,uint32_t v) {(void)c;(void)n;(void)k;(void)v;return 1;}
static int ctxload(void *c,uint32_t *id,struct nsc_cart *records) {(void)c;(void)id;(void)records;return 0;}
static int ctxsave(void *c,uint32_t id,const struct nsc_cart *records,uint32_t flags) {(void)c;(void)id;(void)records;(void)flags;return 1;}
static int64_t ctxnow(void *c) {(void)c;return 1;}
static int ctxshow(void *c,const struct nsc_dialog *d,const uint16_t *name,const uint16_t *media) {
  (void)c;(void)media;assert(d->type==21&&textequal(name,expected_printer));shown++;return 1;
}
static int ctxhide(void *c,const struct nsc_dialog *d) {(void)c;(void)d;return 1;}
static int ctxserial(void *c,const uint16_t *name,uint32_t *id) {(void)c;assert(textequal(name,expected_printer));queries++;*id=0;return 1;}
static int ctxemit(void *c,const struct nsm_message *m) {(void)c;decoded++;return nsc_message(&controller,m);}
static void receive(struct pipe *p) {
  unsigned char payload[2048];
  struct nsc_services services={NULL,ctxtext,ctxread,ctxwrite,ctxload,ctxsave,ctxnow,ctxshow,ctxhide,ctxserial,NULL};
  assert(nsc_initialize(&controller,0x98765432,&services));
  assert(nsm_initialize(&decoder,0x98765432,payload,sizeof(payload),ctxemit,NULL));
  for(unsigned i=0;i<p->messages;i++) {
    uint32_t taken=0;assert(nsm_feed(&decoder,p->data[i].bytes,p->data[i].size,&taken)&&taken==p->data[i].size);
  }
  assert(nsm_finish(&decoder)&&queries==1&&shown==1&&decoded==2);
  assert(textequal(controller.printer,expected_printer)&&controller.dialogs[21].active);
  assert(nsc_finish(&controller));
}
static void status_frame(void) {
  const unsigned char status[4]={0x12,0xa4,0,0};
  assert(lmi_notify(&g.binding,2,3,status,4)>0);
}
static void accepted(unsigned n) {g.permit++;until_peers(n);}
static void pair_check(struct pipe *p) {
  assert(!(p->messages&1));
  for(unsigned i=0;i<p->messages;i+=2) {
    assert(p->data[i].size==20&&ctxword(p->data[i].bytes)==0x534d4c5a);
    assert(ctxword(p->data[i].bytes+16)==p->data[i+1].size);
  }
}
static void *context_sender(void *unused) {
  (void)unused;for(unsigned i=0;i<10;i++)assert(lmi_context(&g.binding,u"USB001",u"Printer",123)>0);return NULL;
}
static void *status_sender(void *unused) {(void)unused;for(unsigned i=0;i<10;i++)status_frame();return NULL;}
static void until_blocked(void) {
  uint32_t tick=GetTickCount();while(!g.broker.exited) {assert(GetTickCount()-tick<3000);Sleep(1);}
  assert(g.broker.blocked);
}
static void hex(const unsigned char *p,uint32_t n) {for(uint32_t i=0;i<n;i++)printf("%02x",p[i]);}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];
  assert(!pthread_mutex_init(&h.mutex,NULL)&&!pthread_cond_init(&h.cv,NULL));
  int late=!strncmp(which,"late",4)||!strcmp(which,"copy")||!strcmp(which,"replace")||!strcmp(which,"multi-binding");
  start(late?0:2);attach();
  const uint16_t *port=u"USB001",*printer=u"Printer";
  uint16_t long_port[260],long_printer[260],mutable_port[16]=u"USB001",mutable_printer[16]=u"Printer";
  struct pipe *wire=NULL;
  if(!strcmp(which,"unicode")) {port=u"USB\u4e2d001";printer=u"\u6253\u5370\u673a \"Demo\"";}
  if(!strcmp(which,"max")) {
    for(unsigned i=0;i<259;i++) {long_port[i]='P';long_printer[i]='Q';}long_port[259]=long_printer[259]=0;
    port=long_port;printer=long_printer;
  }
  expected_printer=printer;
  if(!strcmp(which,"invalid")) {
    uint16_t oversized[261];for(unsigned i=0;i<260;i++)oversized[i]='A';oversized[260]=0;
    assert(!lmi_context(NULL,port,printer,123)&&!lmi_context(&g.binding,NULL,printer,123));
    assert(!lmi_context(&g.binding,u"",printer,123)&&!lmi_context(&g.binding,oversized,printer,123));
    assert(!g.writes&&!g.binding.context_bytes);
  } else if(!strcmp(which,"descriptor-free-fail")) {
    assert(lmn_port_close(&h.port)&&lmi_release(&g.binding)&&lmi_stop(&g.broker,3000));
    h.free_fail=h.frees+2; /* accepting peer, then descriptor */
    assert(!lmi_close(&g.broker)&&g.broker.blocked&&g.broker.descriptor);
  } else {
    if(!strcmp(which,"broken-header")||!strcmp(which,"late-broken"))g.write_fail=1;
    if(!strcmp(which,"broken-payload"))g.write_fail=2;
    if(!strcmp(which,"short-context"))g.write_short=2;
    if(!strcmp(which,"overcount"))g.write_over=1;
    if(!strcmp(which,"timeout")||!strcmp(which,"cancel-pending")||!strcmp(which,"late-cancel-pending"))g.write_hang=1;
    if(!strcmp(which,"cancel-pending")||!strcmp(which,"late-cancel-pending"))g.cancel_hang=1;
    if(!strcmp(which,"close-fail")) {g.write_fail=1;g.close_fail=1;}
    if(!strcmp(which,"copy")) {port=mutable_port;printer=mutable_printer;}
    int result=lmi_context(&g.binding,port,printer,123);
    int fatal=!strcmp(which,"overcount")||!strcmp(which,"cancel-pending")||!strcmp(which,"close-fail");
    if(fatal) {
      assert(result<0&&g.broker.blocked);unsigned before=g.writes;
      assert(lmi_context(&g.binding,port,printer,123)<0&&g.writes==before);
    } else {
      assert(result>0);
      if(!strcmp(which,"copy")) {mutable_port[0]=mutable_printer[0]='X';expected_printer=u"Printer";}
      if(!strcmp(which,"replace"))assert(lmi_context(&g.binding,port,printer,124)>0&&g.broker.context_updates==2);
      if(!strcmp(which,"late-stop")||!strcmp(which,"late-stop-last")) {
        struct lmn_port other={0};struct lmi_binding binding={0};struct lmp_effects delegate={0},effects;
        if(!strcmp(which,"late-stop")) {
          struct lmn_config cfg={0};cfg.os_major=6;cfg.port_id=0x11223344;cfg.all_done=h.all_done;
          assert(lmn_port_initialize(&other,"Other",&cfg)&&lmi_attach(&binding,&g.broker,&other,&delegate,&effects));
          other.notifications=1;assert(lmi_context(&binding,u"USB002",u"Other",77)>0);
        }
        stop_after_write=2;g.permit=1;uint32_t tick=GetTickCount();
        while(!g.broker.exited) {assert(GetTickCount()-tick<3000);Sleep(1);}
        assert(!g.broker.blocked&&!g.broker.peers&&g.broker.context_replays==1);
        assert(g.pipes[0]->messages==2&&g.pipes[0]->closed);
        if(binding.magic)assert(lmn_port_close(&other)&&lmi_release(&binding));
      } else if(!strcmp(which,"late-broken")) {
        g.permit=1;uint32_t tick=GetTickCount();
        for(;;) {EnterCriticalSection(&g.broker.cs);unsigned dropped=g.broker.dropped;LeaveCriticalSection(&g.broker.cs);if(dropped)break;assert(GetTickCount()-tick<3000);Sleep(1);}
        assert(!g.broker.blocked&&g.binding.context_bytes);accepted(1);wire=connected(0);
      } else if(!strcmp(which,"late-cancel-pending")) {
        g.permit=1;until_blocked();assert(g.broker.accepting&&g.broker.context_replays==0);
      } else if(!strcmp(which,"multi-binding")) {
        struct lmn_port other={0};struct lmi_binding binding={0};struct lmp_effects delegate={0},effects;
        struct lmn_config cfg={0};cfg.os_major=6;cfg.port_id=0x11223344;cfg.all_done=h.all_done;
        assert(lmn_port_initialize(&other,"Other",&cfg)&&lmi_attach(&binding,&g.broker,&other,&delegate,&effects));
        other.notifications=1;assert(lmi_context(&binding,u"USB002",u"Other",77)>0);accepted(1);
        assert(connected(0)->messages==4&&g.broker.context_replays==2);
        assert(lmn_port_close(&other)&&lmi_release(&binding));accepted(2);
        wire=connected(1);assert(wire->messages==2&&ctxword(wire->data[0].bytes+12)==0x98765432);
      } else if(late) {accepted(1);wire=connected(0);assert(wire->messages==2&&g.broker.context_replays==1);}
      else if(!strcmp(which,"timeout"))assert(!g.broker.peers&&g.broker.dropped==2&&g.binding.context_bytes);
      else {wire=connected(0);assert(wire->messages==2);}
      if(!strcmp(which,"disable")) {
        assert(lmi_context(&g.binding,NULL,NULL,0)>0&&!g.binding.context_bytes);accepted(3);assert(!connected(2)->messages);wire=NULL;
      } else if(!strcmp(which,"clear-job")||!strcmp(which,"other-job")) {
        uint32_t job=!strcmp(which,"clear-job")?123:124;
        unsigned char bytes[4]={(unsigned char)job,0,0,0};assert(lmi_notify(&g.binding,0,4,bytes,4)==2);
        assert((g.binding.context_bytes!=0)==(job!=123));accepted(3);
        assert(connected(2)->messages==(job==123?0u:2u));wire=NULL;
      } else if(!strcmp(which,"concurrent")) {
        pthread_t threads[3];assert(!pthread_create(&threads[0],NULL,context_sender,NULL));
        for(unsigned i=1;i<3;i++)assert(!pthread_create(&threads[i],NULL,status_sender,NULL));
        for(unsigned i=0;i<3;i++)assert(!pthread_join(threads[i],NULL));
        for(unsigned i=0;i<2;i++) {pair_check(connected(i));assert(connected(i)->messages==62);}wire=NULL;
      } else if(wire) {pair_check(wire);status_frame();receive(wire);}
    }
  }
  printf("{\"case\":\"%s\",\"queries\":%u,\"shown\":%u,\"blocked\":%u,\"context_replays\":%u",which,queries,shown,(unsigned)g.broker.blocked,g.broker.context_replays);
  if(wire) {printf(",\"header\":\"");hex(wire->data[0].bytes,wire->data[0].size);printf("\",\"body\":\"");hex(wire->data[1].bytes,wire->data[1].size);printf("\"");}
  printf("}\n");
  if(g.binding.magic) {assert(lmn_port_close(&h.port)&&lmi_release(&g.binding));}
  if(!g.broker.blocked)assert(lmi_close(&g.broker));
  cleanup();return 0;
}
