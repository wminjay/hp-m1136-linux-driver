/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only the three reviewed x86 LBase lifecycle entry points. This partial DLL
 * is not a drop-in replacement for all exports of Ltwvc15u.dll.
 */
#if !defined(_WIN32) || !defined(_M_IX86)
#error "Reviewed Windows x86 ABI only"
#endif
#include "loader_core.h"

/* Minimal declarations match the documented Win32 ABI, without requiring the
 * Windows SDK to cross-compile. No C runtime, CRT constructor or DllMain work. */
typedef intptr_t (__stdcall *win_proc)(void);
__declspec(dllimport) void * __stdcall LoadLibraryW(const uint16_t *);
__declspec(dllimport) win_proc __stdcall GetProcAddress(void *,const char *);
__declspec(dllimport) int __stdcall FreeLibrary(void *);
_Static_assert(sizeof(void *)==4 && sizeof(uint32_t)==4 && sizeof(uint16_t)==2,"x86 Win32 scalar ABI");
_Static_assert(sizeof(win_proc)==sizeof(lc_symbol),"Win32 procedure address representation");

static struct lc_state state; /* Per-module process-global zero initialization. */
static void *load(void *context,const char *name) {
    uint16_t wide[64];unsigned i=0;(void)context;
    while (name[i] && i<63) {wide[i]=(unsigned char)name[i];i++;}
    if (name[i]) return NULL;
    wide[i]=0;return LoadLibraryW(wide);
}
static lc_symbol resolve(void *context,void *module,const char *name,uint16_t ordinal) {
    (void)context;
    return (lc_symbol)GetProcAddress(module,ordinal?(const char *)(uintptr_t)ordinal:name);
}
static int release(void *context,void *module) {(void)context;return FreeLibrary(module);}
static void vector(void *context,lc_symbol symbol,void *scratch) {
    typedef int (__stdcall *vector_call)(void *);
    (void)context;(void)((vector_call)symbol)(scratch);
}
static const struct lc_backend backend={NULL,load,resolve,release,vector};

uint32_t __cdecl m1136_LoadLibraries(uint32_t primary,uint32_t secondary) {
    return lc_load(&state,&backend,primary,secondary);
}
uint32_t __cdecl m1136_GetLoadedLibraries(void) {return lc_report(&state);}
void __cdecl m1136_UnloadLibraries(uint32_t primary,uint32_t secondary) {
    lc_unload(&state,&backend,primary,secondary);
}
