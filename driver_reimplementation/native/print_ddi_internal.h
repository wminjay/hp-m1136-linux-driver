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
    uint32_t (*write)(void *,void *,const unsigned char *,uint32_t,uint32_t *);
    uint32_t (*check_abort)(void *,const struct pd_surface *);
    void (*set_error)(void *,uint32_t);
    uint32_t (*begin_document)(void *,void *);
};
/* Backend supplies a static service table. Objects copy it and retain context;
 * the backend context must outlive the PDEV and every document transferred
 * from it by ResetPDEV. Each document retains its original allocator/output
 * context through EndDoc. No process-global printer state.
 */
const struct pd_services *pd_default_services(void);
uint32_t pd_parse_devmode(const unsigned char *,uint32_t,uint32_t,struct pd_config *);
uint32_t pd_read_config(void *,struct pd_config *);
uint32_t pd_dispose(void *); /* Failed deletion retains the live closing object. */
struct pd_document;
struct pd_document *pd_doc_start(const struct pd_services *,void *,const unsigned char *,uint32_t,const uint16_t *,const uint16_t *,const struct pd_surface *);
void pd_doc_delete(struct pd_document *);
uint32_t pd_doc_reset(struct pd_document *,const unsigned char *,uint32_t);
uint32_t pd_doc_ready(struct pd_document *);
uint32_t pd_doc_page_start(struct pd_document *,struct pd_surface *);
uint32_t pd_doc_send(struct pd_document *,const struct pd_surface *);
uint32_t pd_doc_finish(struct pd_document *,uint32_t,const struct pd_surface *);
#endif
