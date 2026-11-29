/* SPDX-License-Identifier: GPL-2.0-or-later
 * Synchronous fixed-device binding for PRINT/EWS/SCAN. libusb supplies mechanisms only.
 * No HPLIP/plugin linkage, scanner defaults, protocol resets or implicit sends.
 */
#define _POSIX_C_SOURCE 200809L
#include "device_usb_linux.h"
#include <libusb.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct du_profile {
    unsigned interface_number, device_class, subclass, protocol, endpoint_count;
    unsigned char out, in;
};
static const struct du_profile profiles[3]={
    {0,7,1,2,2,0x01,0x81}, {1,255,2,16,3,0x02,0x82}, {2,255,255,255,2,0x05,0x85}
};
struct du_session {
    const struct du_profile *profile;
    libusb_context *context;
    libusb_device_handle *handle;
    int usable, closed, detached_usblp;
    struct du_report report;
};

const char *du_result_name(int n) {
    static const char *names[]={"ok","argument","platform","version","identity",
        "descriptor","native","short_write","invalid_count","state","cleanup"};
    return n>=0 && n<(int)(sizeof(names)/sizeof(names[0])) ? names[n] : "unknown";
}
static int report(struct du_session *s, struct du_report *out, int result) {
    s->report.result=result;
    if (out) *out=s->report;
    return result;
}
static int location(libusb_device *d, unsigned address) {
    unsigned char ports[8];
    int n=libusb_get_port_numbers(d,ports,sizeof(ports));
    return libusb_get_bus_number(d)==1 && libusb_get_device_address(d)==address &&
        n==2 && ports[0]==1 && ports[1]==3;
}
static int descriptor(const struct libusb_config_descriptor *c,const struct du_profile *p) {
    int found=0;
    if (!c || c->bConfigurationValue!=1 || c->bNumInterfaces!=3 || !c->interface) return 0;
    for (unsigned i=0;i<3;i++) {
        const struct libusb_interface *f=&c->interface[i];
        if (f->num_altsetting<1 || !f->altsetting) return 0;
        for (int j=0;j<f->num_altsetting;j++) {
            const struct libusb_interface_descriptor *a=&f->altsetting[j];
            if (a->bInterfaceNumber!=p->interface_number) continue;
            if (++found!=1 || f->num_altsetting!=1 || a->bAlternateSetting!=0 ||
                a->bInterfaceClass!=p->device_class || a->bInterfaceSubClass!=p->subclass || a->bInterfaceProtocol!=p->protocol ||
                a->bNumEndpoints!=p->endpoint_count || !a->endpoint) return 0;
            int in=0,out=0,interrupt=0;
            for (unsigned k=0;k<p->endpoint_count;k++) {
                const struct libusb_endpoint_descriptor *e=&a->endpoint[k];
                if (e->bEndpointAddress==p->out || e->bEndpointAddress==p->in) {
                    if (e->bmAttributes!=LIBUSB_TRANSFER_TYPE_BULK || e->wMaxPacketSize!=512 || e->bInterval!=0) return 0;
                    if (e->bEndpointAddress==p->out) out++; else in++;
                } else if (p->interface_number==1 && e->bEndpointAddress==0x83 &&
                           e->bmAttributes==LIBUSB_TRANSFER_TYPE_INTERRUPT && e->wMaxPacketSize==8 && e->bInterval==12) interrupt++;
                else return 0;
            }
            if (in!=1 || out!=1 || interrupt!=(p->interface_number==1)) return 0;
        }
    }
    return found==1;
}
static int serial(struct du_session *s, unsigned index) {
    static const char expected[]="000000000QHDAGR6PR1a";
    unsigned char data[254];
    int n=libusb_control_transfer(s->handle,0x80,LIBUSB_REQUEST_GET_DESCRIPTOR,
        LIBUSB_DT_STRING<<8,0,data,sizeof(data),5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) return DU_NATIVE;
    if (n<4 || n>(int)sizeof(data) || (n&1) || data[0]!=n || data[1]!=LIBUSB_DT_STRING) return DU_IDENTITY;
    unsigned language=data[2]|((unsigned)data[3]<<8);
    if (!language) return DU_IDENTITY;
    n=libusb_control_transfer(s->handle,0x80,LIBUSB_REQUEST_GET_DESCRIPTOR,
        (uint16_t)((LIBUSB_DT_STRING<<8)|index),(uint16_t)language,data,sizeof(data),5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) return DU_NATIVE;
    if (n!=2+2*(int)strlen(expected) || data[0]!=n || data[1]!=LIBUSB_DT_STRING) return DU_IDENTITY;
    for (size_t i=0;i<strlen(expected);i++)
        if (data[2+2*i]!=(unsigned char)expected[i] || data[3+2*i]) return DU_IDENTITY;
    return DU_OK;
}

