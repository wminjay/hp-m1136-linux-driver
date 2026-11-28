/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_EDIT_ORDER_H
#define M1136_SCAN_EDIT_ORDER_H
#include "twain_core.h"
/* Private owned records, not the original MFC CArray ABI. The complete normal
 * UI has eleven kinds; capacity also permits duplicate imported records. */
enum { TE_CAPACITY=32,TE_KINDS=11,TE_OK=0,TE_MEMORY=2,TE_BADVALUE=10 };
static inline int te_valid(const struct te_list *p) {
    if(!p || p->count>TE_CAPACITY)return 0;
    for(uint32_t i=0;i<p->count;i++)if(p->records[i].kind>=TE_KINDS)return 0;
    return 1;
}
static inline void te_copy(struct te_list *out,const struct te_list *p) {
    out->count=p->count;
    for(unsigned i=0;i<TE_CAPACITY;i++) {out->records[i].kind=p->records[i].kind;out->records[i].value=p->records[i].value;}
}
static inline void te_reset(struct te_list *p) {
    p->count=0;for(unsigned i=0;i<TE_CAPACITY;i++) {p->records[i].kind=0;p->records[i].value=0;}
}
static inline int32_t te_get(const struct te_list *p,uint32_t kind,int32_t fallback) {
    if(!te_valid(p) || kind>=TE_KINDS)return fallback;
    for(uint32_t i=0;i<p->count;i++)if(p->records[i].kind==kind && p->records[i].value!=fallback)return p->records[i].value;
    return fallback;
}
static inline uint16_t te_clear(struct te_list *p,uint32_t kind) {
    if(!te_valid(p) || kind>=TE_KINDS)return TE_BADVALUE;
    uint32_t n=0,count=p->count;
    for(uint32_t i=0;i<count;i++)if(p->records[i].kind!=kind) {p->records[n].kind=p->records[i].kind;p->records[n].value=p->records[i].value;n++;}
    p->count=n;for(;n<count;n++) {p->records[n].kind=0;p->records[n].value=0;}return 0;
}
static inline uint16_t te_add(struct te_list *p,uint32_t kind,int32_t value) {
    if(!te_valid(p) || kind>=TE_KINDS)return TE_BADVALUE;
    if(p->count==TE_CAPACITY)return TE_MEMORY;
    p->records[p->count].kind=kind;p->records[p->count].value=value;p->count++;return 0;
}
static inline uint16_t te_set(struct te_list *p,uint32_t kind,int32_t value,int32_t fallback) {
    if(!te_valid(p) || kind>=TE_KINDS)return TE_BADVALUE;
    if(p->count==TE_CAPACITY && value!=fallback) {
        unsigned found=0;for(unsigned i=0;i<p->count;i++)found|=p->records[i].kind==kind;
        if(!found)return TE_MEMORY;
    }
    (void)te_clear(p,kind);return value==fallback?0:te_add(p,kind,value);
}
static inline uint16_t te_rotate(struct te_list *p,int32_t delta) {
    if(!te_valid(p))return TE_BADVALUE;
    /* Reduce before adding: safe for every int32 input, with no compiler
     * runtime dependency for 64-bit division on the freestanding x86 DS. */
    int32_t turn=(te_get(p,5,0)%36000+delta%36000)%36000;
    if(turn<0) {turn+=36000;}
    if(turn>18000) {turn-=36000;}
    return te_set(p,5,turn,0);
}
static inline uint16_t te_mirror(struct te_list *p) {
    if(!te_valid(p))return TE_BADVALUE;
    struct te_list next;te_copy(&next,p);int32_t angle=te_get(p,5,0);
    uint16_t cc=te_set(&next,1,te_get(p,1,0)?0:1,0);if(cc)return cc;
    int32_t opposite=-(angle%36000);
    cc=te_set(&next,5,opposite<=-18000?opposite+36000:opposite>18000?opposite-36000:opposite,0);
    if(!cc) {te_copy(p,&next);}
    return cc;
}
static inline uint16_t te_orientation(const struct te_list *p,uint16_t *out) {
    if(!te_valid(p) || !out)return TE_BADVALUE;
    int32_t angle=te_get(p,5,0);if(angle%9000)return TE_BADVALUE;
    int32_t q=(angle/9000)%4;if(q<0)q+=4;
    *out=(uint16_t)(q+(te_get(p,1,0)?4:0));return 0;
}
#endif
