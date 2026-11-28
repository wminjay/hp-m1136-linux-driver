#include "scanner_usb_async.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
/* Function-table simulation. No libusb implementation is linked or initialized. */
struct fake {
    struct ua_slot *slot;
    struct libusb_transfer *transfer;
    uint64_t time;
    int submit_rc,cancel_rc,event_rc,status,actual,complete,fail_alloc,probe,foreign,duplicate,bad_flags;
    int inflight,allocations,frees,submits,cancels,events,advance,reverse;
};
static struct libusb_transfer *allocate(void *user) {
    struct fake *f=user;
    if (f->fail_alloc) return NULL;
    ++f->allocations; return calloc(1,sizeof(struct libusb_transfer));
}
static void release(void *user,struct libusb_transfer *t) {
    struct fake *f=user; assert(!f->inflight); ++f->frees; free(t);
}
static int submit(void *user,struct libusb_transfer *t) {
    struct fake *f=user; ++f->submits; f->transfer=t;
    assert(t->flags==0 && t->timeout>0 && t->timeout<=30000);
    f->inflight=f->submit_rc==0 || f->submit_rc==LIBUSB_ERROR_BUSY || f->submit_rc==123;
    return f->submit_rc;
}
static int cancel(void *user,struct libusb_transfer *t) {
    struct fake *f=user; assert(t==f->transfer); ++f->cancels; return f->cancel_rc;
}
static int events(void *user,libusb_context *ctx,struct timeval *tv,int *done) {
    struct fake *f=user; assert(ctx==(libusb_context *)f && !*done);
    assert(tv->tv_sec*1000+tv->tv_usec/1000>0 && tv->tv_sec*1000+tv->tv_usec/1000<=30000);
    ++f->events;
    struct libusb_transfer *t=f->transfer;
    if (f->foreign) {
        struct libusb_transfer wrong=*t; wrong.callback(&wrong); f->foreign=0;
    }
    if (f->complete) {
        assert(f->inflight); f->inflight=0;
        t->status=(enum libusb_transfer_status)f->status; t->actual_length=f->actual;
        if (t->endpoint==0x85 && f->actual>0) memset(t->buffer,0xa5,(unsigned)f->actual<(unsigned)t->length?(unsigned)f->actual:(unsigned)t->length);
        if (f->bad_flags) t->flags=LIBUSB_TRANSFER_FREE_TRANSFER;
        t->callback(t); assert(*done);
        if (f->duplicate) t->callback(t);
        if (f->probe) {
            struct ua_report r; unsigned char bytes[65536]; size_t copied=999;
            assert(ua_snapshot(f->slot,&r)==UA_OK && r.callback_seen && !r.quiescent && !r.count_known);
            assert(ua_copy_read(f->slot,bytes,sizeof bytes,&copied)==UA_BUSY && copied==999);
            assert(ua_copy_diagnostic(f->slot,bytes,sizeof bytes,&copied)==UA_BUSY);
            assert(ua_destroy(&f->slot)==UA_BUSY);
            assert(ua_submit(f->slot,100)==UA_BUSY && ua_pump(f->slot,100)==UA_BUSY && ua_cancel(f->slot,100)==UA_BUSY);
        }
        if (f->bad_flags) { release(f,t); f->transfer=NULL; } /* Simulate unexpected auto-free after callback. */
    }
    f->time=f->reverse?0:f->time+(unsigned)f->advance;
    return f->event_rc;
}
static uint64_t now(void *user) { return ((struct fake *)user)->time; }
static const struct ua_ops ops={allocate,release,submit,cancel,events,now};
static void create(struct fake *f,int read,unsigned length,unsigned packet) {
    unsigned char bytes[65536]; memset(bytes,0x42,sizeof bytes);
    assert(ua_create(&f->slot,&ops,f,UA_LINUX_USBFS_CONTRACT,(libusb_context *)f,(libusb_device_handle *)f,read,length,packet,read?NULL:bytes)==UA_OK);
}
static struct ua_report report(struct fake *f) { struct ua_report r; assert(ua_snapshot(f->slot,&r)==UA_OK); return r; }
static void destroy(struct fake *f) { assert(ua_destroy(&f->slot)==UA_OK && !f->slot && f->frees==f->allocations); }
static void finish(struct fake *f) {
    f->complete=1; f->event_rc=0; f->advance=0; f->reverse=0;
    assert(ua_pump(f->slot,10000)==UA_OK); assert(report(f).quiescent); destroy(f);
}
static void test_rounding_and_unwind(void) {
    struct fake f={.probe=1,.complete=1,.actual=164}; create(&f,1,32,512);
    assert(ua_submit(f.slot,50)==UA_OK && f.transfer->length==512 && f.transfer->endpoint==0x85);
    assert(ua_destroy(&f.slot)==UA_BUSY && ua_submit(f.slot,50)==UA_STATE);
    assert(ua_pump(f.slot,50)==UA_OK);
    struct ua_report r=report(&f); assert(r.quiescent && r.count_known && r.confirmed_count==164 && !r.faulted);
    unsigned char bytes[512]; size_t n=0; assert(ua_copy_read(f.slot,bytes,sizeof bytes,&n)==UA_OK && n==164 && bytes[163]==0xa5);
    assert(ua_copy_diagnostic(f.slot,bytes,sizeof bytes,&n)==UA_OK && n==512 && bytes[164]==0);
    assert(ua_pump(f.slot,50)==UA_STATE && ua_cancel(f.slot,50)==UA_STATE); destroy(&f);
}
static void test_cancel_pending(void) {
    struct fake f={.actual=7,.status=LIBUSB_TRANSFER_CANCELLED}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_cancel(f.slot,50)==UA_OK && !report(&f).quiescent && f.cancels==1);
    assert(ua_cancel(f.slot,50)==UA_STATE && ua_destroy(&f.slot)==UA_BUSY);
    assert(ua_pump(f.slot,50)==UA_OK && !report(&f).quiescent); finish(&f);
}
static void test_cancel_not_found(void) {
    struct fake f={.cancel_rc=LIBUSB_ERROR_NOT_FOUND,.actual=3}; create(&f,0,3,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_cancel(f.slot,50)==UA_NATIVE && !report(&f).quiescent && !report(&f).count_known);
    f.complete=1; assert(ua_pump(f.slot,50)==UA_OK);
    struct ua_report r=report(&f); assert(r.count_known && r.confirmed_count==3 && r.status==LIBUSB_TRANSFER_COMPLETED && r.faulted && r.first_backend_error==LIBUSB_ERROR_NOT_FOUND); destroy(&f);
}
static void test_submit_failures(void) {
    for (int rc=LIBUSB_ERROR_IO;rc>=LIBUSB_ERROR_NOT_SUPPORTED;--rc) {
        if (rc==LIBUSB_ERROR_BUSY) continue;
        struct fake f={.submit_rc=rc}; create(&f,0,3,512);
        assert(ua_submit(f.slot,50)==UA_NATIVE);
        struct ua_report r=report(&f); assert(r.not_submitted && r.quiescent && r.count_known && r.confirmed_count==0 && !r.callback_seen);
        assert(ua_submit(f.slot,50)==UA_STATE && ua_pump(f.slot,50)==UA_STATE && f.submits==1); destroy(&f);
    }
}
static void test_uncertain_submit(void) {
    int codes[]={LIBUSB_ERROR_BUSY,123};
    for (unsigned i=0;i<2;++i) {
        struct fake f={.submit_rc=codes[i],.actual=2}; create(&f,0,3,512);
        assert(ua_submit(f.slot,50)==UA_NATIVE && !report(&f).quiescent && !report(&f).count_known);
        assert(ua_destroy(&f.slot)==UA_BUSY); finish(&f);
    }
}
static void test_status_count_matrix(void) {
    int counts[]={-1,0,7,512,513};
    for (int status=0;status<=7;++status) for (unsigned i=0;i<5;++i) {
        struct fake f={.status=status,.actual=counts[i],.complete=1}; create(&f,1,32,512);
        assert(ua_submit(f.slot,50)==UA_OK && ua_pump(f.slot,50)==UA_OK);
        struct ua_report r=report(&f);
        int known=(status==0 || status==2 || status==3) && counts[i]>=0 && counts[i]<=512;
        assert(r.quiescent && r.count_known==known && r.actual_length==counts[i] && r.status==status);
        unsigned char data[512]; size_t n=999;
        assert(ua_copy_read(f.slot,data,sizeof data,&n)==(known?UA_OK:UA_STATE));
        if (known) assert(n==(unsigned)counts[i]); else assert(n==999 && r.faulted);
        assert(ua_copy_diagnostic(f.slot,data,sizeof data,&n)==UA_OK && n==512); destroy(&f);
    }
}
static void test_write_no_padding_or_replay(void) {
    struct fake f={.actual=2,.complete=1}; create(&f,0,3,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(f.transfer->length==3 && f.transfer->endpoint==5 && f.transfer->buffer[2]==0x42);
    assert(ua_pump(f.slot,50)==UA_OK && report(&f).faulted && report(&f).confirmed_count==2);
    assert(ua_submit(f.slot,50)==UA_STATE && f.submits==1); destroy(&f);
}
static void test_event_error_then_final(void) {
    struct fake f={.event_rc=LIBUSB_ERROR_IO,.actual=10}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_pump(f.slot,50)==UA_NATIVE && !report(&f).quiescent && ua_destroy(&f.slot)==UA_BUSY);
    f.event_rc=0; f.complete=1; assert(ua_pump(f.slot,50)==UA_OK);
    assert(report(&f).faulted && report(&f).count_known && report(&f).first_backend_error==LIBUSB_ERROR_IO); destroy(&f);
}
static void test_late_completion_fact(void) {
    struct fake f={.complete=1,.actual=32,.advance=50}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_pump(f.slot,50)==UA_DEADLINE && report(&f).quiescent && report(&f).count_known && report(&f).faulted); destroy(&f);
}
static void test_clock_does_not_hide_error(void) {
    struct fake f={.time=5,.complete=1,.actual=12,.event_rc=LIBUSB_ERROR_IO,.reverse=1}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_pump(f.slot,50)==UA_CLOCK);
    assert(report(&f).quiescent && report(&f).count_known && report(&f).first_backend_error==LIBUSB_ERROR_IO); destroy(&f);
}
static void test_predeadline(void) {
    struct fake f={.time=50}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_DEADLINE && f.submits==0);
    assert(report(&f).quiescent && !report(&f).count_known); destroy(&f);
}
static void test_recovery_deadline_no_timeout_refresh(void) {
    struct fake f={.actual=4}; create(&f,1,32,512); assert(ua_submit(f.slot,10)==UA_OK);
    f.time=10; assert(ua_pump(f.slot,10)==UA_DEADLINE && f.events==0 && !report(&f).quiescent);
    assert(ua_cancel(f.slot,10)==UA_DEADLINE && !f.cancels);
    f.complete=1; assert(ua_pump(f.slot,20)==UA_OK && f.transfer->timeout==10 && report(&f).faulted); destroy(&f);
}
static void test_foreign_then_real_callback(void) {
    struct fake f={.foreign=1,.actual=4}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_pump(f.slot,50)==UA_CONTRACT && !report(&f).quiescent && ua_destroy(&f.slot)==UA_BUSY);
    f.complete=1; assert(ua_pump(f.slot,50)==UA_CONTRACT && report(&f).quiescent && !report(&f).count_known); destroy(&f);
}
static void test_duplicate_callback(void) {
    struct fake f={.complete=1,.duplicate=1,.actual=4}; create(&f,1,32,512); assert(ua_submit(f.slot,50)==UA_OK);
    assert(ua_pump(f.slot,50)==UA_CONTRACT && report(&f).quiescent && !report(&f).count_known); destroy(&f);
}
static void *foreign_controller(void *user) {
    struct fake *f=user; struct ua_report r;
    assert(ua_snapshot(f->slot,&r)==UA_ARGUMENT && ua_submit(f->slot,50)==UA_ARGUMENT && ua_pump(f->slot,50)==UA_ARGUMENT && ua_cancel(f->slot,50)==UA_ARGUMENT);
    struct ua_slot *copy=f->slot; assert(ua_destroy(&copy)==UA_ARGUMENT && copy==f->slot); return NULL;
}
static void test_controller_affinity(void) {
    struct fake f={0}; create(&f,1,32,512); pthread_t thread; assert(pthread_create(&thread,NULL,foreign_controller,&f)==0); assert(pthread_join(thread,NULL)==0); destroy(&f);
}
static void test_profile_and_arguments(void) {
    struct fake f={0};
    assert(ua_create(&f.slot,&ops,&f,UA_DARWIN_CONTRACT,(libusb_context *)&f,(libusb_device_handle *)&f,1,32,512,NULL)==UA_UNSUPPORTED && !f.allocations);
    assert(ua_create(&f.slot,&ops,&f,UA_LINUX_USBFS_CONTRACT,NULL,(libusb_device_handle *)&f,1,32,512,NULL)==UA_ARGUMENT);
    assert(ua_create(&f.slot,&ops,&f,UA_LINUX_USBFS_CONTRACT,(libusb_context *)&f,(libusb_device_handle *)&f,1,32,511,NULL)==UA_ARGUMENT);
    f.fail_alloc=1;
    assert(ua_create(&f.slot,&ops,&f,UA_LINUX_USBFS_CONTRACT,(libusb_context *)&f,(libusb_device_handle *)&f,1,32,512,NULL)==UA_MEMORY && !f.slot);
}
static void test_size_boundaries(void) {
    unsigned sizes[]={1,32,511,512,513,65535,65536};
    for (unsigned i=0;i<sizeof sizes/sizeof *sizes;++i) {
        struct fake f={0}; create(&f,1,sizes[i],512);
        assert(report(&f).usb_capacity==((sizes[i]+511)/512)*512 && report(&f).usb_capacity<=65536); destroy(&f);
    }
}
static void test_pending_is_retained(void) {
    struct fake f={.actual=0}; create(&f,1,32,512); assert(ua_submit(f.slot,100000)==UA_OK && f.transfer->timeout==30000);
    for (unsigned i=0;i<20;++i) assert(ua_pump(f.slot,50)==UA_OK && !report(&f).quiescent && ua_destroy(&f.slot)==UA_BUSY);
    assert(f.submits==1 && f.frees==0); finish(&f); /* Explicit fixture completion, not automatic production recovery. */
}
/* Deliberately retained anomaly fixture, reachable until process exit. This is
   NOT a production cleanup path or a claim that all allocations return to zero. */
