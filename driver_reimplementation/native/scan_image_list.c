/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_image_list.h"
static int range(const void *p,size_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,size_t n,const void *b,size_t m) {return n && m && (uintptr_t)a<(uintptr_t)b+m && (uintptr_t)b<(uintptr_t)a+n;}
static uint16_t valid(const struct sil_list *l) {
    if(!range(l,sizeof(*l)) || l->capacity>65535 || l->count>l->capacity || l->current< -1 ||
       (l->current>=0 && (uint32_t)l->current>=l->count))return 10;
    size_t n=(size_t)l->capacity*sizeof(void *);
    if((n && (!range(l->items,n) || overlap(l,sizeof(*l),l->items,n))) || (!n && l->items))return 10;
    return l->uncertain?5:0;
}
static uint16_t output(const struct sil_list *l,void **out) {
    uint16_t cc=valid(l);if(cc)return cc;
    return !range(out,sizeof(*out)) || overlap(out,sizeof(*out),l,sizeof(*l)) ||
        overlap(out,sizeof(*out),l->items,(size_t)l->capacity*sizeof(void *))?10:0;
}
uint16_t sil_initialize(struct sil_list *l,void **items,uint32_t capacity) {
    if(!range(l,sizeof(*l)) || capacity>65535)return 10;
    size_t n=(size_t)capacity*sizeof(void *);
    if((n && (!range(items,n) || overlap(l,sizeof(*l),items,n))) || (!n && items))return 10;
    for(uint32_t i=0;i<capacity;i++)items[i]=NULL;
    *l=(struct sil_list){items,0,capacity,-1,0};return 0;
}
uint16_t sil_add(struct sil_list *l,void *image) {
    uint16_t cc=valid(l);if(cc)return cc;if(l->count==l->capacity)return 2;
    l->items[l->count++]=image;l->current++;return 0;
}
uint16_t sil_get(const struct sil_list *l,uint32_t index,void **out) {
    uint16_t cc=output(l,out);if(cc)return cc;
    if(index==UINT32_MAX)index=(uint32_t)l->current;
    if(!l->count || index==UINT32_MAX) {*out=NULL;return 0;}
    if(index>=l->count)return 10;
    *out=l->items[index];return 0;
}
uint16_t sil_first(const struct sil_list *l,void **out) {
    uint16_t cc=output(l,out);if(cc)return cc;*out=l->count?l->items[0]:NULL;return 0;
}
uint16_t sil_select(struct sil_list *l,int32_t index) {
    uint16_t cc=valid(l);if(cc)return cc;
    if(index< -1 || (index>=0 && (uint32_t)index>=l->count))return 10;
    l->current=index;return 0;
}
uint16_t sil_pop(struct sil_list *l,void **out) {
    uint16_t cc=output(l,out);if(cc)return cc;
    *out=l->count?l->items[0]:NULL;
    if(l->count) {for(uint32_t i=1;i<l->count;i++)l->items[i-1]=l->items[i];l->items[--l->count]=NULL;}
    l->current=l->current<1?-1:l->current-1;return 0;
}
uint16_t sil_reset(struct sil_list *l,int (*dispose)(void *,void *),void *context) {
    uint16_t cc=valid(l);if(cc)return cc;l->current=-1;
    while(l->count) {
        if(l->items[0] && dispose && dispose(context,l->items[0])) {l->uncertain=1;return 5;}
        /* The callback may have freed the image. Retire its slot without
         * loading that pointer again through the ownership-transfer API. */
        for(uint32_t i=1;i<l->count;i++)l->items[i-1]=l->items[i];
        l->items[--l->count]=NULL;
    }
    return 0;
}
