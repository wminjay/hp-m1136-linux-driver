/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bound physical acquisition adapter. Not part of the old unbound test DS.
 */
#include "scanner_capture_win32.h"
#include "scan_output_scale.h"
#include "scan_shrink.h"
#include "scanner_acquire.h"
#include "scanner_usb_win32.h"
#include "scanner_win32_api.h"
#include "twain_dib.h"
#include "twain_resample.h"
#include "scan_contrast.h"
#include "scan_indexed_frame.h"
#include "scan_edit_pipeline.h"
#include "twain_color.h"
#include "scan_color_edit.h"
#include "scan_edit_color.h"
#include "scan_edit_order.h"
#include "scan_crop.h"
SW_IMPORT uint32_t SW_CALL GetTickCount(void);
struct capture_work {
    void *heap;
    unsigned char *frame,*source,*pixels,*oriented,*edit_work;
    uint32_t borrowed_frame;
};
static struct {
    struct capture_work buffers,processing;
    struct sw_context *device;
    struct sw_path path,other;
    struct sw_result native;
    struct ac_state engine;
    uint32_t started,quarantined,page_held;
    unsigned char incoming[65536];
} capture;
static uint32_t elapsed(void) {return GetTickCount()-capture.started;}
static int acquisition_cancelled(const struct tw_source *s) {
    return s->acquire_control.cancelled && s->acquire_control.cancelled(s->acquire_control.context);
}
static void progress(const struct tw_source *s,uint16_t phase,uint32_t done,uint32_t total) {
    if(s->acquire_control.progress)s->acquire_control.progress(s->acquire_control.progress_context,phase,done,total);
}
static int free_work(struct capture_work *work) {
    unsigned char **buffers[5]={&work->frame,&work->source,&work->pixels,&work->oriented,&work->edit_work};
    for(unsigned i=0;i<5;i++)if(*buffers[i]) {
        if(i==0 && work->borrowed_frame) {work->frame=NULL;continue;}
        if(!HeapFree(work->heap,0,*buffers[i])) {capture.quarantined=1;return 0;}
        *buffers[i]=NULL;
    }
    work->borrowed_frame=0;return 1;
}
static int free_buffers(void) {return free_work(&capture.processing) && free_work(&capture.buffers);}
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *a,const void *b,size_t n) {unsigned char *x=a;const unsigned char *y=b;for(size_t i=0;i<n;i++)x[i]=y[i];}
static int close_device(void) {
    if(capture.device && sw_close(&capture.device,&capture.native)!=SW_OK) {capture.quarantined=1;return 0;}
    return 1;
}
static uint16_t acquisition_failed(struct tw_page *page,uint16_t condition) {
    if(capture.engine.ownership || capture.engine.job_possible)capture.quarantined=1;
    else (void)close_device();
    if(!capture.quarantined)(void)free_buffers();
    if(capture.quarantined)page->lease=&capture; /* Preserve unresolved ownership in TWAIN. */
    return condition;
}
static int settle(int result) {
    uint64_t deadline=ac_deadline(&capture.engine);
    while(result==SW_PENDING && elapsed()<deadline)result=sw_poll(capture.device,100,&capture.native);
    if(result==SW_PENDING) {
        /* Cancel only this private handle's single request, then establish its
         * completion before allowing close or release of owned memory. */
        (void)sw_cancel(capture.device,&capture.native);
        uint32_t start=elapsed();
        do {result=sw_poll(capture.device,100,&capture.native);}while(result==SW_PENDING && elapsed()-start<5000);
    }
    if(result==SW_PENDING)capture.quarantined=1;
    return result;
}
static uint16_t render_page(struct capture_work *work,struct tw_source *owner,const struct tw_scan_request *request,
    struct tw_page *page,uint32_t width,uint32_t height,uint32_t stride,uint32_t bytes) {
    struct tw_rect_mils normalized={0,0,0,0};owner->preview_region_valid=0;
    struct te_list edits;struct ce_levels levels;
    uint16_t condition=tw_source_copy_scan_edits(owner,&edits);if(condition)return condition;
    condition=ce_read(&edits,(uint16_t)request->pixel_type,&levels);if(condition)return condition;
    uint32_t selector=owner->palette_selector;
    progress(owner,0x6ad,0,0);
    if(owner->settings_job==TWC_SETTINGS_PREVIEW) {
        /* PreviewScan temporarily selects the full flatbed. EndPage centers
         * horizontal excess, normalizes the vertical origin, and first
         * SetupSelectedImagePreview crops that master before fit/color edits.
         * Hidden flatbed transfers do not take this UI crop branch. */
        const struct sc_crop_rect defaults={0,0,8500,11690};struct sc_crop_rect region;struct sc_crop_plan plan;
        const struct tw_page input={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,(uint16_t)request->pixel_type};
        condition=sc_crop_receiver(width,height,request->dpi,&defaults,&region);
        if(!condition)condition=sc_crop_mils_plan(&input,&region,&plan);
        if(condition)return condition;
        normalized=(struct tw_rect_mils){0,0,(uint32_t)(region.right-region.left),(uint32_t)(region.bottom-region.top)};
        if(plan.copy) {
            struct tw_page cropped;condition=sc_crop_pixels(&input,&plan.pixels,work->pixels,request->pixel_capacity,&cropped);
            if(condition)return condition;
            width=cropped.width;height=cropped.height;stride=cropped.stride;bytes=cropped.bytes;
        }
    }
    struct tw_palette palette;unsigned palette_ready=0;
    if(request->pixel_type>=2 && (levels.invert==1 || levels.red || levels.green || levels.blue)) {
        const struct tw_page rgb={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,2};
        if(ce_apply_rgb(&rgb,&levels,work->pixels,request->pixel_capacity))return TWC_CC_OPERATIONERROR;
    }
    if(request->pixel_type==3) {
        /* Identity ColorRes reads system colors at conversion time, separately
         * from the earlier EnableDS cache initializer. Never borrow that old
         * snapshot across acquisition. This bounded stack object is transient. */
        struct tw_palette_system system;system.reserved=0;
        if(selector==1004 && owner->palette8_system_backend.read &&
           (owner->palette8_system_backend.read(owner->palette8_system_backend.context,&system) || system.reserved>256))
            return TWC_CC_OPERATIONERROR;
        /* The indexed constructor consumes BGR24. The work pixels are either
         * a settled legacy page or an independent copy of a completed page. */
        for(uint32_t y=0;y<height;y++) {
            unsigned char *row=work->pixels+(size_t)y*stride;
            if(tw_color_swap24(row,width,row,stride))return TWC_CC_OPERATIONERROR;
        }
        if(si_convert(work->pixels,bytes,width,height,stride,selector,
           selector==1004?&system:NULL,work->pixels,request->pixel_capacity,&palette,work->frame,request->frame_capacity) ||
           tw_source_palette8_conversion(owner,&palette))return TWC_CC_OPERATIONERROR;
        stride=width;bytes=stride*height;
        palette_ready=1;
        if(request->brightness) {
            unsigned char table[256];
            if(tw_brightness_table(2,request->xfer_mech,request->brightness,table))return TWC_CC_OPERATIONERROR;
            for(uint32_t i=0;i<palette.count;i++)for(unsigned c=0;c<3;c++)palette.colors[i][c]=table[palette.colors[i][c]];
        }
    } else if(request->pixel_type==0) {
        if(levels.invert==1)for(uint32_t i=0;i<bytes;i++)work->pixels[i]=(unsigned char)(255-work->pixels[i]);
        const struct tw_page gray={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,1};
        uint16_t threshold=0;
        if(tw_brightness_threshold(request->brightness,&threshold) ||
           tw_bw_pack_gray(&gray,work->pixels,request->pixel_capacity,threshold))
            return TWC_CC_OPERATIONERROR;
        stride=(((width+7)/8)+3)&~3u;bytes=stride*height;
    } else if(request->pixel_type==1 && (levels.invert==1 || (request->brightness && request->xfer_mech!=2))) {
        palette.count=256;palette_ready=1;unsigned char table[256];
        if(tw_brightness_table(1,request->xfer_mech,request->brightness,table))return TWC_CC_OPERATIONERROR;
        for(unsigned i=0;i<256;i++) {
            unsigned base=levels.invert==1?255-i:i;
            unsigned char value=request->xfer_mech==2?(unsigned char)base:table[base];
            palette.colors[i][0]=palette.colors[i][1]=palette.colors[i][2]=value;palette.colors[i][3]=0;
        }
        if(request->xfer_mech==2 && request->brightness) {
            const struct tw_page gray={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,1};
            if(tw_brightness_apply(&gray,work->pixels,request->pixel_capacity,request->brightness,2))return TWC_CC_OPERATIONERROR;
        }
    } else if(request->brightness) {
        const struct tw_page color={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,(uint16_t)request->pixel_type};
        if(tw_brightness_apply(&color,work->pixels,request->pixel_capacity,request->brightness,request->xfer_mech))
            return TWC_CC_OPERATIONERROR;
    }
    uint32_t pixel_capacity=request->pixel_capacity;
    struct os_extent scaled;condition=os_plan(width,height,request->dpi,request->output_dpi,te_get(&edits,6,100),&scaled);
    if(condition)return condition;
    if(scaled.resize) {
        uint32_t workspace=0;
        unsigned indexed=request->pixel_type==3 || (request->pixel_type==1 && palette_ready);
        const struct tw_page input={work->pixels,&capture,bytes,width,height,stride,request->dpi,request->dpi,(uint16_t)(indexed?3:request->pixel_type)};
        width=scaled.width;height=scaled.height;
        int shrinking=width<=input.width && height<=input.height;
        if(!shrinking && (width<input.width || height<input.height))return TWC_CC_BADVALUE;
        if(ss_output(width,height,input.pixel_type,&stride,&bytes) || stride>16384 || bytes>request->source_capacity)
            return TWC_CC_LOWMEMORY;
        condition=shrinking?ss_workspace(input.width,width,input.pixel_type,&workspace):
            indexed?si_enlarge_workspace(input.width,width,&workspace):
            tw_scan_enlarge_workspace(input.width,width,input.pixel_type,&workspace);
        if(condition || workspace>request->frame_capacity)return TWC_CC_LOWMEMORY;
        /* Reuse this page's source workspace for the result and its frame
         * workspace as scratch. Stream work never owns raw receive pixels. */
        condition=shrinking?ss_resize(&input,indexed?&palette:NULL,width,height,work->source,request->source_capacity,work->frame,request->frame_capacity):
            indexed?si_enlarge(&input,&palette,width,height,work->source,request->source_capacity,work->frame,request->frame_capacity):
            tw_scan_enlarge(&input,width,height,work->source,request->source_capacity,work->frame,request->frame_capacity);
        if(condition)
            return TWC_CC_OPERATIONERROR;
        unsigned char *old=work->pixels;work->pixels=work->source;work->source=old;
        pixel_capacity=request->source_capacity;
    }
    /* Keep geometry and palette-aware spatial processing interleaved with
     * color edits. A prior palette edit changes the next sharpening pass. */
    if(request->pixel_type!=2 && ec_has(&edits) && !palette_ready) {
        palette.count=request->pixel_type==0?2:256;
        for(uint32_t i=0;i<palette.count;i++) {
            unsigned char value=(unsigned char)(request->pixel_type==0?255*i:i);
            palette.colors[i][0]=palette.colors[i][1]=palette.colors[i][2]=value;palette.colors[i][3]=0;
        }
        palette_ready=1;
    }
    if(acquisition_cancelled(owner)) {
        return TWC_ACQUIRE_CANCEL;
    }
    const struct tw_page input={work->pixels,&capture,bytes,width,height,stride,request->output_dpi,request->output_dpi,(uint16_t)request->pixel_type};
    struct ep_layout edit_plan;condition=ep_plan(&input,palette_ready?&palette:NULL,&edits,&edit_plan);
    if(condition)return condition;
    if(edit_plan.capacity>pixel_capacity) {
        work->oriented=HeapAlloc(work->heap,0,edit_plan.capacity);
        if(!work->oriented)return TWC_CC_LOWMEMORY;
    }
    if(edit_plan.workspace) {
        work->edit_work=HeapAlloc(work->heap,0,edit_plan.workspace);
        if(!work->edit_work)return TWC_CC_LOWMEMORY;
    }
    struct tw_page edited;condition=ep_apply(&input,palette_ready?&palette:NULL,&edits,work->oriented?work->oriented:work->pixels,
        work->oriented?edit_plan.capacity:pixel_capacity,work->edit_work,edit_plan.workspace,&edited);
    if(condition)return condition;
    if(work->edit_work) {
        if(!HeapFree(work->heap,0,work->edit_work)) {capture.quarantined=1;return TWC_CC_OPERATIONERROR;}
        work->edit_work=NULL;
    }
    if(work->oriented) {
        if(!HeapFree(work->heap,0,work->pixels)) {capture.quarantined=1;return TWC_CC_OPERATIONERROR;}
        work->pixels=work->oriented;work->oriented=NULL;
    }
    if(acquisition_cancelled(owner))return TWC_ACQUIRE_CANCEL;
    *page=edited;page->lease=&capture;
    if(palette_ready && tw_source_attach_palette(owner,page,&palette)) {
        page->data=NULL;page->lease=NULL;return TWC_CC_OPERATIONERROR;
    }
    if(owner->settings_job==TWC_SETTINGS_PREVIEW) {owner->preview_region=normalized;owner->preview_region_valid=1;}
    return 0;
}
uint16_t capture_win32_retained_info(const struct tw_source *owner,const struct tw_page *input,
    const struct tw_rect_mils *roi,struct tw_image_info *info) {
    if(!owner || !input || !roi || !info || (input->pixel_type!=1 && input->pixel_type!=2) ||
       owner->profile.pixel_type>3 || !input->x_dpi || input->x_dpi!=input->y_dpi ||
       owner->profile.x_dpi!=owner->profile.y_dpi)return TWC_CC_BADVALUE;
    struct sc_crop_rect region={(int32_t)roi->left,(int32_t)roi->top,(int32_t)roi->right,(int32_t)roi->bottom};
    struct sc_crop_plan crop;uint16_t cc=sc_crop_mils_plan(input,&region,&crop);if(cc)return cc;
    struct te_list edits;cc=tw_source_copy_scan_edits(owner,&edits);if(cc)return cc;
    struct os_extent scaled;cc=os_plan(crop.width,crop.height,input->x_dpi,owner->profile.x_dpi,te_get(&edits,6,100),&scaled);if(cc)return cc;
    uint16_t orientation;cc=te_orientation(&edits,&orientation);if(cc)return cc;
    struct tw_page geometry={0};geometry.width=orientation&1?scaled.height:scaled.width;geometry.height=orientation&1?scaled.width:scaled.height;
    geometry.x_dpi=owner->profile.x_dpi;geometry.y_dpi=owner->profile.y_dpi;geometry.pixel_type=owner->profile.pixel_type;
    return tw_source_describe_page(&geometry,info);
}
uint16_t capture_win32_render_retained(struct tw_source *owner,const struct tw_page *input,
    const struct tw_rect_mils *roi,struct tw_page *page,struct tw_palette *palette) {
    if(!owner || !input || !roi || !page || !palette || !capture_win32_idle())return TWC_CC_SEQERROR;
    if(input->pixel_type!=1 && input->pixel_type!=2)return TWC_CC_BADVALUE;
    if(owner->profile.pixel_type>3 ||
       !input->x_dpi || input->x_dpi!=input->y_dpi || owner->profile.x_dpi!=owner->profile.y_dpi ||
       !owner->profile.x_dpi || owner->profile.x_dpi>32767)return TWC_CC_BADVALUE;
    struct sc_crop_rect region={(int32_t)roi->left,(int32_t)roi->top,(int32_t)roi->right,(int32_t)roi->bottom};
    struct sc_crop_plan crop;uint16_t cc=sc_crop_mils_plan(input,&region,&crop);if(cc)return cc;
    struct te_list edits;cc=tw_source_copy_scan_edits(owner,&edits);if(cc)return cc;
    struct os_extent scaled;cc=os_plan(crop.width,crop.height,input->x_dpi,owner->profile.x_dpi,te_get(&edits,6,100),&scaled);if(cc)return cc;
    struct tw_scan_request request={0};request.dpi=input->x_dpi;request.output_dpi=owner->profile.x_dpi;
    request.pixel_type=owner->profile.pixel_type;request.xfer_mech=owner->xfer_mech;request.brightness=owner->brightness;request.contrast=owner->contrast;
    uint32_t stride,bytes;
    cc=ss_output(scaled.width,scaled.height,(uint16_t)request.pixel_type,&stride,&bytes);if(cc)return cc;
    if(stride>TWC_MIN_BUFFER || bytes>TWC_MAX_PAGE)return TWC_CC_LOWMEMORY;
    if(owner->orientation&1) {
        uint32_t rotated_stride,rotated_bytes;
        cc=ss_output(scaled.height,scaled.width,(uint16_t)request.pixel_type,&rotated_stride,&rotated_bytes);if(cc)return cc;
        if(rotated_stride>TWC_MIN_BUFFER || rotated_bytes>TWC_MAX_PAGE)return TWC_CC_LOWMEMORY;
    }
    request.source_capacity=bytes;
    request.pixel_capacity=crop.bytes;
    uint32_t raw_stride,raw_bytes;
    cc=ss_output(crop.width,crop.height,request.pixel_type<=1?1:2,&raw_stride,&raw_bytes);if(cc)return cc;
    if(raw_stride>TWC_MIN_BUFFER)return TWC_CC_LOWMEMORY;
    if(raw_bytes>request.pixel_capacity)request.pixel_capacity=raw_bytes;
    if(request.pixel_type==0) {
        uint32_t packed_stride,packed_bytes;cc=ss_output(crop.width,crop.height,0,&packed_stride,&packed_bytes);if(cc)return cc;
        if(packed_bytes>request.pixel_capacity)request.pixel_capacity=packed_bytes;
    }
    uint32_t work=0;
    if(request.pixel_type==3) {cc=si_convert_workspace(crop.width,&work);if(cc)return cc;request.frame_capacity=work;}
    if(scaled.resize) {
        unsigned indexed=request.pixel_type==3 || (request.pixel_type==1 &&
            (te_get(&edits,0,0)==1 || (request.brightness && request.xfer_mech!=2)));
        uint16_t type=(uint16_t)(indexed?3:request.pixel_type);
        cc=scaled.width<=crop.width && scaled.height<=crop.height?ss_workspace(crop.width,scaled.width,type,&work):
            indexed?si_enlarge_workspace(crop.width,scaled.width,&work):tw_scan_enlarge_workspace(crop.width,scaled.width,type,&work);
        if(cc)return cc;
        if(work>request.frame_capacity)request.frame_capacity=work;
    }
    if(request.pixel_capacity>TWC_MAX_PAGE || request.frame_capacity>16u*1024*1024)return TWC_CC_LOWMEMORY;
    struct capture_work *buffers=&capture.buffers;buffers->heap=GetProcessHeap();if(!buffers->heap)return TWC_CC_LOWMEMORY;
    buffers->pixels=HeapAlloc(buffers->heap,0,request.pixel_capacity);
    if(scaled.resize)buffers->source=HeapAlloc(buffers->heap,0,request.source_capacity);
    if(request.frame_capacity)buffers->frame=HeapAlloc(buffers->heap,0,request.frame_capacity);
    if(!buffers->pixels || (scaled.resize && !buffers->source) || (request.frame_capacity && !buffers->frame))cc=TWC_CC_LOWMEMORY;
    struct tw_page cropped;
    if(!cc)cc=sc_crop_mils(input,&region,buffers->pixels,request.pixel_capacity,&cropped);
    if(!cc && input->pixel_type==1 && request.pixel_type>=2) {
        /* Expand from the last row; the acquired row converter permits exact
         * in-place expansion and otherwise disjoint row ranges. */
        for(uint32_t y=crop.height;y && !cc;y--)cc=tw_color_gray_to_bgr24(buffers->pixels+(size_t)(y-1)*crop.stride,
            crop.width,buffers->pixels+(size_t)(y-1)*raw_stride,request.pixel_capacity-(y-1)*raw_stride);
    } else if(!cc && input->pixel_type==2 && request.pixel_type<=1) {
        /* Original final Apply negates the RGB bitmap before grayscale/BW
         * conversion. Its final BW branch does not negate the threshold
         * palette again. Only this private execution copy loses the record. */
        if(te_get(&edits,0,0)==1) {
            const struct ce_levels inverse={1,0,0,0};cc=ce_apply_rgb(&cropped,&inverse,buffers->pixels,request.pixel_capacity);
            if(!cc)cc=te_clear(&owner->edits,0);
        }
        for(uint32_t y=0;y<crop.height && !cc;y++) {
            unsigned char *row=buffers->pixels+(size_t)y*crop.stride;
            cc=tw_color_swap24(row,crop.width,row,request.pixel_capacity-y*crop.stride);
            if(!cc)cc=tw_color_bgr_to_gray8(row,crop.width,buffers->pixels+(size_t)y*raw_stride,request.pixel_capacity-y*raw_stride);
        }
    }
    owner->settings_job=TWC_SETTINGS_ACCEPT;owner->state=4;owner->acquiring=1;owner->held=0;
    zero(&owner->page,sizeof(owner->page));zero(&owner->acquire_control,sizeof(owner->acquire_control));zero(&owner->palette,sizeof(owner->palette));
    if(!cc)cc=render_page(buffers,owner,&request,&owner->page,crop.width,crop.height,raw_stride,raw_bytes);
    if(cc) {
        if(!capture.quarantined)(void)free_buffers();
        if(capture.quarantined) {page->lease=&capture;return TWC_ASYNC_UNCERTAIN;}
        zero(page,sizeof(*page));return cc;
    }
    capture.page_held=1;copy(page,&owner->page,sizeof(*page));copy(palette,&owner->palette,sizeof(*palette));return 0;
}
struct stream_context {
    struct tw_source *owner;const struct tw_scan_request *request;
    const struct capture_stream *sink;uint16_t condition;
};
static int stream_page(void *context,const struct ac_page *raw) {
    struct stream_context *stream=context;struct tw_source *owner=stream->owner;
    const struct tw_scan_request *request=stream->request;
    if(acquisition_cancelled(owner)) {stream->condition=TWC_ACQUIRE_CANCEL;return AC_PAGE_CANCEL;}
    /* Empty protocol pages have no image lease or invented pixels. */
    if(!raw->pixel_bytes)return AC_PAGE_ACCEPT;
    struct capture_work *work=&capture.processing;zero(work,sizeof(*work));
    work->heap=capture.buffers.heap;work->frame=capture.buffers.frame;work->borrowed_frame=1;
    work->source=HeapAlloc(work->heap,0,request->source_capacity);
    work->pixels=HeapAlloc(work->heap,0,request->pixel_capacity);
    uint16_t cc=0;
    if(!work->source || !work->pixels)cc=TWC_CC_LOWMEMORY;
    else {
        copy(work->pixels,raw->pixels,raw->pixel_bytes);
        cc=render_page(work,owner,request,&owner->page,raw->width,raw->rows,
            raw->width*(request->pixel_type<=1?1:3),raw->pixel_bytes);
    }
    if(!cc) {
        owner->page.lease=NULL;
        cc=stream->sink->page(stream->sink->context,&owner->page,owner->palette.count?&owner->palette:NULL,
            raw->index,raw->sheet,raw->sheet_page);
    }
    zero(&owner->page,sizeof(owner->page));zero(&owner->palette,sizeof(owner->palette));
    if(!capture.quarantined && !free_work(work))cc=TWC_CC_OPERATIONERROR;
    if(capture.quarantined)cc=TWC_CC_OPERATIONERROR;
    if(cc) {stream->condition=cc;return cc==TWC_ACQUIRE_CANCEL?AC_PAGE_CANCEL:AC_PAGE_ERROR;}
    progress(owner,0x6aa,1,1);return AC_PAGE_ACCEPT;
}
static void stream_event(void *context,uint32_t operation,uint32_t state) {
    struct stream_context *stream=context;
    if(stream->sink->event)stream->sink->event(stream->sink->context,operation,state);
}
static uint16_t acquire(void *context,struct tw_page *page,const struct capture_stream *sink) {
    if(capture.quarantined || capture.page_held || capture.device) {page->lease=&capture;return TWC_CC_OPERATIONERROR;}
    struct tw_scan_request request;
    uint16_t condition=tw_source_scan_request(context,&request);
    if(condition)return condition;
    struct tw_source *owner=context;
    owner->preview_region_valid=0;
    struct te_list edits;struct ce_levels levels;
    condition=tw_source_copy_scan_edits(owner,&edits);if(condition)return condition;
    condition=ce_read(&edits,(uint16_t)request.pixel_type,&levels);if(condition)return condition;
    progress(owner,0x6aa,0,0);
    if(acquisition_cancelled(owner))return TWC_ACQUIRE_CANCEL;
    if(request.pixel_type==3) {
        uint32_t needed;
        if(si_convert_workspace(1,&needed) || needed>request.frame_capacity)return TWC_CC_LOWMEMORY;
    }
    capture.buffers.heap=GetProcessHeap();
    if(!capture.buffers.heap)return TWC_CC_LOWMEMORY;
    capture.buffers.frame=HeapAlloc(capture.buffers.heap,0,request.frame_capacity);
    capture.buffers.source=HeapAlloc(capture.buffers.heap,0,request.source_capacity);
    capture.buffers.pixels=HeapAlloc(capture.buffers.heap,0,request.pixel_capacity);
    if(!capture.buffers.frame || !capture.buffers.source || !capture.buffers.pixels)return acquisition_failed(page,TWC_CC_LOWMEMORY);
    int found=sw_find_path(0,&capture.path,&capture.native);
    if(found!=SW_OK)return acquisition_failed(page,TWC_CC_NODS);
    /* No implicit selection among multiple physical devices of this model. */
    if(sw_find_path(1,&capture.other,&capture.native)!=SW_NOT_FOUND)return acquisition_failed(page,TWC_CC_NODS);
    int opened=sw_open(&capture.path,&capture.device,&capture.native);
    if(opened!=SW_OK)
        return acquisition_failed(page,opened==SW_BUSY?TWC_CC_MAXCONNECTIONS:TWC_CC_NODS);
    const struct ac_config config={request.dpi,request.pixel_type<=1?AC_GRAY8:AC_BRG8,
        request.top,request.left,request.bottom,request.right,0,0,30000,30000,180000};
    const struct ac_storage storage={capture.buffers.frame,capture.buffers.source,capture.buffers.pixels,
        request.frame_capacity,request.source_capacity,request.pixel_capacity};
    struct stream_context stream={owner,&request,sink,0};
    const struct ac_receiver receiver={&stream,stream_page,stream_event,sink?sink->max_pages:0,
        sink?sink->max_frames:0,sink?sink->max_wire_bytes:0};
    capture.started=GetTickCount();
    int begun=sink?ac_begin_stream(&capture.engine,&config,&storage,&receiver,0):ac_begin(&capture.engine,&config,&storage,0);
    if(begun!=AC_WRITE)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    uint32_t incoming_size=0,incoming_offset=0;
    for(unsigned steps=0;steps<30000;steps++) {
        if(acquisition_cancelled(owner) && !capture.engine.cancel)(void)ac_cancel(&capture.engine,elapsed());
        int action=ac_action(&capture.engine);
        if(action==AC_DONE || action==AC_CANCELLED || action==AC_ABORTED)break;
        if(action==AC_WRITE) {
            const unsigned char *bytes=NULL;uint32_t count=0;
            if(ac_next_write(&capture.engine,&bytes,&count)!=AC_WRITE)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
            int result=settle(sw_start(capture.device,SW_WRITE,bytes,count,&capture.native));
            int known=(result==SW_OK || result==SW_SHORT) && capture.native.actual_known;
            if(ac_write_result(&capture.engine,known,capture.native.actual,elapsed())==AC_FAILED)
                return acquisition_failed(page,TWC_CC_OPERATIONERROR);
            if(sw_acknowledge(capture.device)!=SW_OK)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        } else if(action==AC_READ) {
            if(incoming_offset==incoming_size) {
                int result=settle(sw_start(capture.device,SW_READ,NULL,sizeof(capture.incoming),&capture.native));
                if(result!=SW_OK || !capture.native.actual_known || !capture.native.actual) {
                    (void)ac_transport_failed(&capture.engine,elapsed());return acquisition_failed(page,TWC_CC_OPERATIONERROR);
                }
                incoming_offset=0;incoming_size=0;
                if(sw_copy_read(capture.device,capture.incoming,sizeof(capture.incoming),&incoming_size)!=SW_OK ||
                   sw_acknowledge(capture.device)!=SW_OK)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
            }
            /* A complete frame can offer CANCEL/release while the same USB
             * read contains later scan frames. Retain that tail across the
             * intervening write, then feed it before starting another read. */
            uint32_t consumed=0;
            int next=ac_feed(&capture.engine,capture.incoming+incoming_offset,incoming_size-incoming_offset,&consumed,elapsed());
            incoming_offset+=consumed;
            if(!consumed || next==AC_FAILED || next==AC_ARGUMENT) {
                if(next!=AC_FAILED)(void)ac_transport_failed(&capture.engine,elapsed());
                if(sink && stream.condition && capture.engine.delivery_error==AC_ERROR_RECEIVER &&
                   !capture.engine.ownership && !capture.engine.job_possible)return acquisition_failed(page,stream.condition);
                return acquisition_failed(page,TWC_CC_OPERATIONERROR);
            }
        } else return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    }
    if(incoming_offset!=incoming_size)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    if(ac_action(&capture.engine)==AC_CANCELLED) {
        if(!close_device() || !free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        return TWC_ACQUIRE_CANCEL;
    }
    if(ac_action(&capture.engine)!=AC_DONE || capture.engine.ownership || capture.engine.job_possible || !close_device())
        return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    if(acquisition_cancelled(owner)) {
        if(!free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        return TWC_ACQUIRE_CANCEL;
    }
    if(sink) {
        if(!free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        return 0;
    }
    condition=render_page(&capture.buffers,owner,&request,page,capture.engine.width,capture.engine.rows,
        capture.engine.width*(request.pixel_type<=1?1:3),capture.engine.pixel_bytes);
    if(condition==TWC_ACQUIRE_CANCEL) {
        if(!free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        return condition;
    }
    if(condition)return acquisition_failed(page,condition);
    capture.page_held=1;progress(owner,0x6aa,1,1);return 0;
}
uint16_t capture_win32_acquire(void *context,struct tw_page *page) {return acquire(context,page,NULL);}
uint16_t capture_win32_acquire_stream(struct tw_source *owner,const struct capture_stream *sink) {
    if(!owner || !sink || !sink->page || !sink->max_pages || sink->max_pages>65535 || !sink->max_frames || sink->max_wire_bytes<32)
        return TWC_CC_BADVALUE;
    if(owner->state!=4 || !owner->acquiring || owner->held || owner->page.data || owner->page.lease || owner->uncertain)return TWC_CC_SEQERROR;
    uint16_t cc=acquire(owner,&owner->page,sink);
    zero(&owner->page,sizeof(owner->page));zero(&owner->palette,sizeof(owner->palette));
    return capture.quarantined?TWC_ASYNC_UNCERTAIN:cc;
}
int capture_win32_release(void *context,const struct tw_page *page) {
    (void)context;
    if(capture.quarantined || !capture.page_held || page->lease!=&capture || page->data!=capture.buffers.pixels)return -1;
    if(!free_buffers())return -1;
    capture.page_held=0;return 0;
}
int capture_win32_idle(void) {
    return !capture.quarantined && !capture.page_held && !capture.device && !capture.buffers.frame && !capture.buffers.source && !capture.buffers.pixels && !capture.buffers.oriented && !capture.buffers.edit_work &&
        !capture.processing.frame && !capture.processing.source && !capture.processing.pixels && !capture.processing.oriented && !capture.processing.edit_work;
}
