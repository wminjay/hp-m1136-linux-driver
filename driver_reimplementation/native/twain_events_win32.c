/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_events_win32.h"
TWE_IMPORT void *TWE_CALL LoadLibraryW(const uint16_t *);
TWE_IMPORT tw_dsm_entry TWE_CALL GetProcAddress(void *,const char *);
TWE_IMPORT int TWE_CALL FreeLibrary(void *);
static uint16_t notify(void *context,const struct tw_identity *source,const struct tw_identity *application,uint16_t message) {
    (void)context;static const uint16_t name[]={'T','W','A','I','N','_','3','2','.','D','L','L',0};
    void *module=LoadLibraryW(name);if(!module)return TWC_FAILURE;
    tw_dsm_entry entry=GetProcAddress(module,"DSM_Entry");uint16_t result=TWC_FAILURE;
    if(entry)result=entry(source,application,TWC_CONTROL,0,message,NULL);
    (void)FreeLibrary(module);return result;
}
const struct tw_event_backend *tw_events_win32_backend(void) {
    static const struct tw_event_backend backend={NULL,notify,NULL,NULL};return &backend;
}
