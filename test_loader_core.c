/* SPDX-License-Identifier: GPL-2.0-or-later
 * Native lifetime/array checks with synthetic callbacks only, no DLL access.
 */
#include "loader_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

struct fixture {
    struct lc_state state;
    unsigned char tokens[LC_LIBRARIES],available[LC_LIBRARIES];
    unsigned loads,resolves,frees,vectors,next_binding;
    int omit_init,omit_free;
    void *scratch;
};
static void *load(void *opaque,const char *name) {
    struct fixture *f=opaque;
    for (unsigned i=0;i<LC_LIBRARIES;i++) if (!strcmp(name,lc_libraries[i].name)) {
        f->loads++;f->next_binding=lc_libraries[i].binding_start;
        return f->available[i]?&f->tokens[i]:NULL;
    }
    assert(!"unexpected library");return NULL;
}
static lc_symbol resolve(void *opaque,void *module,const char *name,uint16_t ordinal) {
    struct fixture *f=opaque;assert(f->next_binding<LC_SYMBOLS);
    const struct lc_binding_spec *b=&lc_bindings[f->next_binding++];
    f->resolves++;assert(module==f->state.handles[b->source_handle]);
    assert(ordinal==b->ordinal && ((name && b->name && !strcmp(name,b->name)) || (!name && !b->name)));
    if (!module || (b->slot==lc_vector_init && f->omit_init) || (b->slot==lc_vector_free && f->omit_free)) return 0;
    return b->slot+1u;
}
static int release(void *opaque,void *handle) {
    struct fixture *f=opaque;
    for (unsigned i=0;i<LC_LIBRARIES;i++) if (handle==&f->tokens[i]) {
        const struct lc_library_spec *p=&lc_libraries[i];
        assert(f->state.handles[i]==handle && f->state.requests[i]==0);
        for (unsigned j=p->clear_start;j<p->clear_start+p->clear_count;j++) assert(f->state.symbols[lc_clear_order[j]]==0);
        f->frees++;return 0; /* Ignored FALSE, not an OS unload claim. */
    }
    assert(!"unexpected free");return 0;
}
static void vector(void *opaque,lc_symbol symbol,void *scratch) {
    struct fixture *f=opaque;f->vectors++;
    if (symbol==lc_vector_init+1u) {
        assert(!f->scratch);f->scratch=scratch;memset(scratch,0x5a,LC_VECTOR_SCRATCH);
    } else {
        assert(symbol==lc_vector_free+1u && f->scratch==scratch);
        for (unsigned i=0;i<LC_VECTOR_SCRATCH;i++) assert(((unsigned char *)scratch)[i]==0x5a);
        f->scratch=NULL;
    }
}
static void initialize(struct fixture *f) {
    memset(f,0,sizeof(*f));memset(&f->state,0xa5,sizeof(f->state));lc_initialize(&f->state);
    for (unsigned i=0;i<LC_LIBRARIES;i++) f->available[i]=1;
    for (unsigned i=0;i<LC_HANDLES;i++) assert(f->state.handles[i]==NULL);
    for (unsigned i=0;i<LC_LIBRARIES;i++) assert(f->state.requests[i]==0);
    for (unsigned i=0;i<LC_SYMBOLS;i++) assert(f->state.symbols[i]==0);
}
int main(void) {
    struct fixture f;struct lc_backend b={&f,load,resolve,release,vector};unsigned cases=0;
    initialize(&f);lc_load(&f.state,&b,UINT32_MAX,UINT32_MAX);
    assert(f.loads==38 && f.resolves==1603 && f.vectors==2 && !f.scratch);
    lc_load(&f.state,&b,UINT32_MAX,UINT32_MAX);
    assert(f.loads==38 && f.resolves==1603 && f.vectors==4);
    lc_unload(&f.state,&b,UINT32_MAX,UINT32_MAX);assert(!f.frees);
    lc_unload(&f.state,&b,UINT32_MAX,UINT32_MAX);assert(f.frees==38 && lc_report(&f.state)==0);
    unsigned retained=0;for (unsigned i=0;i<LC_SYMBOLS;i++) retained+=(f.state.symbols[i]!=0);
    assert(retained==8);cases++;

    for (unsigned bit=0;bit<32;bit++) for (unsigned option=0;option<11;option++) {
        static const uint32_t options[]={0,1,2,4,8,16,32,64,128,255,256};
        initialize(&f);uint32_t primary=UINT32_C(1)<<bit,secondary=options[option],expected=0;unsigned chosen=0;
        for (unsigned i=0;i<LC_LIBRARIES;i++) {
            const struct lc_library_spec *p=&lc_libraries[i];
            if ((primary&p->primary) && (!p->secondary || (secondary&p->secondary))) {expected|=p->reported;chosen++;}
        }
        assert(lc_load(&f.state,&b,primary,secondary)==expected && f.loads==chosen);
        lc_unload(&f.state,&b,primary,secondary);assert(f.frees==chosen && lc_report(&f.state)==0);cases++;
    }
    initialize(&f);memset(f.available,0,sizeof(f.available));lc_load(&f.state,&b,UINT32_MAX,255);
    assert(f.loads==38 && !f.resolves && !f.vectors);
    for (unsigned i=0;i<LC_LIBRARIES;i++) assert(f.state.requests[i]==1);
    lc_unload(&f.state,&b,UINT32_MAX,255);assert(!f.frees);cases++;

    initialize(&f);lc_unload(&f.state,&b,1,0);assert(f.state.requests[0]==UINT32_MAX);
    lc_load(&f.state,&b,1,0);assert(f.state.requests[0]==0 && f.state.handles[0]);
    lc_unload(&f.state,&b,1,0);assert(f.state.requests[0]==UINT32_MAX && !f.frees);
    f.state.requests[0]=1;lc_unload(&f.state,&b,1,0);assert(f.frees==1);cases++;

    initialize(&f);assert(lc_load(&f.state,&b,UINT32_C(8)|UINT32_C(0x200000),8)==0 && f.loads==2);
    f.state.handles[38]=&f;assert(lc_report(&f.state)==0x20000);
    lc_unload(&f.state,&b,UINT32_MAX,255);assert(lc_report(&f.state)==0x20000);cases++;

    for (unsigned missing=0;missing<2;missing++) {
        initialize(&f);f.omit_init=!missing;f.omit_free=(int)missing;
        lc_load(&f.state,&b,0x4000,0);assert(!f.vectors);
        lc_unload(&f.state,&b,0x4000,0);assert(f.frees==1);cases++;
    }
    assert(cases==358);
    printf("358 native loader cases passed; synthetic callbacks only\n");return 0;
}
