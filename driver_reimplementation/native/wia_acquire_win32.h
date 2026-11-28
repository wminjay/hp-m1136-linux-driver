/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_ACQUIRE_WIN32_H
#define M1136_WIA_ACQUIRE_WIN32_H
#include "wia_acquire.h"
struct wq_unknown_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add)(void *);uint32_t (WA_CALL *release)(void *);
};
struct wq_unknown {const struct wq_unknown_vtable *vt;};
struct wq_callback_vtable {
    struct wq_unknown_vtable unknown;
    int32_t (WA_CALL *next)(void *,int32_t,const uint16_t *,const uint16_t *,void **);
    int32_t (WA_CALL *message)(void *,int32_t,const struct wq_params *);
};
struct wq_callback {const struct wq_callback_vtable *vt;};
struct wq_stream_vtable {
    struct wq_unknown_vtable unknown;
    void (WA_CALL *unused_read)(void);
    int32_t (WA_CALL *write)(void *,const void *,uint32_t,uint32_t *);
};
struct wq_stream {const struct wq_stream_vtable *vt;};
extern const struct wa_guid wq_callback_iid;
void wq_win32_configure(struct wq_state *);
#endif
