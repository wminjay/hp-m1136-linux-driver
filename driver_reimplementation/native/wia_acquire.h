/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_ACQUIRE_H
#define M1136_WIA_ACQUIRE_H
#include "wia_hardware.h"
#include "wia_services_win32.h"
#include "scanner_capture_port_win32.h"
struct wq_transfer {
    int32_t size,width,lines,depth,xres,yres,compression;struct wa_guid format;int32_t tymed;
    intptr_t file;int32_t offset,buffer_size,active_buffer,buffers;void *base,*buffer;
    int32_t data_callback,class_buffer;intptr_t client;void *callback;
    int32_t image_size,header_size,item_size,row_bytes,page,ifd,previous_ifd;
};
struct wq_params {int32_t message,percent;uint64_t transferred;int32_t error;};
struct wq_services {
    void *context;void *(*allocate)(void *,uint32_t);int (*release)(void *,void *);
    int32_t (*category)(void *,void *,struct wa_guid *);
    int32_t (*read_multiple)(void *,void *,uint32_t,const struct wa_propspec *,struct wa_variant *);
    int32_t (*clear)(void *,struct wa_variant *);
    int32_t (*read_long)(void *,void *,uint32_t,int32_t *);
    int32_t (*write_long)(void *,void *,uint32_t,int32_t);
    int32_t (*read_string)(void *,void *,uint32_t,uint16_t **);
    void (*free_string)(void *,uint16_t *);
    int32_t (*query_callback)(void *,void *,void **);
    int32_t (*next_stream)(void *,void *,const uint16_t *,const uint16_t *,void **);
    int32_t (*message)(void *,void *,const struct wq_params *);
    int32_t (*write)(void *,void *,const void *,uint32_t,uint32_t *);
    int (*release_interface)(void *,void *);
    int (*capture)(struct cp_state **,const struct cp_request *,struct cp_page *,struct cp_result *,cp_callback,void *);
    int (*release_capture)(struct cp_state **);
};
struct wq_work;
/* Fresh storage; serialized non-reentrant methods. Publishing callbacks borrow
 * arrays/buffers synchronously. Unresolved cleanup permanently retains the
 * workspace and blocks both this state and the borrowed hardware state. */
struct wq_state {struct wq_services services;struct wq_work *work;struct wh_state *hardware;uint32_t blocked;};
int32_t wq_acquire(struct wq_state *,struct wh_state *,void *,int32_t,struct wq_transfer *,int32_t *);
int wq_close(struct wq_state *);
#endif
