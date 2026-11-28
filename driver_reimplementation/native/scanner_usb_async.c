#include "scanner_usb_async.h"
#include <pthread.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

#define UA_MAX 65536u
#define UA_CALL_MS 30000u
struct ua_slot {
    struct ua_ops ops;
    void *user;
    libusb_context *context;
    struct libusb_transfer *transfer;
    unsigned char *buffer;
    pthread_t controller;
    struct ua_report report;
    int read_direction,inside,pumping,completed,bad_callback,completion_safe,has_time;
    uint64_t last_time;
};
static int controller(struct ua_slot *s) { return s && pthread_equal(s->controller,pthread_self()); }
static void backend_error(struct ua_slot *s,int error) {
    if (!error) return;
    if (!s->report.first_backend_error) s->report.first_backend_error=error;
    s->report.last_backend_error=error; s->report.faulted=1;
}
static int clock_sample(struct ua_slot *s,uint64_t *now) {
    uint64_t n=s->ops.now_ms(s->user);
    if (n>INT64_MAX || (s->has_time && n<s->last_time)) { s->report.faulted=1; return UA_CLOCK; }
    s->last_time=n; s->has_time=1; *now=n; return UA_OK;
}
static int budget(struct ua_slot *s,uint64_t deadline,unsigned *ms) {
    if (deadline>INT64_MAX) return UA_ARGUMENT;
    uint64_t now; int error=clock_sample(s,&now);
    if (error) return error;
    if (now>=deadline) { s->report.faulted=1; return UA_DEADLINE; }
    uint64_t remaining=deadline-now;
    *ms=(unsigned)(remaining>UA_CALL_MS?UA_CALL_MS:remaining);
    return UA_OK;
}
static int post_call(struct ua_slot *s,uint64_t deadline,int native_rc) {
    backend_error(s,native_rc);
    uint64_t now; int error=clock_sample(s,&now);
    if (error) return error; /* Preserve valid native error, not overwritten by clock error. */
    if (now>=deadline) { s->report.faulted=1; return UA_DEADLINE; }
    return native_rc?UA_NATIVE:UA_OK;
}
static int admissible_status(int status) {
    return status==LIBUSB_TRANSFER_COMPLETED || status==LIBUSB_TRANSFER_TIMED_OUT || status==LIBUSB_TRANSFER_CANCELLED;
}
static void update_count(struct ua_slot *s) {
    struct ua_report *r=&s->report;
    r->count_known=0; r->confirmed_count=0;
    if (!r->quiescent) return;
    if (r->not_submitted) { r->count_known=1; return; }
    if (r->callback_seen && !s->bad_callback && admissible_status(r->status) &&
        r->actual_length>=0 && (unsigned)r->actual_length<=r->usb_capacity) {
        r->count_known=1; r->confirmed_count=(unsigned)r->actual_length;
    }
}
static void LIBUSB_CALL completed(struct libusb_transfer *transfer) {
    struct ua_slot *s=transfer->user_data;
    /* No cross-thread writes: a foreign event thread cannot establish the
       exclusive-controller completion barrier. A correct provider never does it. */
    if (!controller(s)) return;
    if (!s->pumping || transfer!=s->transfer || s->report.callback_seen) {
        s->bad_callback=1; s->report.faulted=1;
        if (!s->pumping) s->report.quiescent=0;
        return;
    }
    ++s->report.callback_count;
    s->report.status=transfer->status; s->report.actual_length=transfer->actual_length;
    s->report.callback_seen=1;
    s->completed=1; /* libusb checks this under its event lock. NOT permission to free yet. */
    if (transfer->flags || transfer->buffer!=s->buffer || transfer->length!=(int)s->report.usb_capacity) {
        s->bad_callback=1; s->report.faulted=1;
    } else s->completion_safe=1;
    if (s->report.status!=LIBUSB_TRANSFER_COMPLETED) s->report.faulted=1;
}
int ua_create(struct ua_slot **out,const struct ua_ops *ops,void *user,enum ua_profile profile,
              libusb_context *context,libusb_device_handle *handle,int read_direction,
              unsigned length,unsigned packet,const unsigned char *data) {
    if (!out || *out || !ops || !ops->allocate || !ops->release || !ops->submit || !ops->cancel ||
        !ops->events || !ops->now_ms || !context || !handle || (read_direction!=0 && read_direction!=1) ||
        !length || length>UA_MAX || !packet || packet>1024 || (packet&(packet-1)) || (!read_direction && !data)) return UA_ARGUMENT;
    if (profile!=UA_LINUX_USBFS_CONTRACT) return UA_UNSUPPORTED; /* Darwin cancel/timeout can clear endpoint halt. */
    struct ua_slot *s=calloc(1,sizeof(*s));
    if (!s) return UA_MEMORY;
    s->ops=*ops; s->user=user; s->context=context; s->controller=pthread_self(); s->read_direction=read_direction;
    s->report.logical_length=length;
    s->report.usb_capacity=read_direction?((length+packet-1)/packet)*packet:length;
    s->report.status=-1; s->report.actual_length=-1; s->report.quiescent=1;
    s->buffer=calloc(1,s->report.usb_capacity); /* Diagnostics can never leak old uninitialized heap. */
    s->transfer=ops->allocate(user);
    if (!s->buffer || !s->transfer) {
        if (s->transfer) ops->release(user,s->transfer);
        free(s->buffer); free(s); return UA_MEMORY;
    }
    if (!read_direction) memcpy(s->buffer,data,length);
    libusb_fill_bulk_transfer(s->transfer,handle,read_direction?0x85:0x05,s->buffer,(int)s->report.usb_capacity,completed,s,1);
    s->transfer->flags=0; /* No auto-free, short-not-ok, appended ZLP, clear-halt or reset. */
    *out=s; return UA_OK;
}
static int definite_submit_failure(int rc) {
    /* Fresh transfer only. BUSY contradicts our ownership assumptions: do not
       infer not-sent/releasable from it. Linux partial URB admission returns 0. */
    return rc!=LIBUSB_ERROR_BUSY && ((rc<=LIBUSB_ERROR_IO && rc>=LIBUSB_ERROR_NOT_SUPPORTED) || rc==LIBUSB_ERROR_OTHER);
}
int ua_submit(struct ua_slot *s,uint64_t deadline) {
    if (!controller(s)) return UA_ARGUMENT;
    if (s->inside) return UA_BUSY;
    if (s->report.attempted || s->report.faulted) return UA_STATE;
    s->inside=1;
    unsigned ms; int error=budget(s,deadline,&ms);
    if (error) { s->inside=0; return error; }
    s->report.attempted=1; s->report.quiescent=0;
    s->transfer->timeout=ms;
    int rc=s->ops.submit(s->user,s->transfer);
    s->report.submit_rc=rc;
    if (!rc) s->report.submitted=1;
    else if (definite_submit_failure(rc) && !s->bad_callback) {
        s->report.not_submitted=1; s->report.quiescent=1;
    }
    update_count(s);
    error=post_call(s,deadline,rc); s->inside=0; return error;
}
int ua_pump(struct ua_slot *s,uint64_t deadline) {
    if (!controller(s)) return UA_ARGUMENT;
    if (s->inside) return UA_BUSY;
    if (!s->report.attempted || s->report.quiescent) return UA_STATE;
    if (s->report.callback_seen && !s->completion_safe) return UA_CONTRACT;
    s->inside=1;
    unsigned ms; int error=budget(s,deadline,&ms);
    if (error) { s->inside=0; return error; }
    struct timeval tv={(long)(ms/1000),(long)(ms%1000)*1000};
    if (s->report.pump_calls<UINT_MAX) ++s->report.pump_calls;
    s->pumping=1;
    int rc=s->ops.events(s->user,s->context,&tv,&s->completed);
    s->pumping=0; s->report.event_rc=rc;
    /* Exclusive event ownership is mandatory. Returning from this dispatch
       means our callback has returned; no worker-join proxy is used here. */
    if (s->report.callback_seen && s->completion_safe) {
        s->report.quiescent=1;
        update_count(s);
        if (!s->report.count_known || (!s->read_direction && s->report.confirmed_count!=s->report.logical_length)) s->report.faulted=1;
    }
    error=post_call(s,deadline,rc); s->inside=0;
    return error?error:s->bad_callback?UA_CONTRACT:UA_OK;
}
int ua_cancel(struct ua_slot *s,uint64_t deadline) {
    if (!controller(s)) return UA_ARGUMENT;
    if (s->inside) return UA_BUSY;
    if (!s->report.attempted || s->report.quiescent || s->report.callback_seen || s->report.cancel_attempted) return UA_STATE;
    s->inside=1;
    unsigned ms; int error=budget(s,deadline,&ms); (void)ms;
    if (error) { s->inside=0; return error; }
    s->report.cancel_attempted=1; s->report.faulted=1;
    int rc=s->ops.cancel(s->user,s->transfer); s->report.cancel_rc=rc;
    error=post_call(s,deadline,rc); s->inside=0; return error;
}
int ua_snapshot(struct ua_slot *s,struct ua_report *out) {
    if (!controller(s) || !out) return UA_ARGUMENT;
    *out=s->report; return UA_OK;
}
int ua_copy_read(struct ua_slot *s,unsigned char *out,size_t capacity,size_t *copied) {
    if (!controller(s) || !out || !copied || !s->read_direction) return UA_ARGUMENT;
    if (s->inside || !s->report.quiescent) return UA_BUSY;
    if (!s->report.callback_seen || !s->report.count_known) return UA_STATE;
    if (capacity<s->report.confirmed_count) return UA_ARGUMENT;
    memcpy(out,s->buffer,s->report.confirmed_count); *copied=s->report.confirmed_count; return UA_OK;
}
int ua_copy_diagnostic(struct ua_slot *s,unsigned char *out,size_t capacity,size_t *copied) {
    if (!controller(s) || !out || !copied || capacity<s->report.usb_capacity) return UA_ARGUMENT;
    if (s->inside || !s->report.quiescent) return UA_BUSY;
    memcpy(out,s->buffer,s->report.usb_capacity); *copied=s->report.usb_capacity; return UA_OK;
}
int ua_destroy(struct ua_slot **slot) {
    if (!slot || !controller(*slot)) return UA_ARGUMENT;
    struct ua_slot *s=*slot;
    if (s->inside || !s->report.quiescent) return UA_BUSY;
    s->inside=1; s->ops.release(s->user,s->transfer);
    free(s->buffer); free(s); *slot=NULL; return UA_OK;
}
