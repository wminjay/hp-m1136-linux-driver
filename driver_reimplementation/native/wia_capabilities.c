/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_capabilities.h"
const struct wa_guid wcap_connected={0xa28bbade,0x64b6,0x11d2,{0xa2,0x31,0,0xc0,0x4f,0xa3,0x18,0x09}};
const struct wa_guid wcap_disconnected={0x143e4e83,0x6497,0x11d2,{0xa2,0x31,0,0xc0,0x4f,0xa3,0x18,0x09}};
const struct wa_guid wcap_tree_updated={0xc9859b91,0x4ab2,0x4cd6,{0xa1,0xfc,0x58,0x2e,0xec,0x55,0xe5,0x85}};
const struct wa_guid wcap_synchronize={0x9b26b7b2,0xacad,0x11d2,{0xa0,0x93,0,0xc0,0x4f,0x72,0xdc,0x3c}};
_Static_assert(sizeof(struct wcap_info)==5*sizeof(void *) && offsetof(struct wcap_info,flags)==sizeof(void *) && offsetof(struct wcap_info,name)==2*sizeof(void *),"WIA_DEV_CAP_DRV layout");
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int valid(const struct wcap_state *s) {return s && s->services.allocate && s->services.release && s->services.load_string;}
static void *allocate(struct wcap_state *s,uint32_t n) {return s->services.allocate(s->services.context,n);}
static int drop(struct wcap_state *s,void *p) {
    if(p && s->services.release(s->services.context,p)) {s->blocked=1;return 1;}
    return 0;
}
static int clean_entry(struct wcap_state *s,struct wcap_info *e) {
    if(drop(s,e->guid))return 1;
    e->guid=NULL;
    if(drop(s,e->name))return 1;
    e->name=NULL;
    if(drop(s,e->description))return 1;
    e->description=NULL;
    if(drop(s,e->icon))return 1;
    e->icon=NULL;return 0;
}
static int clean_temporary(struct wcap_state *s) {
    if(s->pending) {
        if(clean_entry(s,s->pending) || drop(s,s->pending))return 1;
        s->pending=NULL;
    }
    if(drop(s,s->scratch))return 1;
    s->scratch=NULL;s->scratch_capacity=0;
    if(drop(s,s->replacement))return 1;
    s->replacement=NULL;return 0;
}
int wcap_close(struct wcap_state *s) {
    if(!valid(s) || s->blocked)return 1;
    if(clean_temporary(s))return 1;
    for(uint32_t i=0;i<s->count;i++)if(clean_entry(s,s->entries+i))return 1;
    if(drop(s,s->entries))return 1;
    s->entries=NULL;s->count=0;return 0;
}
static void copy_text(uint16_t *out,const uint16_t *in) {
    /* Original fixed copy has 260 code units, though allocations have 262.
     * Name/description truncation status is ignored by the original caller. */
    uint32_t i=0;for(;i<259 && in[i];i++)out[i]=in[i];out[i]=0;
}
static int resource(struct wcap_state *s,uint32_t id,uint16_t *out) {
    for(uint32_t limit=1024;limit<65535;limit*=2) {
        if(s->scratch_capacity<limit+1) {
            uint32_t capacity=limit+17;s->replacement=allocate(s,capacity*2);
            if(!s->replacement)return 0;
            /* Both roots stay reachable if the prior buffer cannot be freed. */
            if(s->scratch && drop(s,s->scratch)) {
                return -1;
            }
            s->scratch=s->replacement;s->replacement=NULL;s->scratch_capacity=capacity;
        }
        s->scratch[0]=0;
        int32_t n=s->services.load_string(s->services.context,id,s->scratch,(int32_t)limit);
        s->scratch[limit-1]=0;
        if(n<0 || (uint32_t)n>=limit)return 0;
        if((uint32_t)n<limit-1) {copy_text(out,s->scratch);return 1;}
    }
    return 0;
}
static int32_t append(struct wcap_state *s,const struct wa_guid *guid,uint32_t name,uint32_t description,uint32_t flags) {
    int32_t hr=WA_OUTOFMEMORY;
    s->pending=allocate(s,sizeof(*s->pending));if(!s->pending)return hr;
    zero(s->pending,sizeof(*s->pending));struct wcap_info *e=s->pending;e->flags=flags;
    e->guid=allocate(s,16);if(!e->guid)goto done;
    *e->guid=*guid;
    e->name=allocate(s,524);if(!e->name)goto done;
    zero(e->name,524);
    e->description=allocate(s,524);if(!e->description)goto done;
    zero(e->description,524);
    e->icon=allocate(s,524);if(!e->icon)goto done;
    zero(e->icon,524);
    if(resource(s,name,e->name)<0 || resource(s,description,e->description)<0)return WA_UNEXPECTED;
    const char *icon=flags==1 || flags==2?"sti.dll,-1001":"sti.dll,-2000";
    for(uint32_t i=0;icon[i];i++)e->icon[i]=(unsigned char)icon[i];
    hr=0;
    if(!s->entries) {
        s->entries=allocate(s,10u*sizeof(*s->entries));
        /* The original ignores insertion failure and omits this entry.
         * Release the unlinked children instead of leaking them. */
        if(!s->entries)goto done;
        zero(s->entries,10u*sizeof(*s->entries));
    }
    uint32_t at=s->count;
    if(flags==1 || flags==2) {at=0;for(uint32_t i=s->count;i;i--)s->entries[i]=s->entries[i-1];}
    s->entries[at]=*e;s->count++;
    e->guid=NULL;e->name=NULL;e->description=NULL;e->icon=NULL;
done:
    if(clean_temporary(s))return WA_UNEXPECTED;
    return hr;
}
int32_t wcap_get(struct wcap_state *s,void *item,int32_t flags,int32_t *count,void **out,int32_t *device_error) {
    (void)item;
    if(!valid(s) || !count || !out || !device_error)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    if(!s->count) {
        const struct wa_guid *ids[]={&wcap_connected,&wcap_tree_updated,&wcap_disconnected,&wcap_synchronize};
        const uint32_t names[]={200,204,201,206},descriptions[]={202,205,203,207};
        for(uint32_t i=0;i<4;i++) {int32_t hr=append(s,ids[i],names[i],descriptions[i],i<3?1:0);if(hr<0)return hr;}
    }
    uint32_t mask=(uint32_t)flags&3u,events=0;
    for(uint32_t i=0;i<s->count;i++)if(s->entries[i].flags==1 || s->entries[i].flags==2)events++;
    if(mask==3) {*count=(int32_t)s->count;*out=s->entries;}
    else if(mask==2) {*count=(int32_t)events;*out=s->entries;}
    else if(mask==1) {*count=(int32_t)(s->count-events);*out=s->entries?s->entries+events:NULL;}
    return 0;
}
