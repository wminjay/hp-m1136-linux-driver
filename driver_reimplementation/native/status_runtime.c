/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_runtime.h"
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static void copy(void *p,const void *q,size_t n) {unsigned char *d=p;const unsigned char *s=q;for(size_t i=0;i<n;i++)d[i]=s[i];}
static int fail(struct nsa_options *s,uint32_t code) {if(s)s->error=code;return 0;}
static int length(const uint16_t *p,uint32_t *n) {
  if(!p)return 0;
  for(uint32_t i=0;i<=NSA_TEXT_LIMIT;i++)if(!p[i]) {*n=i;return 1;}
  return 0;
}
static int equal(struct nsa_span a,struct nsa_span b) {
  if(a.units!=b.units)return 0;
  for(uint32_t i=0;i<a.units;i++)if(a.data[i]!=b.data[i])return 0;
  return 1;
}
static int key(struct nsa_span a,const char *s) {
  uint32_t i=0;while(s[i]) {if(i==a.units||a.data[i]!=(unsigned char)s[i])return 0;i++;}
  return i==a.units;
}
static void decimal(struct nsa_options *s,struct nsa_span v) {
  uint32_t i=0,n=0;int negative=0;
  while(i<v.units&&(v.data[i]==' '||(v.data[i]>=9&&v.data[i]<=13)))i++;
  if(i<v.units&&(v.data[i]=='+'||v.data[i]=='-'))negative=v.data[i++]=='-';
  uint32_t start=i;
  while(i<v.units&&v.data[i]>='0'&&v.data[i]<='9')n=n*10u+(uint32_t)(v.data[i++]-'0');
  if(i!=start)s->printer_id=negative?0u-n:n;
}
static int token(struct nsa_options *s,const uint16_t *p,uint32_t n) {
  if(!n)return 1;
  uint32_t at=0;while(at<n&&p[at]!='=')at++;
  struct nsa_span k={p,at},v={p+n,0};if(at<n) {v.data=p+at+1;v.units=n-at-1;}
  if(!k.units)return 1;
  /* Flags without '=' are ordinary empty properties, even for special names. */
  if(at<n&&key(k,"inputPipe")) {
    if(v.units>=256)return fail(s,206);
    for(uint32_t i=0;i<v.units;i++)s->input_pipe[i]=v.data[i];
    s->input_pipe[v.units]=0;s->has_input=1;return 1;
  }
  if(at<n&&key(k,"printerid")) {decimal(s,v);return 1;}
  for(uint32_t i=0;i<s->count;i++)if(equal(s->properties[i].key,k)) {s->properties[i].value=v;return 1;}
  if(s->count==NSA_PROPERTIES)return fail(s,8);
  s->properties[s->count++]=(struct nsa_property){k,v};return 1;
}
static int begin(struct nsa_options *s) {
  if(!s)return 0;
  if(s->magic)return fail(s,5023);
  zero(s,sizeof(*s));s->magic=NSA_OPTIONS_MAGIC;return 1;
}
int LM_CALL nsa_parse_tokens(struct nsa_options *s,uint32_t n,const uint16_t *const *args) {
  if(!s||n>256||(n&&!args))return fail(s,87);
  if(!begin(s))return 0;
  for(uint32_t i=0;i<n;i++) {uint32_t size;if(!length(args[i],&size))return fail(s,87);if(!token(s,args[i],size))return 0;}
  return 1;
}
int LM_CALL nsa_parse_line(struct nsa_options *s,const uint16_t *line,uint32_t mode) {
  uint32_t n=0;if(!s||!length(line,&n)||mode>1)return fail(s,87);
  if(!begin(s))return 0;
  uint32_t start=0;
  for(uint32_t at=0;at<n;at++)if(line[at]==' ') {
    uint32_t count=mode==NSA_ORIGINAL_SPLIT?at:at-start;
    if(count>n-start)count=n-start;
    if(!token(s,line+start,count))return 0;
    start=at+1;
  }
  return token(s,line+start,n-start);
}
int LM_CALL nsa_option(const struct nsa_options *s,const uint16_t *name,struct nsa_span *out) {
  if(out)*out=(struct nsa_span){NULL,0};
  uint32_t n=0;if(!s||s->magic!=NSA_OPTIONS_MAGIC||s->error||!out||!length(name,&n))return 0;
  struct nsa_span k={name,n};
  for(uint32_t i=0;i<s->count;i++)if(equal(k,s->properties[i].key)) {*out=s->properties[i].value;return 1;}
  return 0;
}
static int inside(const void *p,uint32_t n,const void *base,uint32_t size) {
  uintptr_t at=(uintptr_t)p,begin=(uintptr_t)base;
  return p&&base&&at>=begin&&at-begin<=size&&n<=size-(at-begin);
}
static int text_valid(struct nsm_text t,const struct nsm_message *m) {
  if(!t.bytes)return 1;
  if(t.encoding!=NSM_ACP&&t.encoding!=NSM_UTF16LE)return 0;
  return inside(t.data,t.bytes,m->raw,m->stored)||inside(t.data,t.bytes,m->media_storage,sizeof(m->media_storage));
}
int LM_CALL nsa_message_size(const struct nsm_message *m,uint32_t *out) {
  if(out)*out=0;
  if(!m||!out||m->header.magic!=0x534d4c5a||m->stored>NSM_PAYLOAD_LIMIT||m->stored>m->header.bytes||(!m->raw&&m->stored))return 0;
  if(m->stored&&(uintptr_t)m->raw>UINTPTR_MAX-(m->stored-1))return 0;
  if(!text_valid(m->port,m)||!text_valid(m->printer,m)||!text_valid(m->document,m)||!text_valid(m->media,m)||!text_valid(m->serial_text,m))return 0;
  *out=(uint32_t)sizeof(*m)+m->stored;return 1;
}
static struct nsm_text rebase(struct nsm_text t,const struct nsm_message *m,struct nsm_message *out) {
  if(!t.bytes)t.data=NULL;
  else if(inside(t.data,t.bytes,m->raw,m->stored))t.data=out->raw+((uintptr_t)t.data-(uintptr_t)m->raw);
  else t.data=(const unsigned char *)out->media_storage+((uintptr_t)t.data-(uintptr_t)m->media_storage);
  return t;
}
int LM_CALL nsa_message_clone(void *buffer,uint32_t capacity,const struct nsm_message *m,struct nsm_message **result) {
  if(result)*result=NULL;
  uint32_t needed;
  if(!buffer||!result||(uintptr_t)buffer%_Alignof(struct nsm_message)||!nsa_message_size(m,&needed)||capacity<needed)return 0;
  if((uintptr_t)buffer>UINTPTR_MAX-(needed-1u))return 0;
  /* Overlap would invalidate the source while copying/rebasing it. */
  uintptr_t at=(uintptr_t)buffer,src=(uintptr_t)m;
  if(at<=src+sizeof(*m)-1&&src<=at+needed-1)return 0;
  if(m->stored&&at<=(uintptr_t)m->raw+m->stored-1&&(uintptr_t)m->raw<=at+needed-1)return 0;
  struct nsm_message *out=buffer;copy(out,m,sizeof(*m));out->raw=(const unsigned char *)(out+1);
  copy((void *)out->raw,m->raw,m->stored);
  out->port=rebase(m->port,m,out);out->printer=rebase(m->printer,m,out);out->document=rebase(m->document,m,out);
  out->media=rebase(m->media,m,out);out->serial_text=rebase(m->serial_text,m,out);
  *result=out;return 1;
}
