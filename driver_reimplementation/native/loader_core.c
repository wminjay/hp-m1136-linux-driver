/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent controller; generated include contains reviewed interface facts.
 */
#include "loader_core.h"
#include "loader_tables.inc"

void lc_initialize(struct lc_state *s) {
    for (unsigned i=0;i<LC_HANDLES;i++) s->handles[i]=NULL;
    for (unsigned i=0;i<LC_LIBRARIES;i++) s->requests[i]=0;
    for (unsigned i=0;i<LC_SYMBOLS;i++) s->symbols[i]=0;
}
static int selected(const struct lc_library_spec *p,uint32_t primary,uint32_t secondary) {
    return (primary&p->primary)!=0 && (!p->secondary || (secondary&p->secondary)!=0);
}
uint32_t lc_report(const struct lc_state *s) {
    uint32_t bits=0;
    for (unsigned i=0;i<LC_LIBRARIES;i++) if (s->handles[i]) bits|=lc_libraries[i].reported;
    if (s->handles[38]) bits|=UINT32_C(0x20000);
    return bits;
}
uint32_t lc_load(struct lc_state *s,const struct lc_backend *b,uint32_t primary,uint32_t secondary) {
    for (unsigned i=0;i<LC_LIBRARIES;i++) {
        const struct lc_library_spec *p=&lc_libraries[i];
        if (!selected(p,primary,secondary)) continue;
        s->requests[i]++; /* Unsigned request count, including failed loads. */
        if (s->handles[i]) continue;
        s->handles[i]=b->load(b->context,p->name);
        if (!s->handles[i]) continue;
        for (unsigned j=p->binding_start;j<p->binding_start+p->binding_count;j++) {
            const struct lc_binding_spec *f=&lc_bindings[j];
            /* Two image-effect lookups deliberately use the image-core handle,
             * including NULL when the core was not requested/available. */
            s->symbols[f->slot]=b->resolve(b->context,s->handles[f->source_handle],f->name,f->ordinal);
        }
    }
    if (s->handles[lc_vector_library] && s->symbols[lc_vector_init] && s->symbols[lc_vector_free]) {
        union { uint32_t alignment; unsigned char bytes[LC_VECTOR_SCRATCH]; } scratch;
        /* Preserve the original uninitialized 908-byte object's identity and
         * lifetime. No guessed layout, zero fill or return-value interpretation. */
        b->vector(b->context,s->symbols[lc_vector_init],scratch.bytes);
        b->vector(b->context,s->symbols[lc_vector_free],scratch.bytes);
    }
    return lc_report(s);
}
void lc_unload(struct lc_state *s,const struct lc_backend *b,uint32_t primary,uint32_t secondary) {
    for (unsigned i=0;i<LC_LIBRARIES;i++) {
        const struct lc_library_spec *p=&lc_libraries[i];
        if (!selected(p,primary,secondary)) continue;
        s->requests[i]--; /* Zero wraps; no clamp or implicit repair. */
        if (!s->handles[i] || s->requests[i]) continue;
        for (unsigned j=p->clear_start;j<p->clear_start+p->clear_count;j++) s->symbols[lc_clear_order[j]]=0;
        (void)b->free(b->context,s->handles[i]);
        s->handles[i]=NULL; /* Clear only after the backend returned. */
    }
}
