/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_DDI_INTERNAL_H
#define M1136_PRINT_DDI_INTERNAL_H
#include "print_ddi.h"
struct pd_config {
    uint32_t flags,marker,kind,width,height,dpi_x,dpi_y;
    int32_t copies;
    uint32_t dm_bytes,private_offset;
    struct pd_gdiinfo caps;
};
struct pd_services {
    void *context;
    void *(*allocate)(void *,uint32_t);
    void (*release)(void *,void *);
    uint32_t (*query_flags)(void *,void *);
    void *(*create_palette)(void *);
    uint32_t (*delete_palette)(void *,void *);
    void *(*create_bitmap)(void *,struct pd_size,int32_t,uint32_t,uint32_t,void *);
    uint32_t (*associate_surface)(void *,void *,void *,uint32_t);
    uint32_t (*delete_surface)(void *,void *);
};
/* Backend supplies a static service table. Objects copy it and retain context;
 * the backend context must outlive the PDEV. No process-global printer state.
 */
const struct pd_services *pd_default_services(void);
uint32_t pd_parse_devmode(const unsigned char *,uint32_t,uint32_t,struct pd_config *);
uint32_t pd_read_config(void *,struct pd_config *);
uint32_t pd_dispose(void *); /* Failed deletion retains the live closing object. */
#endif
