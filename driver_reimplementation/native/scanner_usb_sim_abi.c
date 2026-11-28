#define _DARWIN_C_SOURCE
#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#include "scanner_usb_sim_abi.h"
#include "scanner_usb_async.h"
#include <dlfcn.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

struct session {
    uint64_t id,controller;
    struct ua_slot *slot;
    struct libusb_transfer *transfer;
    unsigned char *source;
    uint32_t length,read,hold,wait_ms;
    int32_t status,actual,submit_rc,cancel_rc,event_rc,last_rc;
    int closed,inflight;
    int64_t final[SB_WORDS];
    struct session *next;
};
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t once=PTHREAD_ONCE_INIT;
static pthread_key_t controller_key;
static void *library_pin;
static int key_ready;
static uint64_t next_id=1,next_controller=1;
static struct session *registry;
static const char anchor=0;
static void free_controller(void *p) { free(p); }
static void initialize(void) {
    Dl_info info;
    if (dladdr(&anchor,&info) && info.dli_fname) library_pin=dlopen(info.dli_fname,RTLD_NOW|RTLD_LOCAL);
    if (library_pin && !pthread_key_create(&controller_key,free_controller)) key_ready=1;
    /* Intentional process-lifetime code reference, including TLS destructor. */
}
static uint64_t controller(int create) {
    if (!key_ready) return 0;
    uint64_t *p=pthread_getspecific(controller_key);
    if (!p && create) {
        p=malloc(sizeof(*p)); if (!p) return 0;
        pthread_mutex_lock(&mutex);
        *p=next_controller; if (next_controller) ++next_controller;
        pthread_mutex_unlock(&mutex);
        if (!*p || pthread_setspecific(controller_key,p)) { free(p); return 0; }
    }
    return p?*p:0;
}
static struct session *lookup(uint64_t id) {
    uint64_t tag=controller(0); if (!tag) return NULL;
    pthread_mutex_lock(&mutex);
    struct session *s=registry;
    while (s && s->id!=id) s=s->next;
    if (s && s->controller!=tag) s=NULL;
    pthread_mutex_unlock(&mutex);
    return s; /* Only the non-recycled owning TLS generation may delete it. */
}
static uint64_t now_ms(void *unused) {
    (void)unused; struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return UINT64_MAX;
    return (uint64_t)t.tv_sec*1000+(uint64_t)t.tv_nsec/1000000;
}
static struct libusb_transfer *allocate(void *arg) { (void)arg; return calloc(1,sizeof(struct libusb_transfer)); }
static void release(void *arg,struct libusb_transfer *t) { struct session *s=arg; free(t); s->transfer=NULL; }
static int submit(void *arg,struct libusb_transfer *t) {
    struct session *s=arg; s->transfer=t;
    s->inflight=s->submit_rc==0 || s->submit_rc==LIBUSB_ERROR_BUSY ||
        !((s->submit_rc<=-1 && s->submit_rc>=-12) || s->submit_rc==LIBUSB_ERROR_OTHER);
    return s->submit_rc;
}
static int cancel(void *arg,struct libusb_transfer *t) {
    struct session *s=arg; (void)t; return s->cancel_rc; /* Acceptance never opens test gate. */
}
static int events(void *arg,libusb_context *context,struct timeval *tv,int *done) {
    struct session *s=arg; (void)context; (void)done;
    uint64_t max_ms=(uint64_t)tv->tv_sec*1000+(uint64_t)tv->tv_usec/1000;
    uint32_t ms=s->wait_ms;
    if (ms>max_ms) ms=(uint32_t)max_ms;
    if (ms) {
        struct timespec wait={0,(long)ms*1000000};
        if (nanosleep(&wait,NULL)) return LIBUSB_ERROR_INTERRUPTED; /* No hidden retry. */
    }
    if (!s->hold && s->inflight) {
        struct libusb_transfer *t=s->transfer;
        if (s->read && s->length) memcpy(t->buffer,s->source,s->length);
        t->status=(enum libusb_transfer_status)s->status; t->actual_length=s->actual;
        s->inflight=0; t->callback(t); /* Native C callback, never Python. */
    }
    return s->event_rc;
}
static const struct ua_ops ops={allocate,release,submit,cancel,events,now_ms};
uint32_t sb_abi(void) { return SB_ABI; }
int32_t sb_create(uint64_t *id,uint32_t read,uint32_t logical,uint32_t packet,const void *data,uint32_t length,
                  int32_t status,int32_t actual,int32_t submit_rc,int32_t cancel_rc,int32_t event_rc,uint32_t hold,uint32_t wait_ms) {
    if (!id || *id || read>1 || !logical || logical>65536 || !packet || packet>1024 || (packet&(packet-1)) || hold>1 || wait_ms>100) return UA_ARGUMENT;
    uint32_t capacity=read?((logical+packet-1)/packet)*packet:logical;
    if (length>capacity || (length && !data) || (!read && length!=logical)) return UA_ARGUMENT;
    if (read && (status==0 || status==2 || status==3) && actual>=0 && (uint32_t)actual<=capacity && (uint32_t)actual>length) return UA_ARGUMENT;
    pthread_once(&once,initialize);
    if (!library_pin || !key_ready) return UA_STATE;
    uint64_t tag=controller(1); if (!tag) return UA_MEMORY;
    struct session *s=calloc(1,sizeof(*s)); if (!s) return UA_MEMORY;
    if (length) { s->source=malloc(length); if (!s->source) { free(s); return UA_MEMORY; } memcpy(s->source,data,length); }
    s->length=length; s->read=read; s->status=status; s->actual=actual; s->submit_rc=submit_rc;
    s->cancel_rc=cancel_rc; s->event_rc=event_rc; s->hold=hold; s->wait_ms=wait_ms; s->controller=tag;
    int rc=ua_create(&s->slot,&ops,s,UA_LINUX_USBFS_CONTRACT,(libusb_context *)s,(libusb_device_handle *)s,(int)read,logical,packet,s->source);
    if (rc) { free(s->source); free(s); return rc; }
    pthread_mutex_lock(&mutex);
    unsigned count=0; for (struct session *p=registry;p;p=p->next) ++count;
    if (count>=64 || !next_id) {
        pthread_mutex_unlock(&mutex); ua_destroy(&s->slot); free(s->source); free(s); return UA_STATE;
    }
    s->id=next_id++; s->next=registry; registry=s; *id=s->id;
    pthread_mutex_unlock(&mutex); return UA_OK;
}
static int call(uint64_t id,uint32_t ms,int which) {
    struct session *s=lookup(id);
    if (!s || s->closed) return UA_STATE;
    if (!ms || ms>30000) return UA_ARGUMENT;
    uint64_t now=now_ms(NULL);
    if (now>INT64_MAX-ms) { s->last_rc=UA_CLOCK; return UA_CLOCK; }
    int rc=which==0?ua_submit(s->slot,now+ms):which==1?ua_pump(s->slot,now+ms):ua_cancel(s->slot,now+ms);
    s->last_rc=rc; return rc;
}
int32_t sb_submit(uint64_t id,uint32_t ms) { return call(id,ms,0); }
int32_t sb_pump(uint64_t id,uint32_t ms) { return call(id,ms,1); }
int32_t sb_cancel(uint64_t id,uint32_t ms) { return call(id,ms,2); }
int32_t sb_ready_for_test(uint64_t id) {
    struct session *s=lookup(id); if (!s || s->closed) return UA_STATE;
    s->hold=0; s->wait_ms=0; return UA_OK;
}
int32_t sb_snapshot(uint64_t id,int64_t *out,uint32_t count) {
    struct session *s=lookup(id); if (!s || !out || count!=SB_WORDS) return UA_ARGUMENT;
    if (s->closed) { memcpy(out,s->final,sizeof(s->final)); return UA_OK; }
    struct ua_report r; int rc=ua_snapshot(s->slot,&r); if (rc) return rc;
    int64_t words[SB_WORDS]={r.attempted,r.submitted,r.not_submitted,r.callback_seen,r.quiescent,r.count_known,r.faulted,
        r.status,r.actual_length,r.submit_rc,r.cancel_rc,r.event_rc,r.first_backend_error,r.last_backend_error,
        r.logical_length,r.usb_capacity,r.confirmed_count,r.callback_count,r.pump_calls,r.cancel_attempted,
        0,s->last_rc,s->read,s->hold};
    memcpy(out,words,sizeof words); return UA_OK;
}
int32_t sb_copy(uint64_t id,void *out,uint32_t capacity,uint32_t *copied) {
    struct session *s=lookup(id); if (!s || s->closed || !copied) return UA_ARGUMENT;
    size_t n=0; int rc=ua_copy_diagnostic(s->slot,out,capacity,&n);
    if (!rc) *copied=(uint32_t)n;
    return rc;
}
int32_t sb_close(uint64_t id) {
    struct session *s=lookup(id); if (!s) return UA_STATE;
    if (s->closed) return UA_OK;
    int rc=sb_snapshot(id,s->final,SB_WORDS); if (rc) return rc;
    rc=ua_destroy(&s->slot); if (rc) return rc;
    free(s->source); s->source=NULL; s->closed=1; s->final[20]=1;
    return UA_OK;
}
int32_t sb_forget(uint64_t id) {
    uint64_t tag=controller(0);
    pthread_mutex_lock(&mutex); struct session **p=&registry;
    while (*p && (*p)->id!=id) p=&(*p)->next;
    if (!*p) { pthread_mutex_unlock(&mutex); return UA_OK; }
    struct session *s=*p;
    if (!tag || s->controller!=tag || !s->closed) { pthread_mutex_unlock(&mutex); return UA_STATE; }
    *p=s->next; pthread_mutex_unlock(&mutex); free(s); return UA_OK;
}
uint32_t sb_registry_count(void) {
    pthread_mutex_lock(&mutex); uint32_t n=0; for (struct session *s=registry;s;s=s->next) ++n;
    pthread_mutex_unlock(&mutex); return n;
}