#ifdef DU_OFFLINE_TEST
int usblp_bound(void);
#else
static int usblp_bound(void) {
    static const char suffix[]="/usblp";
    char target[256];
    ssize_t length=readlink("/sys/bus/usb/devices/1-1.3:1.0/driver",target,sizeof(target));
    size_t size=sizeof(suffix)-1;
    return length>=(ssize_t)size && length<(ssize_t)sizeof(target) &&
        !memcmp(target+(size_t)length-size,suffix,size);
}
#endif

int du_close(struct du_session *s, struct du_report *out) {
    if (!s || s->closed) return DU_STATE;
    int result=DU_OK;
    s->usable=0;
    if (s->report.claimed) {
        s->report.release_attempted=1;
        s->report.release_rc=libusb_release_interface(s->handle,(int)s->profile->interface_number);
        s->report.release_returned=1;
        if (s->report.release_rc) result=DU_CLEANUP;
    }
    if (s->detached_usblp && result==DU_OK) {
        int restored=libusb_attach_kernel_driver(s->handle,0);
        if (restored || !usblp_bound()) {
            s->report.native_rc=restored ? restored : LIBUSB_ERROR_NOT_FOUND;
            result=DU_CLEANUP;
        }
    }
    if (s->handle) {
        libusb_close(s->handle);s->handle=NULL;s->report.close_returned=1;
    }
    if (s->context) {
        libusb_exit(s->context);s->context=NULL;s->report.exit_returned=1;
    }
    s->closed=1;
    return report(s,out,result);
}
int du_dispose(struct du_session **p) {
    if (!p || !*p || !(*p)->closed || (*p)->context || (*p)->handle) return DU_STATE;
    free(*p);*p=NULL;return DU_OK;
}
static int open_session(unsigned address, unsigned channel, struct du_session **out, struct du_report *r,
                        int cups_print) {
    libusb_device **devices=NULL,*selected=NULL;
    struct libusb_config_descriptor *config=NULL;
    struct libusb_device_descriptor dd;
    int error=DU_OK,n,configuration;
    unsigned char alt=255;
    if (!out || *out || !r || address<1 || address>127 || channel>DU_SCAN ||
            (cups_print && channel!=DU_PRINT)) return DU_ARGUMENT;
    *out=NULL;memset(r,0,sizeof(*r));r->raw_count=-1;
#if !defined(__linux__) && !defined(DU_OFFLINE_TEST)
    r->result=DU_PLATFORM;return DU_PLATFORM;
#endif
    const struct libusb_version *version=libusb_get_version();
    if (!version || version->major!=1 || version->minor!=0 || version->micro!=26) {
        r->result=DU_VERSION;return DU_VERSION;
    }
    struct du_session *s=calloc(1,sizeof(*s));
    if (!s) {r->result=DU_NATIVE;return DU_NATIVE;}
    s->report.raw_count=-1;s->profile=&profiles[channel];*out=s;
    n=libusb_init(&s->context);s->report.native_rc=n;
    if (n || !s->context) {error=DU_NATIVE;goto finish;}
    ssize_t count=libusb_get_device_list(s->context,&devices);
    if (count<0) {s->report.native_rc=(int)count;error=DU_NATIVE;goto finish;}
    if (!devices || count>4096) {error=DU_IDENTITY;goto finish;}
    for (ssize_t i=0;i<count;i++) {
        if (!devices[i]) {error=DU_IDENTITY;goto finish;}
        if (location(devices[i],address)) {
            if (selected) {error=DU_IDENTITY;goto finish;}
            selected=devices[i];
        }
    }
    if (!selected) {error=DU_IDENTITY;goto finish;}
    n=libusb_get_device_descriptor(selected,&dd);s->report.native_rc=n;
    if (n) {error=DU_NATIVE;goto finish;}
    if (dd.idVendor!=0x03f0 || dd.idProduct!=0x042a || !dd.iSerialNumber || dd.bNumConfigurations!=1) {
        error=DU_IDENTITY;goto finish;
    }
    n=libusb_get_active_config_descriptor(selected,&config);s->report.native_rc=n;
    if (n) {error=DU_NATIVE;goto finish;}
    if (!descriptor(config,s->profile)) {error=DU_DESCRIPTOR;goto finish;}
    n=libusb_open(selected,&s->handle);s->report.native_rc=n;
    if (n || !s->handle) {error=DU_NATIVE;goto finish;}
    n=libusb_set_auto_detach_kernel_driver(s->handle,0);s->report.native_rc=n;
    if (n) {error=DU_NATIVE;goto finish;}
    error=serial(s,dd.iSerialNumber);if (error) goto finish;
    n=libusb_kernel_driver_active(s->handle,(int)s->profile->interface_number);s->report.native_rc=n;
    if (n!=0) {
        if (n!=1 || !cups_print || !usblp_bound()) {error=DU_NATIVE;goto finish;}
        n=libusb_detach_kernel_driver(s->handle,0);s->report.native_rc=n;
        if (n) {error=DU_NATIVE;goto finish;}
        s->detached_usblp=1;
    }
    s->report.claim_attempted=1;
    n=libusb_claim_interface(s->handle,(int)s->profile->interface_number);s->report.native_rc=n;
    if (n) {error=DU_NATIVE;goto finish;}
    s->report.claimed=1;
    n=libusb_get_configuration(s->handle,&configuration);s->report.native_rc=n;
    if (n) {error=DU_NATIVE;goto finish;}
    if (configuration!=1) {error=DU_IDENTITY;goto finish;}
    n=libusb_control_transfer(s->handle,0x81,LIBUSB_REQUEST_GET_INTERFACE,0,(uint16_t)s->profile->interface_number,&alt,1,5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) {error=DU_NATIVE;goto finish;}
    if (n!=1 || alt!=0 || !location(selected,address)) {error=DU_DESCRIPTOR;goto finish;}
    s->usable=1;
finish:
    if (config) libusb_free_config_descriptor(config);
    if (devices) libusb_free_device_list(devices,1);
    if (error) {
        int cleaned=du_close(s,NULL);
        if (s->detached_usblp && cleaned!=DU_OK) error=cleaned;
    }
    return report(s,r,error);
}

