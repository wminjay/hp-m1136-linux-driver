#ifndef M1136_USB_ASYNC_H
#define M1136_USB_ASYNC_H
/* Independent bulk-transfer lifecycle. Compiled against libusb's public header.
 * NO live binding, initialization, device open/claim/close, or event thread.
 * Injected operations must obey libusb 1.0.26/Linux semantics and exclusively
 * dispatch this private context on the creating thread. Parents stay borrowed
 * until destroy succeeds. A profile declaration is NOT hardware authorization.
 */
#include <libusb.h>
#include <stdint.h>
#include <stddef.h>
enum ua_error { UA_OK,UA_ARGUMENT,UA_STATE,UA_BUSY,UA_CLOCK,UA_DEADLINE,UA_NATIVE,UA_MEMORY,UA_CONTRACT,UA_UNSUPPORTED };
enum ua_profile { UA_LINUX_USBFS_CONTRACT=1,UA_DARWIN_CONTRACT=2 };
struct ua_ops {
    struct libusb_transfer *(*allocate)(void *);
    void (*release)(void *,struct libusb_transfer *);
    int (*submit)(void *,struct libusb_transfer *);
    int (*cancel)(void *,struct libusb_transfer *);
    int (*events)(void *,libusb_context *,struct timeval *,int *);
    uint64_t (*now_ms)(void *);
};
struct ua_slot;
struct ua_report {
    int attempted,submitted,not_submitted,callback_seen,quiescent,count_known,faulted;
    int status,actual_length,submit_rc,cancel_rc,event_rc,first_backend_error,last_backend_error;
    unsigned logical_length,usb_capacity,confirmed_count,callback_count,pump_calls,cancel_attempted;
};
/* READ endpoint is 0x85, WRITE is 0x05. packet_size must be supplied from
 * separately validated descriptors; no defaults. Only IN is packet-rounded. */
int ua_create(struct ua_slot **,const struct ua_ops *,void *user,enum ua_profile,
              libusb_context *,libusb_device_handle *,int read_direction,
              unsigned logical_length,unsigned packet_size,const unsigned char *write_data);
int ua_submit(struct ua_slot *,uint64_t deadline_ms); /* One attempt; never retries. */
int ua_pump(struct ua_slot *,uint64_t deadline_ms);   /* One event call, no autonomous loop. */
int ua_cancel(struct ua_slot *,uint64_t deadline_ms); /* Request only; never a completion. */
int ua_snapshot(struct ua_slot *,struct ua_report *);
int ua_copy_read(struct ua_slot *,unsigned char *,size_t,size_t *);
/* Explicit initialized allocation snapshot, NOT pixel data or actual_length.
 * Useful for overflow/error evidence without disclosing uninitialized heap. */
int ua_copy_diagnostic(struct ua_slot *,unsigned char *,size_t,size_t *);
int ua_destroy(struct ua_slot **); /* Refuses possible I/O/callback use. */
#endif
