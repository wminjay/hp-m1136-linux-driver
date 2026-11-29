/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_RAW_H
#define M1136_IMAGE_FILTER_RAW_H
#include "image_filter_com.h"
enum {IFR_RAW_TO_BMP=1,IFR_BMP_TO_RAW=2};
enum {IFR_SCAN_MAX_ROW=100000,IFR_BMP_HEADER=54,IFR_BMP_MAX_PALETTE=1024};
struct ifr_scan_layout {
    uint32_t x_dpi,y_dpi,width,height,stride,size,datatype,line_order;
    uint32_t depth,photo,bmp_stride,bmp_size;
    uint32_t x_ppm,y_ppm,palette_size;
};
/* Header buffers: RAW80 and BMP54. Known original header quirks are retained;
 * positive dimensions, 24-bit uncompressed BMP and numeric bounds are checked.
 * Modes retain the original x87 exact product versus SSE float rounding.
 */
int32_t ifr_header(uint32_t,uint32_t,const unsigned char *,unsigned char *);
/* Packed, uncompressed RGB/BGR, Gray8 and 1-bit grayscale from the flatbed. */
int32_t ifr_scan_to_bmp(const unsigned char *,unsigned char *,struct ifr_scan_layout *);
int32_t ifr_scan_read_bmp(const unsigned char *,struct ifr_scan_layout *);
void ifr_scan_encode_bmp(const struct ifr_scan_layout *,unsigned char *,int);
int32_t ifr_scan_rendered(const unsigned char *,struct ifr_scan_layout *,int32_t);
void ifr_scan_encode_raw(const struct ifr_scan_layout *,unsigned char *);
/* Synchronous, fresh/clean job. Failed writes are not retried. A blocked job
 * retains resources/references; keep it and the containing module resident.
 * The allocator returns zero only after freeing, and remains valid on failure.
 */
int32_t ifc_process_job(const struct ifc_services *,struct ifc_job *,const struct imf_request *,const struct ifc_guid *,struct imf_stream *,struct imf_stream *);
int32_t ifc_process_preview(const struct ifc_services *,struct ifc_job *,const struct imf_request *,const struct ifc_guid *,struct imf_stream *,struct ifc_callback *,const uint16_t *,const uint16_t *);
#endif
