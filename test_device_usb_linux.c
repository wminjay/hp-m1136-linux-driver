/* SPDX-License-Identifier: GPL-2.0-or-later
 * Link-time fake USB only. No device operations, including on Linux.
 */
#include "device_usb_linux.h"
#include <libusb.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned channel;
static int scenario,contexts,handles,lists,configs,releases,closes,exits,bulk_calls,detaches,reattaches;
static int fake_context,fake_device,fake_handle;
static const struct libusb_version version={.major=1,.minor=0,.micro=26};
static const struct libusb_version bad_version={.major=1,.minor=0,.micro=25};
static struct libusb_endpoint_descriptor endpoints[3];
static struct libusb_interface_descriptor alts[3];
static struct libusb_interface interfaces[3];
static struct libusb_config_descriptor config;
static unsigned char injected[512];
static int injected_length;
void du_fake_scenario(int n) {scenario=n;detaches=reattaches=0;}
void du_fake_channel(unsigned n) {assert(n<3);channel=n;}
void du_fake_input(const unsigned char *data,int length) {
    assert(length>=0 && length<=(int)sizeof(injected));
    memcpy(injected,data,(size_t)length);injected_length=length;
}
const struct libusb_version *libusb_get_version(void) {return scenario==1?&bad_version:&version;}
int libusb_init(libusb_context **p) {
    if (scenario==2) return LIBUSB_ERROR_IO;
    assert(!contexts++);*p=(libusb_context *)&fake_context;return 0;
}
void libusb_exit(libusb_context *p) {assert(p==(libusb_context *)&fake_context && contexts--==1);exits++;}
ssize_t libusb_get_device_list(libusb_context *p,libusb_device ***out) {
    assert(p==(libusb_context *)&fake_context);
    if (scenario==3) return LIBUSB_ERROR_IO;
    *out=calloc(3,sizeof(**out));assert(*out);lists++;
    (*out)[0]=(libusb_device *)&fake_device;
    if (scenario==5) (*out)[1]=(libusb_device *)&fake_device;
    return scenario==4?0:scenario==5?2:1;
}
void libusb_free_device_list(libusb_device **p,int unref) {assert(unref && lists--==1);free(p);}
uint8_t libusb_get_bus_number(libusb_device *p) {(void)p;return 1;}
uint8_t libusb_get_device_address(libusb_device *p) {(void)p;return 4;}
int libusb_get_port_numbers(libusb_device *p,uint8_t *ports,int capacity) {
    (void)p;assert(capacity>=2);ports[0]=1;ports[1]=scenario==6?2:3;return 2;
}
int libusb_get_device_descriptor(libusb_device *p,struct libusb_device_descriptor *d) {
    (void)p;if (scenario==17) return LIBUSB_ERROR_IO;
    memset(d,0,sizeof(*d));d->idVendor=scenario==7?0x1111:0x03f0;d->idProduct=0x042a;
    d->iSerialNumber=scenario==33?0:3;d->bNumConfigurations=1;return 0;
}
int libusb_get_active_config_descriptor(libusb_device *p,struct libusb_config_descriptor **c) {
    (void)p;memset(&config,0,sizeof(config));memset(alts,0,sizeof(alts));
    memset(interfaces,0,sizeof(interfaces));memset(endpoints,0,sizeof(endpoints));
    config.bConfigurationValue=1;config.bNumInterfaces=3;config.interface=interfaces;
    for (int i=0;i<3;i++) {alts[i].bInterfaceNumber=(uint8_t)i;interfaces[i].num_altsetting=1;interfaces[i].altsetting=&alts[i];}
    alts[0].bInterfaceClass=7;alts[0].bInterfaceSubClass=1;alts[0].bInterfaceProtocol=2;
    alts[1].bInterfaceClass=255;alts[1].bInterfaceSubClass=2;alts[1].bInterfaceProtocol=16;
    alts[2].bInterfaceClass=255;alts[2].bInterfaceSubClass=255;alts[2].bInterfaceProtocol=255;
    if (scenario==8) alts[channel].bInterfaceClass=6;
    alts[channel].bNumEndpoints=channel==1?3:2;alts[channel].endpoint=endpoints;
    static const unsigned char out[]={1,2,5},in[]={0x81,0x82,0x85};
    endpoints[0].bEndpointAddress=scenario==15?0xff:out[channel];endpoints[1].bEndpointAddress=in[channel];
    for (int i=0;i<2;i++) {endpoints[i].bmAttributes=LIBUSB_TRANSFER_TYPE_BULK;endpoints[i].wMaxPacketSize=512;}
    if (channel==1) {endpoints[2].bEndpointAddress=0x83;endpoints[2].bmAttributes=LIBUSB_TRANSFER_TYPE_INTERRUPT;endpoints[2].wMaxPacketSize=8;endpoints[2].bInterval=12;}
    if (scenario==35) alts[channel==0?1:0].bInterfaceNumber=(uint8_t)channel;
    if (scenario==37) endpoints[1].bInterval=1;
    if (scenario==38 && channel==1) endpoints[2].wMaxPacketSize=16;
    if (scenario==39 && channel==1) endpoints[2].bInterval=0;
    if (scenario==40) alts[channel].bNumEndpoints=channel==1?2:3;
    *c=&config;configs++;return 0;
}
void libusb_free_config_descriptor(struct libusb_config_descriptor *c) {assert(c==&config && configs--==1);}
int libusb_open(libusb_device *p,libusb_device_handle **h) {
    (void)p;if (scenario==16) return LIBUSB_ERROR_ACCESS;
    if (scenario==43) return LIBUSB_ERROR_NO_DEVICE;
    *h=(libusb_device_handle *)&fake_handle;handles++;return 0;
}
void libusb_close(libusb_device_handle *h) {assert(h==(libusb_device_handle *)&fake_handle && handles--==1);closes++;}
int libusb_set_auto_detach_kernel_driver(libusb_device_handle *h,int enable) {(void)h;assert(!enable);return scenario==18?LIBUSB_ERROR_IO:0;}
int libusb_kernel_driver_active(libusb_device_handle *h,int i) {
    (void)h;assert(i==(int)channel);return scenario==11 || (scenario>=50 && scenario<=56);
}
int usblp_bound(void) {return scenario!=51 && (scenario!=56 || !reattaches);}
int libusb_detach_kernel_driver(libusb_device_handle *h,int i) {
    assert(h==(libusb_device_handle *)&fake_handle && i==0 && !detaches++);
    return scenario==52?LIBUSB_ERROR_ACCESS:0;
}
int libusb_attach_kernel_driver(libusb_device_handle *h,int i) {
    assert(h==(libusb_device_handle *)&fake_handle && i==0 && detaches==1 && !reattaches++);
    return scenario==54 || scenario==55?LIBUSB_ERROR_ACCESS:0;
}
int libusb_claim_interface(libusb_device_handle *h,int i) {
    (void)h;assert(i==(int)channel);return scenario==12 || scenario==53 || scenario==55?LIBUSB_ERROR_BUSY:0;
}
int libusb_release_interface(libusb_device_handle *h,int i) {
    (void)h;assert(i==(int)channel);releases++;
    if (scenario==42) return LIBUSB_ERROR_NO_DEVICE;
    return scenario==30 || scenario==41?LIBUSB_ERROR_IO:0;
}
int libusb_get_configuration(libusb_device_handle *h,int *c) {(void)h;*c=scenario==13?2:1;return scenario==19?LIBUSB_ERROR_IO:0;}
int libusb_control_transfer(libusb_device_handle *h,uint8_t type,uint8_t req,uint16_t value,uint16_t index,
                           unsigned char *data,uint16_t length,unsigned timeout) {
    (void)h;assert(timeout==5000);
    if (req==LIBUSB_REQUEST_GET_INTERFACE) {
        assert(type==0x81 && value==0 && index==channel && length==1);
        if (scenario==20 || scenario==41) return LIBUSB_ERROR_IO;
        *data=scenario==14?1:0;return 1;
    }
    assert(type==0x80 && req==LIBUSB_REQUEST_GET_DESCRIPTOR && length==254);
    if (value==(LIBUSB_DT_STRING<<8)) {
        assert(!index);data[0]=4;data[1]=LIBUSB_DT_STRING;data[2]=9;data[3]=4;
        if (scenario==10) data[0]=2;
        return 4;
    }
    assert(value==((LIBUSB_DT_STRING<<8)|3) && index==0x409);
    const char *serial="000000000QHDAGR6PR1a";size_t n=strlen(serial);
    data[0]=(unsigned char)(2+2*n);data[1]=LIBUSB_DT_STRING;
    for (size_t i=0;i<n;i++) {data[2+2*i]=(unsigned char)serial[i];data[3+2*i]=0;}
    if (scenario==9) data[2]='X';
    if (scenario==34) data[3]=1;
    return (int)(2+2*n)-(scenario==21?2:0);
}
int libusb_bulk_transfer(libusb_device_handle *h,unsigned char ep,unsigned char *data,int length,int *count,unsigned timeout) {
    (void)h;assert((ep==(channel==0?1:channel==1?2:5) || ep==(channel==0?0x81:channel==1?0x82:0x85)) && timeout>0 && timeout<=30000);bulk_calls++;
    *count=!(ep&0x80)?length:132;
    if ((ep&0x80)) memset(data,0,(size_t)*count);
    if ((ep&0x80) && injected_length) {
        assert(injected_length<=length);memcpy(data,injected,(size_t)injected_length);*count=injected_length;
    }
    if (scenario==22) {*count=17;return LIBUSB_ERROR_TIMEOUT;}
    if (scenario==23) {*count=-1;return LIBUSB_ERROR_TIMEOUT;}
    if (scenario==24) {*count=17;return LIBUSB_ERROR_IO;}
    if (scenario==25) {*count=700;return LIBUSB_ERROR_OVERFLOW;}
    if (scenario==26) *count=7;
    if (scenario==27) *count=-2;
    if (scenario==28) *count=length+1;
    if (scenario==42) {*count=0;return LIBUSB_ERROR_NO_DEVICE;}
    return 0;
}
int main(void) {
    for (channel=0;channel<3;channel++) for (scenario=0;scenario<41;scenario++) {
        contexts=handles=lists=configs=releases=closes=exits=bulk_calls=0;
        struct du_session *s=NULL;struct du_report r={0};
        int rc=du_open(scenario==32?127:4,channel,&s,&r);
        if ((scenario>=1 && scenario<=21) || (scenario>=32 && scenario<=35) || scenario==37 || scenario==40 || (channel==1 && (scenario==38 || scenario==39))) {
            assert(rc!=DU_OK && !bulk_calls);
            if (s) assert(du_dispose(&s)==DU_OK && !s);
        } else {
            assert(rc==DU_OK && s && r.claimed);
            unsigned char data[512]={0};
            if (scenario==31) {
                assert(du_read(s,data,32,1000,&r)==DU_ARGUMENT && !bulk_calls && !r.count_known);
                assert(du_write(s,data,32,0,&r)==DU_ARGUMENT && !bulk_calls);
                assert(du_read(s,data,512,30001,&r)==DU_ARGUMENT && !bulk_calls);
            }
            if (scenario==36) {struct du_session *saved=s;assert(du_open(4,channel,&s,&r)==DU_ARGUMENT && s==saved);}
            rc=scenario==29 || scenario==31 ? du_read(s,data,512,1000,&r):du_write(s,data,32,1000,&r);
            if (scenario>=22 && scenario<=28) {
                assert(rc!=DU_OK && bulk_calls==1);
                assert(r.count_known==(scenario==22 || scenario==26));
                assert(du_write(s,data,32,1000,&r)==DU_STATE && bulk_calls==1 && !r.count_known && r.raw_count==-1);
            } else assert(rc==DU_OK && r.count_known && bulk_calls==1);
            assert(du_dispose(&s)==DU_STATE && s);
            assert(du_close(s,&r)==(scenario==30?DU_CLEANUP:DU_OK));
            assert(r.release_attempted && r.release_returned && r.close_returned && r.exit_returned);
            assert(du_close(s,&r)==DU_STATE);
            assert(du_dispose(&s)==DU_OK && !s);
        }
        assert(!contexts && !handles && !lists && !configs && releases<=1 && closes<=1 && exits<=1);
    }
    channel=DU_PRINT;
    for (scenario=50;scenario<=56;scenario++) {
        detaches=reattaches=releases=bulk_calls=0;
        struct du_session *s=NULL;struct du_report r={0};
        int result=du_open_cups(4,DU_PRINT,&s,&r);
        if (scenario==50 || scenario==54 || scenario==56) {
            assert(result==DU_OK && r.claimed && reattaches==0);
            assert(du_close(s,&r)==(scenario==50?DU_OK:DU_CLEANUP));
            assert(reattaches==1 && releases==1 && r.release_rc==0);
        } else {
            assert(result==(scenario==55?DU_CLEANUP:DU_NATIVE) && !r.claimed && releases==0);
            assert(reattaches==(scenario==53 || scenario==55));
        }
        assert(detaches==(scenario!=51));
        assert(r.close_returned && r.exit_returned && !bulk_calls);
        assert(du_dispose(&s)==DU_OK && !s);
        assert(!contexts && !handles && !lists && !configs);
    }
    struct du_session *s=NULL;struct du_report r={0};
    assert(du_open_cups(4,DU_EWS,&s,&r)==DU_ARGUMENT && !s);
    puts("123 fixed-profile USB and 7 CUPS usblp scenarios passed; fake USB only");return 0;
}
