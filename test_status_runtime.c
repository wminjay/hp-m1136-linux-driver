/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_runtime.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct nsa_options options;
static uint16_t text[256][400];
static const uint16_t *args[256];
static uint16_t *wide(unsigned at,const char *s) {size_t n=strlen(s);assert(n<400);for(size_t i=0;i<=n;i++)text[at][i]=(unsigned char)s[i];return text[at];}
static int property(const char *key,const char *value) {
  struct nsa_span p;uint16_t name[80];size_t n=strlen(key);assert(n<80);
  for(size_t i=0;i<=n;i++)name[i]=(unsigned char)key[i];
  if(!nsa_option(&options,name,&p))return value==NULL;
  if(!value||p.units!=strlen(value))return 0;
  for(uint32_t i=0;i<p.units;i++)if(p.data[i]!=(unsigned char)value[i])return 0;
  return 1;
}
static unsigned char source[512];
static struct nsm_stream stream;
static struct nsm_message *cloned;
static void *allocation;
static int receive(void *ctx,const struct nsm_message *m) {
  assert(ctx==&stream);uint32_t n=0;assert(nsa_message_size(m,&n));allocation=malloc(n);assert(allocation);
  assert(nsa_message_clone(allocation,n,m,&cloned)&&cloned==allocation);return 1;
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];
  if(!strncmp(which,"clone",5)) {
    unsigned char packet[128],data[]="SerialNumber=123\n";uint32_t n=0;
    const char *s=!strcmp(which,"clone-media")?"DISPLAY=\"Paper Jam\"":(const char *)data;
    uint32_t code=!strcmp(which,"clone-media")?18:11;
    assert(nsm_initialize(&stream,123,source,sizeof(source),receive,&stream));
    nsm_header(packet,2,code,123,(uint32_t)strlen(s)+1);memcpy(packet+20,s,strlen(s)+1);
    assert(nsm_feed(&stream,packet,(uint32_t)strlen(s)+21,&n));
    struct nsm_message invalid=*cloned,*result=(void *)(uintptr_t)1;uint32_t needed=0;
    if(!strcmp(which,"clone-invalid")) {
      invalid.document=(struct nsm_text){(const unsigned char *)(uintptr_t)1,20,NSM_ACP};
      assert(!nsa_message_size(&invalid,&needed)&&!needed);
    } else if(!strcmp(which,"clone-overlap")) {
      assert(!nsa_message_clone(cloned,(uint32_t)sizeof(*cloned)+cloned->stored,cloned,&result)&&!result);
    } else if(!strcmp(which,"clone-short")) {
      assert(!nsa_message_clone(packet,1,cloned,&result)&&!result);
    } else if(!strcmp(which,"clone-empty")) {
      struct nsm_message empty={0};empty.header.magic=0x534d4c5a;
      assert(nsa_message_size(&empty,&needed));void *p=malloc(needed);assert(p&&nsa_message_clone(p,needed,&empty,&result));
      assert(!result->port.data&&!result->document.data&&!result->stored);free(p);
    } else {
      memset(source,0xa5,sizeof(source));memset(packet,0x5a,sizeof(packet));
      if(!strcmp(which,"clone-media"))assert(cloned->media.bytes==9&&!memcmp(cloned->media.data,"Paper Jam",9)&&cloned->media.data==(const unsigned char *)cloned->media_storage);
      else assert(!strcmp(which,"clone-raw")&&cloned->black_sn==123&&cloned->serial_text.bytes==3&&!memcmp(cloned->serial_text.data,"123",3)&&cloned->raw==(const unsigned char *)(cloned+1));
    }
    free(allocation);goto done;
  }
  const char *a="inputPipe=in",*b="outputPipe=out",*c="printerid=2309737967";
  if(!strcmp(which,"flags")) {a="flag";b="other";c="";}
  if(!strcmp(which,"special-flags")) {a="inputPipe";b="printerid";c="outputPipe";}
  if(!strcmp(which,"empty-key"))a="=ignored";
  if(!strcmp(which,"empty-value")) {a="inputPipe=";b="outputPipe=";}
  if(!strcmp(which,"duplicates")) {a="outputPipe=old";b="outputPipe=new";}
  if(!strcmp(which,"first-equals"))b="outputPipe=a=b=c";
  if(!strcmp(which,"case")) {a="InputPipe=in";c="Printerid=123";}
  if(!strcmp(which,"decimal-negative"))c="printerid=-123tail";
  if(!strcmp(which,"decimal-wrap"))c="printerid=4294967296";
  if(!strcmp(which,"decimal-space"))c="printerid= \t+123tail";
  if(!strcmp(which,"decimal-invalid-duplicate")) {a="printerid=42";c="printerid=bad";}
  if(!strcmp(which,"single")) {a="inputPipe=in";b=c="";}
  for(unsigned i=0;i<3;i++)args[i]=wide(i,i==0?a:i==1?b:c);
  if(!strncmp(which,"line-",5)) {
    const char *line=!strcmp(which,"line-tabs")?"flag\tvalue=x":!strcmp(which,"line-quotes")?"outputPipe=\"a b\"":"inputPipe=in outputPipe=out printerid=123";
    assert(nsa_parse_line(&options,wide(0,line),!strcmp(which,"line-original")?NSA_ORIGINAL_SPLIT:NSA_CORRECTED_SPLIT));
    if(!strcmp(which,"line-original"))assert(property("outputPipe","out printerid=12")&&options.printer_id==123);
    else if(!strcmp(which,"line-corrected"))assert(property("outputPipe","out")&&options.printer_id==123);
    else if(!strcmp(which,"line-tabs"))assert(property("flag\tvalue","x"));
    else assert(property("outputPipe","\"a")&&property("b\"",""));
  } else if(!strcmp(which,"long-input")) {
    strcpy((char *)source,"inputPipe=");memset(source+10,'x',256);source[266]=0;args[0]=wide(0,(const char *)source);
    assert(!nsa_parse_tokens(&options,1,args)&&options.error==206);
  } else if(!strcmp(which,"property-cap")) {
    for(unsigned i=0;i<129;i++) {char name[32];snprintf(name,sizeof(name),"k%u=x",i);args[i]=wide(i,name);}
    assert(!nsa_parse_tokens(&options,129,args)&&options.error==8&&options.count==128);
  } else if(!strcmp(which,"invalid")) {
    assert(!nsa_parse_tokens(NULL,0,NULL)&&!nsa_parse_tokens(&options,257,NULL));
    memset(&options,0,sizeof(options));assert(!nsa_parse_line(&options,NULL,0));
    assert(nsa_parse_tokens(&options,0,NULL));assert(!nsa_parse_tokens(&options,0,NULL)&&options.error==5023);
  } else {
    assert(nsa_parse_tokens(&options,3,args));
    if(!strcmp(which,"tokens-basic"))assert(options.has_input&&options.input_pipe[0]=='i'&&options.printer_id==0x89abcdef&&property("outputPipe","out")&&property("printerid",NULL));
    else if(!strcmp(which,"flags"))assert(property("flag","")&&property("other","")&&options.count==2);
    else if(!strcmp(which,"special-flags"))assert(!options.has_input&&!options.printer_id&&options.count==3&&property("printerid",""));
    else if(!strcmp(which,"empty-key"))assert(!options.has_input&&property("",NULL));
    else if(!strcmp(which,"empty-value"))assert(options.has_input&&!options.input_pipe[0]&&property("outputPipe",""));
    else if(!strcmp(which,"duplicates"))assert(options.count==1&&property("outputPipe","new"));
    else if(!strcmp(which,"first-equals"))assert(property("outputPipe","a=b=c"));
    else if(!strcmp(which,"case"))assert(!options.has_input&&!options.printer_id&&property("InputPipe","in")&&property("Printerid","123"));
    else if(!strcmp(which,"decimal-negative"))assert(options.printer_id==0u-123u);
    else if(!strcmp(which,"decimal-wrap"))assert(!options.printer_id);
    else if(!strcmp(which,"decimal-space"))assert(options.printer_id==123);
    else if(!strcmp(which,"decimal-invalid-duplicate"))assert(options.printer_id==42);
    else assert(!strcmp(which,"single")&&options.has_input&&options.count==0);
  }
done:printf("%s status runtime core passed\n",which);return 0;
}
