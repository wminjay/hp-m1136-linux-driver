/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent synchronous SCAN binding. libusb supplies USB mechanisms only.
 * No HPLIP/plugin linkage, scanner defaults, protocol resets or implicit sends.
 */
#include "scanner_usb_linux.h"
#include <libusb.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

struct su_session {
    libusb_context *context;
    libusb_device_handle *handle;
    int usable, closed;
    struct su_report report;
};

const char *su_result_name(int n) {
    static const char *names[]={"ok","argument","platform","version","identity",
        "descriptor","native","short_write","invalid_count","state","cleanup"};
    return n>=0 && n<(int)(sizeof(names)/sizeof(names[0])) ? names[n] : "unknown";
}
static int report(struct su_session *s, struct su_report *out, int result) {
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
static int descriptor(const struct libusb_config_descriptor *c) {
    int found=0;
    if (!c || c->bConfigurationValue!=1 || c->bNumInterfaces!=3 || !c->interface) return 0;
    for (unsigned i=0;i<3;i++) {
        const struct libusb_interface *f=&c->interface[i];
        if (f->num_altsetting<1 || !f->altsetting) return 0;
        for (int j=0;j<f->num_altsetting;j++) {
            const struct libusb_interface_descriptor *a=&f->altsetting[j];
            if (a->bInterfaceNumber!=2) continue;
            if (++found!=1 || f->num_altsetting!=1 || a->bAlternateSetting!=0 ||
                a->bInterfaceClass!=255 || a->bInterfaceSubClass!=255 || a->bInterfaceProtocol!=255 ||
                a->bNumEndpoints!=2 || !a->endpoint) return 0;
            int in=0,out=0;
            for (unsigned k=0;k<2;k++) {
                const struct libusb_endpoint_descriptor *e=&a->endpoint[k];
                if (e->bmAttributes!=LIBUSB_TRANSFER_TYPE_BULK || e->wMaxPacketSize!=512) return 0;
                if (e->bEndpointAddress==0x05) out++;
                else if (e->bEndpointAddress==0x85) in++;
                else return 0;
            }
            if (in!=1 || out!=1) return 0;
        }
    }
    return found==1;
}
static int serial(struct su_session *s, unsigned index) {
    static const char expected[]="000000000QHDAGR6PR1a";
    unsigned char data[254];
    int n=libusb_control_transfer(s->handle,0x80,LIBUSB_REQUEST_GET_DESCRIPTOR,
        LIBUSB_DT_STRING<<8,0,data,sizeof(data),5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) return SU_NATIVE;
    if (n<4 || n>(int)sizeof(data) || (n&1) || data[0]!=n || data[1]!=LIBUSB_DT_STRING) return SU_IDENTITY;
    unsigned language=data[2]|((unsigned)data[3]<<8);
    if (!language) return SU_IDENTITY;
    n=libusb_control_transfer(s->handle,0x80,LIBUSB_REQUEST_GET_DESCRIPTOR,
        (uint16_t)((LIBUSB_DT_STRING<<8)|index),(uint16_t)language,data,sizeof(data),5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) return SU_NATIVE;
    if (n!=2+2*(int)strlen(expected) || data[0]!=n || data[1]!=LIBUSB_DT_STRING) return SU_IDENTITY;
    for (size_t i=0;i<strlen(expected);i++)
        if (data[2+2*i]!=(unsigned char)expected[i] || data[3+2*i]) return SU_IDENTITY;
    return SU_OK;
}
int su_close(struct su_session *s, struct su_report *out) {
    if (!s || s->closed) return SU_STATE;
    int result=SU_OK;
    s->usable=0;
    if (s->report.claimed) {
        s->report.release_attempted=1;
        s->report.release_rc=libusb_release_interface(s->handle,2);
        s->report.release_returned=1;
        if (s->report.release_rc) result=SU_CLEANUP;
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
int su_dispose(struct su_session **p) {
    if (!p || !*p || !(*p)->closed || (*p)->context || (*p)->handle) return SU_STATE;
    free(*p);*p=NULL;return SU_OK;
}
int su_open(unsigned address, struct su_session **out, struct su_report *r) {
    libusb_device **devices=NULL,*selected=NULL;
    struct libusb_config_descriptor *config=NULL;
    struct libusb_device_descriptor dd;
    int error=SU_OK,n,configuration;
    unsigned char alt=255;
    if (!out || *out || !r || address<1 || address>127) return SU_ARGUMENT;
    *out=NULL;memset(r,0,sizeof(*r));r->raw_count=-1;
#if !defined(__linux__) && !defined(SU_OFFLINE_TEST)
    r->result=SU_PLATFORM;return SU_PLATFORM;
#endif
    const struct libusb_version *version=libusb_get_version();
    if (!version || version->major!=1 || version->minor!=0 || version->micro!=26) {
        r->result=SU_VERSION;return SU_VERSION;
    }
    struct su_session *s=calloc(1,sizeof(*s));
    if (!s) {r->result=SU_NATIVE;return SU_NATIVE;}
    s->report.raw_count=-1;*out=s;
    n=libusb_init(&s->context);s->report.native_rc=n;
    if (n || !s->context) {error=SU_NATIVE;goto finish;}
    ssize_t count=libusb_get_device_list(s->context,&devices);
    if (count<0) {s->report.native_rc=(int)count;error=SU_NATIVE;goto finish;}
    if (!devices || count>4096) {error=SU_IDENTITY;goto finish;}
    for (ssize_t i=0;i<count;i++) {
        if (!devices[i]) {error=SU_IDENTITY;goto finish;}
        if (location(devices[i],address)) {
            if (selected) {error=SU_IDENTITY;goto finish;}
            selected=devices[i];
        }
    }
    if (!selected) {error=SU_IDENTITY;goto finish;}
    n=libusb_get_device_descriptor(selected,&dd);s->report.native_rc=n;
    if (n) {error=SU_NATIVE;goto finish;}
    if (dd.idVendor!=0x03f0 || dd.idProduct!=0x042a || !dd.iSerialNumber || dd.bNumConfigurations!=1) {
        error=SU_IDENTITY;goto finish;
    }
    n=libusb_get_active_config_descriptor(selected,&config);s->report.native_rc=n;
    if (n) {error=SU_NATIVE;goto finish;}
    if (!descriptor(config)) {error=SU_DESCRIPTOR;goto finish;}
    n=libusb_open(selected,&s->handle);s->report.native_rc=n;
    if (n || !s->handle) {error=SU_NATIVE;goto finish;}
    n=libusb_set_auto_detach_kernel_driver(s->handle,0);s->report.native_rc=n;
    if (n) {error=SU_NATIVE;goto finish;}
    error=serial(s,dd.iSerialNumber);if (error) goto finish;
    n=libusb_kernel_driver_active(s->handle,2);s->report.native_rc=n;
    if (n!=0) {error=SU_NATIVE;goto finish;}
    s->report.claim_attempted=1;
    n=libusb_claim_interface(s->handle,2);s->report.native_rc=n;
    if (n) {error=SU_NATIVE;goto finish;}
    s->report.claimed=1;
    n=libusb_get_configuration(s->handle,&configuration);s->report.native_rc=n;
    if (n) {error=SU_NATIVE;goto finish;}
    if (configuration!=1) {error=SU_IDENTITY;goto finish;}
    n=libusb_control_transfer(s->handle,0x81,LIBUSB_REQUEST_GET_INTERFACE,0,2,&alt,1,5000);
    s->report.native_rc=n<0?n:0;
    if (n<0) {error=SU_NATIVE;goto finish;}
    if (n!=1 || alt!=0 || !location(selected,address)) {error=SU_DESCRIPTOR;goto finish;}
    s->usable=1;
finish:
    if (config) libusb_free_config_descriptor(config);
    if (devices) libusb_free_device_list(devices,1);
    if (error) {int primary=error;su_close(s,NULL);error=primary;}
    return report(s,r,error);
}
static int transfer(struct su_session *s,unsigned char endpoint,unsigned char *data,size_t length,
                    unsigned timeout,unsigned timeout_max,struct su_report *r) {
    if (!s || !r || !data || !length || length>65536 || !timeout || timeout>timeout_max ||
        (endpoint==0x85 && length%512)) {
        if (r) {
            if (s) *r=s->report; else memset(r,0,sizeof(*r));
            r->result=SU_ARGUMENT;r->raw_count=-1;r->count_known=0;
        }
        return SU_ARGUMENT;
    }
    s->report.raw_count=-1;s->report.count_known=0;
    if (!s->usable || s->closed) return report(s,r,SU_STATE);
    int count=-1,n=libusb_bulk_transfer(s->handle,endpoint,data,(int)length,&count,timeout);
    s->report.native_rc=n;s->report.raw_count=count;
    if ((n==0 || n==LIBUSB_ERROR_TIMEOUT) && count>=0 && (size_t)count<=length) s->report.count_known=1;
    int error=n?SU_NATIVE:!s->report.count_known?SU_INVALID_COUNT:
        endpoint==0x05 && (size_t)count!=length?SU_SHORT_WRITE:SU_OK;
    if (error) s->usable=0;
    return report(s,r,error);
}
int su_read(struct su_session *s,unsigned char *data,size_t length,unsigned timeout,struct su_report *r) {
    return transfer(s,0x85,data,length,timeout,30000,r);
}
int su_read_first_image(struct su_session *s,unsigned char *data,size_t length,unsigned timeout,struct su_report *r) {
    return transfer(s,0x85,data,length,timeout,90000,r);
}
int su_write(struct su_session *s,const unsigned char *data,size_t length,unsigned timeout,struct su_report *r) {
    return transfer(s,0x05,(unsigned char *)data,length,timeout,30000,r);
}