static struct fake quarantined;
static void test_unexpected_autofree_no_followup_calls(void) {
    struct fake *f=&quarantined; f->bad_flags=1; f->complete=1; f->actual=32;
    create(f,1,32,512); assert(ua_submit(f->slot,50)==UA_OK);
    assert(ua_pump(f->slot,50)==UA_CONTRACT && report(f).callback_seen && !report(f).quiescent);
    assert(!f->transfer && f->frees==1);
    assert(ua_cancel(f->slot,50)==UA_STATE && f->cancels==0);
    assert(ua_pump(f->slot,50)==UA_CONTRACT && f->events==1);
    assert(ua_destroy(&f->slot)==UA_BUSY);
    unsigned char bytes[512]; size_t copied=999;
    assert(ua_copy_diagnostic(f->slot,bytes,sizeof bytes,&copied)==UA_BUSY && copied==999);
}
static void test_stress(void) {
    for (unsigned i=0;i<200;++i) {
        struct fake f={.actual=1,.complete=1}; create(&f,1,1,512); assert(ua_submit(f.slot,50)==UA_OK && ua_pump(f.slot,50)==UA_OK); destroy(&f);
    }
}
int main(void) {
    test_rounding_and_unwind(); test_cancel_pending(); test_cancel_not_found(); test_submit_failures(); test_uncertain_submit(); test_status_count_matrix();
    test_write_no_padding_or_replay(); test_event_error_then_final(); test_late_completion_fact(); test_clock_does_not_hide_error(); test_predeadline();
    test_recovery_deadline_no_timeout_refresh(); test_foreign_then_real_callback(); test_duplicate_callback(); test_controller_affinity();
    test_profile_and_arguments(); test_size_boundaries(); test_pending_is_retained(); test_stress(); test_unexpected_autofree_no_followup_calls();
    puts("20 native async scenarios passed; 40 status/count combinations; 200 serial transfers; simulated libusb functions only"); return 0;
}
