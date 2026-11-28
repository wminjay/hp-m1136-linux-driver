/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LOADER_CORE_H
#define M1136_LOADER_CORE_H
#include <stddef.h>
#include <stdint.h>

/* Acquired x86 normal-return profile. No SDK algorithms or image structures.
 * Caller serializes all access and supplies a complete, returning backend.
 * Callback exceptions/longjmp, SEH and concurrent calls have no new contract.
 * Symbols are opaque integer addresses until the backend invokes the two
 * reviewed vector callbacks; retained historical slots are never invoked here.
 */
enum { LC_LIBRARIES=38, LC_HANDLES=39, LC_SYMBOLS=1603, LC_CLEARS=1595, LC_VECTOR_SCRATCH=908 };
typedef uintptr_t lc_symbol;
struct lc_state {
    void *handles[LC_HANDLES];
    uint32_t requests[LC_LIBRARIES];
    lc_symbol symbols[LC_SYMBOLS];
};
struct lc_backend {
    void *context;
    void *(*load)(void *,const char *);
    lc_symbol (*resolve)(void *,void *,const char *,uint16_t);
    int (*free)(void *,void *);
    void (*vector)(void *,lc_symbol,void *);
};
struct lc_library_spec {
    const char *name,*handle_slot;
    uint32_t primary,secondary,reported;
    uint16_t binding_start,binding_count,clear_start,clear_count;
};
struct lc_binding_spec { const char *name; uint16_t ordinal,slot,source_handle; };
extern const struct lc_library_spec lc_libraries[LC_LIBRARIES];
extern const struct lc_binding_spec lc_bindings[LC_SYMBOLS];
extern const uint16_t lc_clear_order[LC_CLEARS];
extern const char *const lc_symbol_names[LC_SYMBOLS];
extern const uint16_t lc_vector_library,lc_vector_init,lc_vector_free;

/* Native private API; no original global addresses are exposed or required. */
void lc_initialize(struct lc_state *);
uint32_t lc_report(const struct lc_state *);
uint32_t lc_load(struct lc_state *,const struct lc_backend *,uint32_t,uint32_t);
void lc_unload(struct lc_state *,const struct lc_backend *,uint32_t,uint32_t);
#endif
