/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_message.h"
static const unsigned char empty[2]={0,0};
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *out,const void *in,size_t n) {unsigned char *d=out;const unsigned char *s=in;for(size_t i=0;i<n;i++)d[i]=s[i];}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static int error(struct nsm_stream *s,uint32_t code,int fatal) {if(s) {s->error=code;if(fatal)s->blocked=1;}return 0;}
int LM_CALL nsm_header(void *out,uint32_t category,uint32_t subcode,uint32_t printer,uint32_t bytes) {
  if(!out)return 0;
  unsigned char *p=out;put(p,0x534d4c5a);put(p+4,category);put(p+8,subcode);put(p+12,printer);put(p+16,bytes);return 1;
}
int LM_CALL nsm_request_header(void *out,uint32_t category,uint32_t subcode) {
  /* The acquired listeners leave DWORD 3 uninitialized on their stack. It is
   * reserved here and explicitly zero; never transmit process stack contents. */
  return nsm_header(out,category,subcode,0,0);
}
static uint32_t get_word(struct nsm_message *m,uint32_t *at,uint32_t field) {
  m->fields|=field;
  if(*at>m->stored||m->stored-*at<4) {m->defaulted|=field;return 0;}
  uint32_t value=word(m->raw+*at);*at+=4;return value;
}
static struct nsm_text text(struct nsm_message *m,uint32_t *at,uint32_t field,uint32_t encoding) {
  struct nsm_text result={empty,0,encoding};
  uint32_t step=encoding==NSM_UTF16LE?2:1,begin=*at;
  m->fields|=field;
  for(uint32_t i=begin;i<m->stored&&m->stored-i>=step;i+=step) {
    if(m->raw[i]==0&&(step==1||m->raw[i+1]==0)) {
      result.data=m->raw+begin;result.bytes=i-begin;*at=i+step;return result;
    }
  }
  m->defaulted|=field;return result;
}
static unsigned char lower(unsigned char c) {return c>='A'&&c<='Z'?(unsigned char)(c+32):c;}
static uint32_t find(const unsigned char *s,uint32_t n,const char *key) {
  for(uint32_t i=0;i<n;i++) {
    uint32_t j=0;while(key[j]&&j<n-i&&lower(s[i+j])==lower((unsigned char)key[j]))j++;
    if(!key[j])return i;
  }
  return UINT32_MAX;
}
static void serial(struct nsm_message *m) {
  uint32_t cursor=0;
  /* Report getters do not add a docName property. Reuse the bounded getter
   * without publishing that temporary property/default bit. */
  struct nsm_text t=text(m,&cursor,0,NSM_ACP);
  uint32_t at=find(t.data,t.bytes,"SerialNumber");if(at==UINT32_MAX)return;
  while(at<t.bytes&&t.data[at]!='=')at++;
  if(at==t.bytes)return;
  uint32_t begin=++at,end=at;
  while(end<t.bytes&&t.data[end]!='\n')end++;
  m->serial_text=(struct nsm_text){t.data+begin,end-begin,NSM_ACP};
  while(at<end&&(t.data[at]==' '||t.data[at]=='\t'||t.data[at]=='\r'||t.data[at]=='\v'||t.data[at]=='\f'))at++;
  int negative=0;
  if(at<end&&(t.data[at]=='+'||t.data[at]=='-'))negative=t.data[at++]=='-';
  uint32_t first=at,value=0;
  while(at<end&&t.data[at]>='0'&&t.data[at]<='9')value=value*10u+(uint32_t)(t.data[at++]-'0');
  if(at==first)return;
  m->black_sn=negative?0u-value:value;m->fields|=NSM_BLACK_SN;
}
static void media(struct nsm_message *m) {
  uint32_t cursor=0;struct nsm_text t=text(m,&cursor,0,NSM_ACP);
  uint32_t at=find(t.data,t.bytes,"DISPLAY");if(at==UINT32_MAX)return;
  uint32_t limit=t.bytes-at<11?t.bytes:at+11;
  while(at<limit&&t.data[at]!='"')at++;
  if(at==limit)return;
  at++;uint32_t n=0;
  while(at<t.bytes&&t.data[at]!='"'&&n<80)m->media_storage[n++]=(char)t.data[at++];
  if(!n) {static const char unknown[]="UNKNOWN";copy(m->media_storage,unknown,7);n=7;}
  m->media_storage[n]=0;
  m->media=(struct nsm_text){(const unsigned char *)m->media_storage,n,NSM_ACP};m->fields|=NSM_MEDIA;
}
static void decode(struct nsm_message *m) {
  uint32_t at=0;
  if(!m->header.category) {
    switch(m->header.subcode) {
    case 0:m->port=text(m,&at,NSM_PORT,NSM_ACP);m->printer=text(m,&at,NSM_PRINTER,NSM_ACP);break;
    case 1:m->port=text(m,&at,NSM_PORT,NSM_UTF16LE);m->printer=text(m,&at,NSM_PRINTER,NSM_UTF16LE);break;
    case 2:m->job=get_word(m,&at,NSM_JOB);m->document=text(m,&at,NSM_DOCUMENT,NSM_ACP);break;
    case 3:m->job=get_word(m,&at,NSM_JOB);m->document=text(m,&at,NSM_DOCUMENT,NSM_UTF16LE);break;
    case 4:m->job=get_word(m,&at,NSM_JOB);break;
    case 5:m->severity=get_word(m,&at,NSM_SEVERITY);m->status=get_word(m,&at,NSM_STATUS);break;
    default:break;
    }
  } else if(m->header.category==1)m->fields|=NSM_OEM;
  else if(m->header.category==2) {
    if(m->header.subcode==3)m->status=get_word(m,&at,NSM_STATUS);
    else if(m->header.subcode==11)serial(m);
    else if(m->header.subcode==18)media(m);
  }
}
int LM_CALL nsm_initialize(struct nsm_stream *s,uint32_t printer,void *payload,uint32_t capacity,nsm_emit emit,void *context) {
  if(!s||!payload||!capacity||capacity>NSM_PAYLOAD_LIMIT||!emit)return error(s,87,0);
  if(s->magic||s->busy||s->blocked)return error(s,5023,0);
  zero(s,sizeof(*s));s->magic=NSM_MAGIC;s->printer_id=printer;s->payload=payload;s->capacity=capacity;s->emit=emit;s->context=context;return 1;
}
static int dispatch(struct nsm_stream *s) {
  struct nsm_message *m=&s->message;
  m->stored=s->stored;m->truncated=m->header.bytes>s->stored;m->raw=s->payload;s->frames++;
  if(m->header.printer_id==s->printer_id) {
    decode(m);s->emission_attempts++;
    if(s->emit(s->context,m)<=0)return error(s,5023,1);
    s->delivered++;
  } else s->filtered++;
  s->header_used=0;s->frame_active=0;s->stored=0;return 1;
}
int LM_CALL nsm_feed(struct nsm_stream *s,const void *data,uint32_t n,uint32_t *taken) {
  if(taken)*taken=0;
  if(!s||s->magic!=NSM_MAGIC||!taken||(!data&&n))return error(s,87,0);
  if(s->busy||s->blocked)return error(s,5023,0);
  if(n&&(uintptr_t)data>UINTPTR_MAX-(n-1u))return error(s,87,0);
  s->busy=1;uint32_t at=0;
  for(;;) {
    if(!s->frame_active) {
      if(at==n)break;
      uint32_t take=20-s->header_used;if(take>n-at)take=n-at;
      copy(s->header+s->header_used,(const unsigned char *)data+at,take);
      s->header_used+=take;at+=take;s->input_bytes+=take;
      if(s->header_used!=20)break;
      if(word(s->header)!=0x534d4c5a) {error(s,13,1);break;}
      zero(&s->message,sizeof(s->message));
      s->message.header=(struct nsm_header){word(s->header),word(s->header+4),word(s->header+8),word(s->header+12),word(s->header+16)};
      s->remaining=s->message.header.bytes;s->stored=0;s->frame_active=1;
    }
    uint32_t take=s->remaining;if(take>n-at)take=n-at;
    uint32_t save=s->capacity-s->stored;if(save>take)save=take;
    if(save)copy(s->payload+s->stored,(const unsigned char *)data+at,save);
    s->stored+=save;s->discarded+=take-save;s->remaining-=take;at+=take;s->input_bytes+=take;
    if(!s->remaining) {if(!dispatch(s))break;}
    else if(at==n)break;
  }
  *taken=at;s->busy=0;return !s->blocked;
}
int LM_CALL nsm_finish(struct nsm_stream *s) {
  if(!s||s->magic!=NSM_MAGIC)return error(s,87,0);
  if(s->busy||s->blocked)return error(s,5023,0);
  if(s->header_used||s->frame_active)return error(s,13,1);
  return 1;
}
