/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_HARDWARE_H
#define M1136_WIA_HARDWARE_H
#include "wia_properties.h"
struct wh_services {
    void *context;
    int32_t (*open_key)(void *,void *,void **);
    int32_t (*query)(void *,void *,const uint16_t *,uint32_t *,void *,uint32_t *);
    int32_t (*close_key)(void *,void *);
    uint32_t (*windows_directory)(void *,uint16_t *,uint32_t);
    int (*append_path)(void *,uint16_t *,const uint16_t *);
    int32_t (*port_name)(void *,void *,uint16_t *,uint32_t);
    int32_t (*open_file)(void *,const uint16_t *,void **);
    int32_t (*create_event)(void *,void **);
    int (*close_handle)(void *,void *);
};
/* Fresh zero state; serialized, non-reentrant. No I/O is submitted here.
 * Control/key inputs are borrowed for the call only. Output handles are owned;
 * close failures keep them and permanently block the state without retry. */
struct wh_state {
    struct wh_services services;
    void *module,*key,*file,*events[3];
    uint16_t storage[260],port[260];
    uint32_t resolutions[20],resolution_count,adf,scroll_feeder_only,ready,blocked,acquiring;
};
int32_t wh_initialize(struct wh_state *,void *,uint32_t,void *,void *);
int wh_close(struct wh_state *);
#endif
