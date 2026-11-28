/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_COM_H
#define M1136_WIA_COM_H
#include "wia_services_win32.h"
#define WC_NOINTERFACE ((int32_t)0x80004002u)
#define WC_NOTIMPL ((int32_t)0x80004001u)
#define WC_CLASS_UNAVAILABLE ((int32_t)0x80040111u)
#define WC_NO_AGGREGATION ((int32_t)0x80040110u)
struct wc_unknown;
struct wc_unknown_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add_ref)(void *);
    uint32_t (WA_CALL *release)(void *);
};
struct wc_unknown {const struct wc_unknown_vtable *vt;};
struct wc_factory_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add_ref)(void *);
    uint32_t (WA_CALL *release)(void *);
    int32_t (WA_CALL *create)(void *,struct wc_unknown *,const struct wa_guid *,void **);
    int32_t (WA_CALL *lock)(void *,int32_t);
};
struct wc_factory {const struct wc_factory_vtable *vt;};
struct wc_sti_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add_ref)(void *);
    uint32_t (WA_CALL *release)(void *);
    int32_t (WA_CALL *initialize)(void *,void *,uint32_t,void *);
    int32_t (WA_CALL *capabilities)(void *,void *);
    int32_t (WA_CALL *status)(void *,void *);
    int32_t (WA_CALL *reset)(void *);
    int32_t (WA_CALL *diagnostic)(void *,void *);
    int32_t (WA_CALL *escape)(void *,uint32_t,void *,uint32_t,void *,uint32_t,uint32_t *);
    int32_t (WA_CALL *last_error)(void *,uint32_t *);
    int32_t (WA_CALL *lock)(void *);
    int32_t (WA_CALL *unlock)(void *);
    int32_t (WA_CALL *read_data)(void *,void *,uint32_t *,void *);
    int32_t (WA_CALL *write_data)(void *,void *,uint32_t,void *);
    int32_t (WA_CALL *read_command)(void *,void *,uint32_t *,void *);
    int32_t (WA_CALL *write_command)(void *,void *,uint32_t,void *);
    int32_t (WA_CALL *notification_handle)(void *,void *);
    int32_t (WA_CALL *notification_data)(void *,void *);
    int32_t (WA_CALL *last_error_info)(void *,void *);
};
struct wc_sti {const struct wc_sti_vtable *vt;};
struct wc_wia_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add_ref)(void *);
    uint32_t (WA_CALL *release)(void *);
    int32_t (WA_CALL *initialize)(void *,void *,int32_t,const uint16_t *,const uint16_t *,struct wc_unknown *,struct wc_unknown *,void **,struct wc_unknown **,int32_t *);
    int32_t (WA_CALL *acquire)(void *,void *,int32_t,void *,int32_t *);
    int32_t (WA_CALL *init_properties)(void *,void *,int32_t,int32_t *);
    int32_t (WA_CALL *validate)(void *,void *,int32_t,uint32_t,const struct wa_propspec *,int32_t *);
    int32_t (WA_CALL *write_properties)(void *,void *,int32_t,void *,int32_t *);
    int32_t (WA_CALL *read_properties)(void *,void *,int32_t,uint32_t,const struct wa_propspec *,int32_t *);
    int32_t (WA_CALL *lock)(void *,void *,int32_t,int32_t *);
    int32_t (WA_CALL *unlock)(void *,void *,int32_t,int32_t *);
    int32_t (WA_CALL *analyze)(void *,void *,int32_t,int32_t *);
    int32_t (WA_CALL *error_string)(void *,int32_t,int32_t,uint16_t **,int32_t *);
    int32_t (WA_CALL *command)(void *,void *,int32_t,const struct wa_guid *,void **,int32_t *);
    int32_t (WA_CALL *capabilities)(void *,void *,int32_t,int32_t *,void **,int32_t *);
    int32_t (WA_CALL *delete_item)(void *,void *,int32_t,int32_t *);
    int32_t (WA_CALL *free_context)(void *,int32_t,void *,int32_t *);
    int32_t (WA_CALL *formats)(void *,void *,int32_t,int32_t *,void **,int32_t *);
    int32_t (WA_CALL *pnp)(void *,const struct wa_guid *,const uint16_t *,uint32_t);
    int32_t (WA_CALL *uninitialize)(void *,void *);
};
struct wc_wia {const struct wc_wia_vtable *vt;};
enum {WC_STI_INITIALIZE=3,WC_STI_CAPABILITIES,WC_STI_STATUS,WC_STI_RESET,WC_STI_DIAGNOSTIC,WC_STI_ESCAPE,
    WC_STI_LAST_ERROR,WC_STI_LOCK,WC_STI_UNLOCK,WC_STI_READ_DATA,WC_STI_WRITE_DATA,WC_STI_READ_COMMAND,WC_STI_WRITE_COMMAND,
    WC_STI_NOTIFICATION_HANDLE,WC_STI_NOTIFICATION_DATA,WC_STI_LAST_ERROR_INFO,
    WC_WIA_INITIALIZE=0x103,WC_WIA_ACQUIRE,WC_WIA_INIT_PROPERTIES,WC_WIA_VALIDATE,WC_WIA_WRITE_PROPERTIES,WC_WIA_READ_PROPERTIES,
    WC_WIA_LOCK,WC_WIA_UNLOCK,WC_WIA_ANALYZE,WC_WIA_ERROR_STRING,WC_WIA_COMMAND,WC_WIA_CAPABILITIES,WC_WIA_DELETE,
    WC_WIA_FREE_CONTEXT,WC_WIA_FORMATS,WC_WIA_PNP,WC_WIA_UNINITIALIZE};
/* Backend is copied into each allocation; context outlives every interface.
 * allocate returns fresh storage. deallocate/dispose return zero only after a
 * known release. Failed initialization leaves provider NULL or is quarantined.
 * dispatch consumes borrowed arguments synchronously. External method calls
 * are serialized; WIASERVC's validation callback may synchronously enumerate
 * formats on the same object, using a separate format state. Other backend
 * reentry is unsupported. Only reference counts are independently atomic.
 */
struct wc_backend {
    void *context;
    void *(*allocate)(void *,uint32_t);
    int (*deallocate)(void *,void *);
    int32_t (*initialize)(void *,void **);
    int (*dispose)(void *,void *);
    int32_t (*dispatch)(void *,void *,struct wa_state *,struct wc_wia *,uint32_t,uint32_t,const uintptr_t *);
};
extern const struct wa_guid wc_iid_unknown,wc_iid_factory,wc_iid_sti,wc_iid_wia,wc_clsid;
int32_t wc_get_class_object(const struct wc_backend *,const struct wa_guid *,const struct wa_guid *,void **);
/* Original reports S_OK even with live ordinary references/LockServer calls.
 * An unresolved release is a deliberate exception: S_FALSE prevents unloading.
 * Applications must keep the DLL loaded while any interface remains live.
 */
int32_t wc_can_unload(void);
uint32_t wc_quarantined(void);
#endif
