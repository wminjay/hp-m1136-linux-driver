/* SPDX-License-Identifier: GPL-2.0-or-later. Byte-only status message model. */
#include "status_message.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct nsm_stream stream;
static unsigned char store[NSM_PAYLOAD_LIMIT],packet[NSM_PAYLOAD_LIMIT+128];
static unsigned calls,fail,reentry;
static struct nsm_message seen;
static unsigned char seen_raw[NSM_PAYLOAD_LIMIT],seen_media[81],seen_empty[2];
static struct nsm_text retain_text(struct nsm_text t,const struct nsm_message *m) {
  if(!t.bytes)t.data=seen_empty;
  else if(t.data==(const unsigned char *)m->media_storage)t.data=seen_media;
  else {
    uintptr_t offset=(uintptr_t)t.data-(uintptr_t)m->raw;
    assert((uintptr_t)t.data>=(uintptr_t)m->raw&&offset<=m->stored&&t.bytes<=m->stored-offset);
    t.data=seen_raw+offset;
  }
  return t;
}
static int receive(void *ctx,const struct nsm_message *m) {
  assert(ctx==&stream);calls++;seen=*m;
  memcpy(seen_raw,m->raw,m->stored);memcpy(seen_media,m->media_storage,81);seen.raw=seen_raw;
  seen.port=retain_text(m->port,m);seen.printer=retain_text(m->printer,m);
  seen.document=retain_text(m->document,m);seen.media=retain_text(m->media,m);seen.serial_text=retain_text(m->serial_text,m);
  if(reentry) {uint32_t n=99;assert(!nsm_feed(&stream,NULL,0,&n)&&!n&&stream.error==5023);}
  return !fail;
}
static void init(uint32_t capacity) {memset(&stream,0,sizeof(stream));calls=fail=reentry=0;assert(nsm_initialize(&stream,0x89abcdef,store,capacity,receive,&stream));}
static void frame(uint32_t category,uint32_t code,const void *data,uint32_t n,uint32_t split) {
  assert(nsm_header(packet,category,code,0x89abcdef,n));if(n)memcpy(packet+20,data,n);
  uint32_t at=0,total=20+n;
  while(at<total) {uint32_t take=total-at;if(take>split)take=split;uint32_t done=99;assert(nsm_feed(&stream,packet+at,take,&done)&&done==take);at+=take;}
  assert(nsm_finish(&stream));
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];init(NSM_PAYLOAD_LIMIT);
  if(!strcmp(which,"invalid")) {
    uint32_t done=99;assert(!nsm_feed(NULL,NULL,0,&done)&&!done&&!nsm_finish(NULL)&&!nsm_header(NULL,0,0,0,0));
    assert(!nsm_initialize(&stream,0,store,1,receive,NULL));
    assert(!nsm_feed(&stream,NULL,1,&done)&&!done&&stream.error==87);goto done;
  }
  if(!strcmp(which,"header")) {
    unsigned char expected[]={0x5a,0x4c,0x4d,0x53,0xff,0xff,0xff,0xff,3,0,0,0,0xef,0xcd,0xab,0x89,7,0,0,0};
    assert(nsm_header(packet,UINT32_MAX,3,0x89abcdef,7)&&!memcmp(packet,expected,20));
    assert(nsm_request_header(packet,6,4));assert(!memcmp(packet,"ZLMS",4)&&packet[4]==6&&packet[8]==4);
    for(unsigned i=12;i<20;i++)assert(!packet[i]);
    goto done;
  }
  if(!strcmp(which,"bad-magic")) {
    memset(packet,0,20);uint32_t n=0;assert(!nsm_feed(&stream,packet,20,&n)&&n==20&&stream.blocked&&!calls);goto done;
  }
  if(!strcmp(which,"truncated-header")) {
    nsm_header(packet,0,0,0,0);uint32_t n=0;assert(nsm_feed(&stream,packet,19,&n)&&n==19&&!nsm_finish(&stream)&&stream.blocked);goto done;
  }
  if(!strcmp(which,"truncated-body")) {
    nsm_header(packet,0,0,0x89abcdef,2);packet[20]='x';uint32_t n=0;assert(nsm_feed(&stream,packet,21,&n)&&n==21&&!calls&&!nsm_finish(&stream));goto done;
  }
  if(!strcmp(which,"overflow")) {
    uint32_t n=9;assert(!nsm_feed(&stream,(const void *)(UINTPTR_MAX-1),4,&n)&&!n&&stream.error==87&&!stream.blocked);goto done;
  }
  if(!strcmp(which,"filter")) {
    nsm_header(packet,0,3,1,5);memcpy(packet+20,"a\0b\0c",5);uint32_t n=0;
    assert(nsm_feed(&stream,packet,25,&n)&&n==25&&!calls&&stream.filtered==1&&stream.frames==1&&nsm_finish(&stream));
    frame(0,4,"\x7b\0\0\0",4,1);assert(calls==1&&seen.job==123);goto done;
  }
  if(!strcmp(which,"callback-fail")) {
    fail=1;nsm_header(packet,0,9,0x89abcdef,0);uint32_t n=0;
    assert(!nsm_feed(&stream,packet,20,&n)&&n==20&&calls==1&&stream.blocked&&stream.emission_attempts==1&&!stream.delivered);
    assert(!nsm_feed(&stream,packet,20,&n)&&!n&&calls==1);goto done;
  }
  if(!strcmp(which,"reentry")) {reentry=1;frame(0,9,NULL,0,1);assert(calls==1&&!stream.blocked);goto done;}
  if(!strcmp(which,"ansi-names")) {
    const char data[]="USB001\0Printer\0";frame(0,0,data,sizeof(data)-1,1);
    assert(seen.fields==(NSM_PORT|NSM_PRINTER)&&!seen.defaulted&&seen.port.encoding==NSM_ACP&&seen.port.bytes==6&&seen.printer.bytes==7&&!memcmp(seen.printer.data,"Printer",7));
  } else if(!strcmp(which,"wide-names")) {
    const unsigned char data[]={'U',0,0,0,0x2d,0x4e,0,0};frame(0,1,data,sizeof(data),1);
    assert(seen.port.encoding==NSM_UTF16LE&&seen.port.bytes==2&&seen.printer.bytes==2&&seen.printer.data[0]==0x2d&&seen.printer.data[1]==0x4e&&!seen.defaulted);
  } else if(!strcmp(which,"ansi-doc")) {
    const unsigned char data[]={0xff,0xff,0xff,0xff,'d',0};frame(0,2,data,sizeof(data),3);assert(seen.job==UINT32_MAX&&seen.document.bytes==1&&seen.document.encoding==NSM_ACP);
  } else if(!strcmp(which,"wide-doc")) {
    const unsigned char data[]={123,0,0,0,'D',0,0,0};frame(0,3,data,sizeof(data),1);assert(seen.job==123&&seen.document.bytes==2&&seen.document.encoding==NSM_UTF16LE);
  } else if(!strcmp(which,"job")) {frame(0,4,"\x7b\0\0\0",4,2);assert(seen.fields==NSM_JOB&&seen.job==123);}
  else if(!strcmp(which,"severity-status")) {const unsigned char data[]={2,0,0,0,0x34,0x28,0,0};frame(0,5,data,8,7);assert(seen.severity==2&&seen.status==10292&&seen.fields==(NSM_SEVERITY|NSM_STATUS));}
  else if(!strcmp(which,"status")) {frame(2,3,"\x7b\0\0\0",4,1);assert(seen.fields==NSM_STATUS&&seen.status==123);}
  else if(!strcmp(which,"job-default")) {frame(0,2,"D\0",2,1);assert(seen.job==0&&seen.defaulted==NSM_JOB&&seen.document.bytes==1&&seen.document.data[0]=='D');}
  else if(!strcmp(which,"status-default")) {frame(0,5,"\x02\0\0\0\x7f",5,3);assert(seen.severity==2&&seen.status==0&&seen.defaulted==NSM_STATUS);}
  else if(!strcmp(which,"missing-terminator")) {frame(0,0,"ABC",3,1);assert(seen.defaulted==(NSM_PORT|NSM_PRINTER)&&!seen.port.bytes&&!seen.printer.bytes);}
  else if(!strcmp(which,"wide-odd")) {frame(0,1,"A\0x",3,2);assert(seen.defaulted==(NSM_PORT|NSM_PRINTER)&&!seen.port.bytes);}
  else if(!strcmp(which,"raw-job-event")) {frame(2,0,"\x7b\0\0\0",4,20);assert(!seen.fields&&seen.stored==4&&seen.raw[0]==123);}
  else if(!strcmp(which,"unknown")) {frame(99,UINT32_MAX,"raw\0",4,1);assert(!seen.fields&&seen.header.category==99&&seen.header.subcode==UINT32_MAX&&seen.stored==4);}
  else if(!strcmp(which,"empty")) {frame(0,9,NULL,0,1);assert(!seen.fields&&!seen.stored);}
  else if(!strcmp(which,"oem")) {const unsigned char data[]={0,255,0,17};frame(1,7,data,4,3);assert(seen.fields==NSM_OEM&&seen.stored==4&&!memcmp(seen.raw,data,4));}
  else if(!strcmp(which,"small-budget")) {init(3);frame(1,2,"abcdef",6,1);assert(seen.stored==3&&seen.truncated&&stream.discarded==3&&!memcmp(seen.raw,"abc",3));}
  else if(!strcmp(which,"cap")) {
    memset(packet+20,'x',NSM_PAYLOAD_LIMIT+8);nsm_header(packet,1,0,0x89abcdef,NSM_PAYLOAD_LIMIT+8);
    uint32_t n=0;assert(nsm_feed(&stream,packet,NSM_PAYLOAD_LIMIT+27,&n)&&!calls&&stream.remaining==1);
    assert(nsm_feed(&stream,packet+NSM_PAYLOAD_LIMIT+27,1,&n)&&calls==1&&seen.stored==NSM_PAYLOAD_LIMIT&&stream.discarded==8&&nsm_finish(&stream));
  } else if(!strcmp(which,"maximum-declared")) {nsm_header(packet,1,0,0x89abcdef,UINT32_MAX);uint32_t n=0;assert(nsm_feed(&stream,packet,20,&n)&&stream.remaining==UINT32_MAX&&!calls&&!nsm_finish(&stream));goto done;}
  else if(!strncmp(which,"serial",6)) {
    const char *data=!strcmp(which,"serial-negative")?"SerialNumber=-123\n":!strcmp(which,"serial-wrap")?"SERIALNUMBER=4294967295\n":!strcmp(which,"serial-invalid")?"SerialNumber=ABC\n":"noise serialnumber = +123tail\n";
    frame(2,11,data,(uint32_t)strlen(data)+1,1);
    if(!strcmp(which,"serial-invalid"))assert(!(seen.fields&NSM_BLACK_SN)&&seen.serial_text.bytes==3);
    else assert(seen.fields==NSM_BLACK_SN&&seen.black_sn==(!strcmp(which,"serial-negative")?0u-123u:!strcmp(which,"serial-wrap")?UINT32_MAX:123));
  } else if(!strncmp(which,"media",5)) {
    const char *data=!strcmp(which,"media-empty")?"DISPLAY=\"\"\n":!strcmp(which,"media-far-quote")?"DISPLAY----\"x\"":!strcmp(which,"media-none")?"DISPLAY=noquote":"display=\"Paper Jam\"\n";
    frame(2,18,data,(uint32_t)strlen(data)+1,2);
    if(!strcmp(which,"media-none")||!strcmp(which,"media-far-quote"))assert(!(seen.fields&NSM_MEDIA));
    else assert(seen.fields==NSM_MEDIA&&seen.media.bytes==(!strcmp(which,"media-empty")?7u:9u)&&!memcmp(seen.media.data,!strcmp(which,"media-empty")?"UNKNOWN":"Paper Jam",seen.media.bytes));
  } else if(!strcmp(which,"concatenated")) {
    nsm_header(packet,0,9,0x89abcdef,0);nsm_header(packet+20,0,4,0x89abcdef,4);memcpy(packet+40,"\x7b\0\0\0",4);
    uint32_t n=0;assert(nsm_feed(&stream,packet,44,&n)&&n==44&&calls==2&&seen.job==123&&nsm_finish(&stream));goto done;
  } else {assert(0);}
  assert(calls==1&&stream.frames==1&&stream.delivered==1);
done:
  printf("%s status message passed; byte model only\n",which);return 0;
}
