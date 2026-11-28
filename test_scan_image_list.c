/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_image_list.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uintptr_t extra(void) {return sizeof(void *)==8?(uintptr_t)UINT64_C(0x123400000000):0;}
static void *token(uint32_t n) {return n?(void *)(extra()+n):NULL;}
static uint32_t id(void *p) {uintptr_t value=(uintptr_t)p;if(p)assert(value>=extra() && value-extra()<=UINT32_MAX);return p?(uint32_t)(value-extra()):0;}
static uint32_t released[64],releases;
static int dispose(void *context,void *image) {(void)context;assert(image && releases<64);released[releases++]=id(image);return 0;}
static void vectors(void) {
    struct sil_list list;void *items[64];uint32_t input[2];assert(!sil_initialize(&list,items,64));
    while(fread(input,1,8,stdin)==8) {
        void *result=NULL;uint32_t cc=0;releases=0;
        switch(input[0]) {
        case 0:assert(!list.count);cc=sil_initialize(&list,items,64);break;
        case 1:cc=sil_add(&list,token(input[1]));break;
        case 2:result=token(0xdeadbeef);cc=sil_get(&list,input[1],&result);break;
        case 3:cc=sil_first(&list,&result);break;
        case 4:cc=sil_pop(&list,&result);break;
        case 5:case 7:cc=sil_reset(&list,dispose,NULL);break;
        case 6:cc=sil_select(&list,(int32_t)input[1]);break;
        default:assert(0);
        }
        uint32_t output[5]={cc,list.count,(uint32_t)list.current,id(result),releases};assert(fwrite(output,4,5,stdout)==5);
        for(uint32_t i=0;i<list.count;i++) {uint32_t value=id(items[i]);assert(fwrite(&value,4,1,stdout)==1);}
        assert(fwrite(released,4,releases,stdout)==releases);
        for(uint32_t i=list.count;i<64;i++)assert(!items[i]);
    }
    assert(feof(stdin) && !ferror(stdin));
}
static unsigned attempts;
static int fail_dispose(void *context,void *image) {(void)context;assert(image);return ++attempts==2;}
static void boundaries(void) {
    struct {unsigned char before[16];struct sil_list list;unsigned char after[16];} guarded;
    struct {unsigned char before[16];void *items[3];unsigned char after[16];} storage;
    memset(&guarded,0xa5,sizeof(guarded));memset(&storage,0xa5,sizeof(storage));struct sil_list *l=&guarded.list;
    assert(sil_initialize(NULL,storage.items,3)==10 && sil_initialize(l,NULL,1)==10 && sil_initialize(l,storage.items,0)==10);
    assert(sil_initialize(l,(void **)l,1)==10 && sil_initialize(l,storage.items,65536)==10);
    assert(!sil_initialize(l,storage.items,3));void *out=token(1);
    assert(!sil_get(l,999,&out) && !out && !sil_pop(l,&out) && !out);
    assert(!sil_add(l,token(1)) && !sil_add(l,NULL) && !sil_add(l,token(3)));struct sil_list saved=*l;void *slots[3];memcpy(slots,storage.items,sizeof(slots));
    assert(sil_add(l,token(4))==2 && !memcmp(l,&saved,sizeof(saved)) && !memcmp(slots,storage.items,sizeof(slots)));
    out=token(0xdeadbeef);assert(sil_get(l,3,&out)==10 && out==token(0xdeadbeef));
    assert(sil_get(l,0,(void **)l)==10 && sil_pop(l,storage.items)==10 && sil_get(l,0,NULL)==10);
    assert(sil_select(l,3)==10 && sil_select(l,-2)==10 && !memcmp(l,&saved,sizeof(saved)));
    assert(!sil_select(l,-1) && !sil_get(l,UINT32_MAX,&out) && !out);
    assert(!sil_reset(l,NULL,NULL) && !l->count && l->current==-1);
    assert(!sil_add(l,token(1)) && !sil_add(l,token(2)) && !sil_add(l,token(3)));
    assert(sil_reset(l,fail_dispose,NULL)==5 && attempts==2 && l->uncertain && l->count==2 && l->current==-1 && storage.items[0]==token(2) && storage.items[1]==token(3));
    saved=*l;assert(sil_reset(l,fail_dispose,NULL)==5 && attempts==2 && !memcmp(l,&saved,sizeof(saved)));
    out=token(5);assert(sil_get(l,0,&out)==5 && out==token(5) && sil_pop(l,&out)==5 && sil_add(l,token(4))==5 && sil_select(l,0)==5);
    for(unsigned i=0;i<16;i++)assert(guarded.before[i]==0xa5 && guarded.after[i]==0xa5 && storage.before[i]==0xa5 && storage.after[i]==0xa5);
    struct sil_list empty;assert(!sil_initialize(&empty,NULL,0) && sil_add(&empty,NULL)==2 && !sil_first(&empty,&out) && !out && !sil_reset(&empty,NULL,NULL));
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);boundaries();puts("scanned image list, ownership, pointer and quarantine boundaries passed; synthetic only");return 0;
}