int du_open(unsigned address,unsigned channel,struct du_session **out,struct du_report *r) {
    return open_session(address,channel,out,r,0);
}

int du_open_cups(unsigned address,unsigned channel,struct du_session **out,struct du_report *r) {
    return open_session(address,channel,out,r,1);
}

static int transfer(struct du_session *s,unsigned char endpoint,unsigned char *data,size_t length,
                    unsigned timeout,struct du_report *r) {
    if (!s || !r || !data || !length || length>65536 || !timeout || timeout>30000 ||
        (s && endpoint==s->profile->in && length%512)) {
        if (r) {
            if (s) *r=s->report; else memset(r,0,sizeof(*r));
            r->result=DU_ARGUMENT;r->raw_count=-1;r->count_known=0;
        }
        return DU_ARGUMENT;
    }
    s->report.raw_count=-1;s->report.count_known=0;
    if (!s->usable || s->closed) return report(s,r,DU_STATE);
    int count=-1,n=libusb_bulk_transfer(s->handle,endpoint,data,(int)length,&count,timeout);
    s->report.native_rc=n;s->report.raw_count=count;
    if ((n==0 || n==LIBUSB_ERROR_TIMEOUT) && count>=0 && (size_t)count<=length) s->report.count_known=1;
    int error=n?DU_NATIVE:!s->report.count_known?DU_INVALID_COUNT:
        endpoint==s->profile->out && (size_t)count!=length?DU_SHORT_WRITE:DU_OK;
    if (error) s->usable=0;
    return report(s,r,error);
}
int du_read(struct du_session *s,unsigned char *data,size_t length,unsigned timeout,struct du_report *r) {
    return transfer(s,s?s->profile->in:0,data,length,timeout,r);
}
int du_write(struct du_session *s,const unsigned char *data,size_t length,unsigned timeout,struct du_report *r) {
    return transfer(s,s?s->profile->out:0,(unsigned char *)data,length,timeout,r);
}
