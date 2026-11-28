/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic records and sources. */
#include "scan_edit_order.h"
#include "scan_orientation.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint32_t read32(void) {unsigned char b[4];assert(fread(b,1,4,stdin)==4);return (uint32_t)b[0]|(uint32_t)b[1]<<8|(uint32_t)b[2]<<16|(uint32_t)b[3]<<24;}
static void write32(uint32_t v) {unsigned char b[4]={(unsigned char)v,(unsigned char)(v>>8),(unsigned char)(v>>16),(unsigned char)(v>>24)};assert(fwrite(b,1,4,stdout)==4);}
static void emit(const struct te_list *p) {write32(p->count);for(uint32_t i=0;i<p->count;i++) {write32(p->records[i].kind);write32((uint32_t)p->records[i].value);}}
static int replay(void) {
    assert(read32()==0x31445245);uint32_t count=read32();assert(count && count<=10000);
    for(uint32_t i=0;i<count;i++) {
        struct te_list edits;te_reset(&edits);uint32_t n=read32(),kind=read32();int32_t value=(int32_t)read32(),fallback=(int32_t)read32();assert(n<TE_CAPACITY);
        for(uint32_t j=0;j<n;j++) {uint32_t k=read32();int32_t v=(int32_t)read32();assert(!te_add(&edits,k,v));}
        write32((uint32_t)te_get(&edits,kind,fallback));assert(!te_clear(&edits,kind));emit(&edits);assert(!te_add(&edits,kind,value));emit(&edits);
    }
    assert(getchar()==EOF);return 0;
}
static struct tw_identity app={.id=42},identity={.id=77};
static void initialize(struct tw_source *s) {
    tw_source_initialize(s,NULL,(struct tw_profile){2,150,150});assert(tw_source_enable_scan_settings(s));
    assert(!tw_source_entry(s,&app,1,3,TWC_OPENDS,&identity));assert(s->state==4 && !s->edits.count);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {return replay();}
    assert(argc==1);unsigned groups=0;
    struct te_list edits,saved;te_reset(&edits);assert(te_valid(&edits) && te_get(&edits,6,100)==100);
    assert(!te_add(&edits,2,0) && !te_add(&edits,2,17) && !te_add(&edits,4,51) && !te_add(&edits,2,42));assert(te_get(&edits,2,0)==17);
    assert(!te_set(&edits,2,31,0) && edits.count==2 && edits.records[0].kind==4 && edits.records[1].kind==2 && edits.records[1].value==31);
    assert(!te_set(&edits,2,0,0) && edits.count==1 && !edits.records[1].kind && !edits.records[1].value);groups++;
    te_reset(&edits);for(unsigned i=0;i<TE_CAPACITY;i++)assert(!te_add(&edits,4,(int32_t)i+1));saved=edits;
    assert(te_add(&edits,1,1)==TE_MEMORY && !memcmp(&saved,&edits,sizeof(edits)));
    assert(te_set(&edits,1,1,0)==TE_MEMORY && !memcmp(&saved,&edits,sizeof(edits)));
    assert(te_mirror(&edits)==TE_MEMORY && !memcmp(&saved,&edits,sizeof(edits)));
    assert(!te_set(&edits,4,7,0) && edits.count==1 && edits.records[0].value==7);groups++;
    for(unsigned f=0;f<8;f++) {
        te_reset(&edits);if(f&4)assert(!te_add(&edits,1,1));int32_t angle=(f&3)==3?-9000:(int32_t)(f&3)*9000;if(angle)assert(!te_add(&edits,5,angle));
        for(unsigned j=0;j<4;j++) {
            uint16_t got=99,wanted=99;assert(!te_orientation(&edits,&got) && !so_turn((uint16_t)f,(int16_t)(j%2?-1:1),&wanted));
            assert(got==f && !te_rotate(&edits,j%2?-9000:9000) && !te_orientation(&edits,&got) && got==wanted);
            assert(!te_rotate(&edits,j%2?9000:-9000));
        }
        uint16_t got,wanted;assert(!te_add(&edits,4,17));assert(!so_mirror((uint16_t)f,&wanted) && !te_mirror(&edits) && !te_orientation(&edits,&got) && got==wanted);
        if(angle)assert(edits.records[edits.count-1].kind==5 && edits.records[edits.count-1].value==(angle==18000?18000:-angle));
        assert(!te_mirror(&edits) && !te_orientation(&edits,&got) && got==f && te_get(&edits,4,0)==17);
    }
    te_reset(&edits);assert(!te_rotate(&edits,-18000) && te_get(&edits,5,0)==18000);assert(!te_rotate(&edits,18000) && !edits.count);
    assert(!te_add(&edits,5,INT32_MIN) && !te_rotate(&edits,INT32_MAX) && te_get(&edits,5,0)==-1);
    uint16_t unchanged=99;assert(te_orientation(&edits,&unchanged)==TE_BADVALUE && unchanged==99);assert(!te_mirror(&edits) && te_get(&edits,5,0)==1);groups++;
    edits.count=TE_CAPACITY+1;saved=edits;assert(!te_valid(&edits) && te_get(&edits,2,19)==19 && te_clear(&edits,2)==TE_BADVALUE && te_add(&edits,2,1)==TE_BADVALUE && te_set(&edits,2,1,0)==TE_BADVALUE && te_rotate(&edits,9000)==TE_BADVALUE && te_mirror(&edits)==TE_BADVALUE && !memcmp(&saved,&edits,sizeof(edits)));
    te_reset(&edits);edits.count=1;edits.records[0].kind=TE_KINDS;saved=edits;assert(!te_valid(&edits) && te_clear(&edits,0)==TE_BADVALUE && !memcmp(&saved,&edits,sizeof(edits)));groups++;
    struct tw_source source;initialize(&source);assert(!tw_source_set_scan_edit(&source,2,500) && !tw_source_set_scan_edit(&source,4,-683) && !tw_source_set_scan_orientation(&source,7));
    assert(!tw_source_copy_scan_edits(&source,&edits) && te_get(&edits,2,0)==500 && te_get(&edits,4,0)==-683 && te_get(&edits,1,0)==1 && te_get(&edits,5,0)==-9000);
    struct tw_source snapshot=source;source.brightness=-500;source.contrast=0;source.orientation=2;
    assert(!tw_source_copy_scan_edits(&source,&edits) && te_get(&edits,2,0)==-500 && !te_get(&edits,4,0) && !te_get(&edits,1,0) && te_get(&edits,5,0)==18000);
    assert(snapshot.brightness==500 && snapshot.contrast==-683 && snapshot.orientation==7 && te_get(&snapshot.edits,2,0)==500 && te_get(&snapshot.edits,5,0)==-9000);
    assert(!tw_source_set_scan_edits(&source,&edits));assert(!tw_source_entry(&source,&app,1,3,TWC_CLOSEDS,NULL));assert(!tw_source_entry(&source,&app,1,3,TWC_OPENDS,&identity));assert(!source.edits.count && !source.brightness && !source.contrast && !source.orientation);groups++;
    initialize(&source);assert(!tw_source_set_scan_edit(&source,2,100));saved=source.edits;
    const uint32_t flags[]={0,1,2,3};for(unsigned i=0;i<4;i++) {
        if(flags[i]==0)source.acquiring=1;else if(flags[i]==1)source.async_pending=1;else if(flags[i]==2)source.held=1;else source.uncertain=1;
        assert(tw_source_set_scan_edit(&source,4,100)==TWC_CC_SEQERROR && !memcmp(&saved,&source.edits,sizeof(saved)));
        source.acquiring=source.async_pending=source.held=source.uncertain=0;
    }
    const uint32_t pending[]={6};for(unsigned i=0;i<sizeof(pending)/sizeof(*pending);i++) {
        te_copy(&edits,&saved);assert(!te_add(&edits,pending[i],0));assert(tw_source_set_scan_edits(&source,&edits)==TWC_CC_BADVALUE && !memcmp(&saved,&source.edits,sizeof(saved)));
    }
    assert(!tw_source_set_scan_edit(&source,6,50) && te_get(&source.edits,6,100)==50);
    assert(!tw_source_set_scan_edit(&source,6,100) && !memcmp(&saved,&source.edits,sizeof(saved)));
    assert(tw_source_set_scan_edit(&source,3,1001)==TWC_CC_BADVALUE && !memcmp(&saved,&source.edits,sizeof(saved)));
    assert(!tw_source_set_scan_edit(&source,3,-683) && te_get(&source.edits,3,0)==-683);
    assert(!tw_source_copy_scan_edits(&source,&edits) && te_get(&edits,3,0)==-683);
    assert(!tw_source_set_scan_edit(&source,3,0) && !memcmp(&saved,&source.edits,sizeof(saved)));
    te_reset(&edits);assert(!te_add(&edits,2,1001));assert(tw_source_set_scan_edits(&source,&edits)==TWC_CC_BADVALUE && !memcmp(&saved,&source.edits,sizeof(saved)));
    assert(tw_source_set_scan_edit(&source,TE_KINDS,1)==TWC_CC_BADVALUE && !memcmp(&saved,&source.edits,sizeof(saved)));groups++;
    assert(groups==6);puts("6 owned edit record, order, capacity, orientation, lifecycle and atomicity groups passed; synthetic only");return 0;
}
