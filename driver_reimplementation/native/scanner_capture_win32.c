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
static struct {
    void *heap;
    unsigned char *frame,*source,*pixels,*oriented,*edit_work;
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
static int free_buffers(void) {
    unsigned char **buffers[5]={&capture.frame,&capture.source,&capture.pixels,&capture.oriented,&capture.edit_work};
    for(unsigned i=0;i<5;i++)if(*buffers[i]) {
        if(!HeapFree(capture.heap,0,*buffers[i])) {capture.quarantined=1;return 0;}
        *buffers[i]=NULL;
    }
    return 1;
}
static int close_device(void) {
    if(capture.device && sw_close(&capture.device,&capture.native)!=SW_OK) {capture.quarantined=1;return 0;}
    return 1;
}
static uint16_t acquisition_failed(struct tw_page *page,uint16_t condition) {
    if(capture.engine.ownership || capture.engine.job_possible)capture.quarantined=1;
    if(!close_device())capture.quarantined=1;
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
uint16_t capture_win32_acquire(void *context,struct tw_page *page) {
    if(capture.quarantined || capture.page_held || capture.device) {page->lease=&capture;return TWC_CC_OPERATIONERROR;}
    struct tw_scan_request request;
    uint16_t condition=tw_source_scan_request(context,&request);
    if(condition)return condition;
    struct tw_source *owner=context;
    struct tw_rect_mils normalized={0,0,0,0};owner->preview_region_valid=0;
    struct te_list edits;struct ce_levels levels;
    condition=tw_source_copy_scan_edits(owner,&edits);if(condition)return condition;
    condition=ce_read(&edits,(uint16_t)request.pixel_type,&levels);if(condition)return condition;
    progress(owner,0x6aa,0,0);
    if(acquisition_cancelled(owner))return TWC_ACQUIRE_CANCEL;
    uint32_t selector=owner->palette_selector;
    if(request.pixel_type==3) {
        uint32_t needed;
        if(si_convert_workspace(1,&needed) || needed>request.frame_capacity)return TWC_CC_LOWMEMORY;
    }
    capture.heap=GetProcessHeap();
    if(!capture.heap)return TWC_CC_LOWMEMORY;
    capture.frame=HeapAlloc(capture.heap,0,request.frame_capacity);
    capture.source=HeapAlloc(capture.heap,0,request.source_capacity);
    capture.pixels=HeapAlloc(capture.heap,0,request.pixel_capacity);
    if(!capture.frame || !capture.source || !capture.pixels)return acquisition_failed(page,TWC_CC_LOWMEMORY);
    int found=sw_find_path(0,&capture.path,&capture.native);
    if(found!=SW_OK)return acquisition_failed(page,TWC_CC_NODS);
    /* No implicit selection among multiple physical devices of this model. */
    if(sw_find_path(1,&capture.other,&capture.native)!=SW_NOT_FOUND)return acquisition_failed(page,TWC_CC_NODS);
    if(sw_open(&capture.path,&capture.device,&capture.native)!=SW_OK)return acquisition_failed(page,TWC_CC_NODS);
    const struct ac_config config={request.dpi,request.pixel_type<=1?AC_GRAY8:AC_BRG8,
        request.top,request.left,request.bottom,request.right,0,0,30000,30000,180000};
    const struct ac_storage storage={capture.frame,capture.source,capture.pixels,
        request.frame_capacity,request.source_capacity,request.pixel_capacity};
    capture.started=GetTickCount();
    if(ac_begin(&capture.engine,&config,&storage,0)!=AC_WRITE)return acquisition_failed(page,TWC_CC_OPERATIONERROR);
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
    uint32_t width=capture.engine.width,height=capture.engine.rows;
    uint32_t stride=width*(request.pixel_type<=1?1:3),bytes=capture.engine.pixel_bytes;
    progress(owner,0x6ad,0,0);
    if(owner->settings_job==TWC_SETTINGS_PREVIEW) {
        /* PreviewScan temporarily selects the full flatbed. EndPage centers
         * horizontal excess, normalizes the vertical origin, and first
         * SetupSelectedImagePreview crops that master before fit/color edits.
         * Hidden flatbed transfers do not take this UI crop branch. */
        const struct sc_crop_rect defaults={0,0,8500,11690};struct sc_crop_rect region;struct sc_crop_plan plan;
        const struct tw_page input={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,(uint16_t)request.pixel_type};
        condition=sc_crop_receiver(width,height,request.dpi,&defaults,&region);
        if(!condition)condition=sc_crop_mils_plan(&input,&region,&plan);
        if(condition)return acquisition_failed(page,condition);
        normalized=(struct tw_rect_mils){0,0,(uint32_t)(region.right-region.left),(uint32_t)(region.bottom-region.top)};
        if(plan.copy) {
            struct tw_page cropped;condition=sc_crop_pixels(&input,&plan.pixels,capture.pixels,request.pixel_capacity,&cropped);
            if(condition)return acquisition_failed(page,condition);
            width=cropped.width;height=cropped.height;stride=cropped.stride;bytes=cropped.bytes;
        }
    }
    struct tw_palette palette;unsigned palette_ready=0;
    if(request.pixel_type>=2 && (levels.invert==1 || levels.red || levels.green || levels.blue)) {
        const struct tw_page rgb={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,2};
        if(ce_apply_rgb(&rgb,&levels,capture.pixels,request.pixel_capacity))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    }
    if(request.pixel_type==3) {
        /* Identity ColorRes reads system colors at conversion time, separately
         * from the earlier EnableDS cache initializer. Never borrow that old
         * snapshot across acquisition. This bounded stack object is transient. */
        struct tw_palette_system system;system.reserved=0;
        if(selector==1004 && owner->palette8_system_backend.read &&
           (owner->palette8_system_backend.read(owner->palette8_system_backend.context,&system) || system.reserved>256))
            return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        /* The acquisition engine publishes canonical RGB24. The indexed
         * constructor consumes BGR24; compact in place only after USB is
         * terminal and closed, retaining the existing three allocations. */
        for(uint32_t y=0;y<height;y++) {
            unsigned char *row=capture.pixels+(size_t)y*stride;
            if(tw_color_swap24(row,width,row,stride))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        }
        if(si_convert(capture.pixels,bytes,width,height,stride,selector,
           selector==1004?&system:NULL,capture.pixels,request.pixel_capacity,&palette,capture.frame,request.frame_capacity) ||
           tw_source_palette8_conversion(owner,&palette))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        stride=width;bytes=stride*height;
        palette_ready=1;
        if(request.brightness) {
            unsigned char table[256];
            if(tw_brightness_table(2,request.xfer_mech,request.brightness,table))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
            for(uint32_t i=0;i<palette.count;i++)for(unsigned c=0;c<3;c++)palette.colors[i][c]=table[palette.colors[i][c]];
        }
    } else if(request.pixel_type==0) {
        if(levels.invert==1)for(uint32_t i=0;i<bytes;i++)capture.pixels[i]=(unsigned char)(255-capture.pixels[i]);
        const struct tw_page gray={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,1};
        uint16_t threshold=0;
        if(tw_brightness_threshold(request.brightness,&threshold) ||
           tw_bw_pack_gray(&gray,capture.pixels,request.pixel_capacity,threshold))
            return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        stride=(((width+7)/8)+3)&~3u;bytes=stride*height;
    } else if(request.pixel_type==1 && (levels.invert==1 || (request.brightness && request.xfer_mech!=2))) {
        palette.count=256;palette_ready=1;unsigned char table[256];
        if(tw_brightness_table(1,request.xfer_mech,request.brightness,table))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        for(unsigned i=0;i<256;i++) {
            unsigned base=levels.invert==1?255-i:i;
            unsigned char value=request.xfer_mech==2?(unsigned char)base:table[base];
            palette.colors[i][0]=palette.colors[i][1]=palette.colors[i][2]=value;palette.colors[i][3]=0;
        }
        if(request.xfer_mech==2 && request.brightness) {
            const struct tw_page gray={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,1};
            if(tw_brightness_apply(&gray,capture.pixels,request.pixel_capacity,request.brightness,2))return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        }
    } else if(request.brightness) {
        const struct tw_page color={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,(uint16_t)request.pixel_type};
        if(tw_brightness_apply(&color,capture.pixels,request.pixel_capacity,request.brightness,request.xfer_mech))
            return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    }
    uint32_t pixel_capacity=request.pixel_capacity;
    struct os_extent scaled;condition=os_plan(width,height,request.dpi,request.output_dpi,te_get(&edits,6,100),&scaled);
    if(condition)return acquisition_failed(page,condition);
    if(scaled.resize) {
        uint32_t workspace=0;
        unsigned indexed=request.pixel_type==3 || (request.pixel_type==1 && palette_ready);
        const struct tw_page input={capture.pixels,&capture,bytes,width,height,stride,request.dpi,request.dpi,(uint16_t)(indexed?3:request.pixel_type)};
        width=scaled.width;height=scaled.height;
        int shrinking=width<=input.width && height<=input.height;
        if(!shrinking && (width<input.width || height<input.height))return acquisition_failed(page,TWC_CC_BADVALUE);
        if(ss_output(width,height,input.pixel_type,&stride,&bytes) || stride>16384 || bytes>request.source_capacity)
            return acquisition_failed(page,TWC_CC_LOWMEMORY);
        condition=shrinking?ss_workspace(input.width,width,input.pixel_type,&workspace):
            indexed?si_enlarge_workspace(input.width,width,&workspace):
            tw_scan_enlarge_workspace(input.width,width,input.pixel_type,&workspace);
        if(condition || workspace>request.frame_capacity)return acquisition_failed(page,TWC_CC_LOWMEMORY);
        /* Acquisition is terminal and its USB handle is closed. Reuse its
         * raw-source buffer for the result and its frame buffer as scratch.
         * Keep all three allocations in the existing page owner. */
        condition=shrinking?ss_resize(&input,indexed?&palette:NULL,width,height,capture.source,request.source_capacity,capture.frame,request.frame_capacity):
            indexed?si_enlarge(&input,&palette,width,height,capture.source,request.source_capacity,capture.frame,request.frame_capacity):
            tw_scan_enlarge(&input,width,height,capture.source,request.source_capacity,capture.frame,request.frame_capacity);
        if(condition)
            return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        unsigned char *old=capture.pixels;capture.pixels=capture.source;capture.source=old;
        pixel_capacity=request.source_capacity;
    }
    /* Keep geometry and palette-aware spatial processing interleaved with
     * color edits. A prior palette edit changes the next sharpening pass. */
    if(request.pixel_type!=2 && ec_has(&edits) && !palette_ready) {
        palette.count=request.pixel_type==0?2:256;
        for(uint32_t i=0;i<palette.count;i++) {
            unsigned char value=(unsigned char)(request.pixel_type==0?255*i:i);
            palette.colors[i][0]=palette.colors[i][1]=palette.colors[i][2]=value;palette.colors[i][3]=0;
        }
        palette_ready=1;
    }
    if(acquisition_cancelled(owner)) {
        if(!free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);
        return TWC_ACQUIRE_CANCEL;
    }
    const struct tw_page input={capture.pixels,&capture,bytes,width,height,stride,request.output_dpi,request.output_dpi,(uint16_t)request.pixel_type};
    struct ep_layout edit_plan;condition=ep_plan(&input,palette_ready?&palette:NULL,&edits,&edit_plan);
    if(condition)return acquisition_failed(page,condition);
    if(edit_plan.capacity>pixel_capacity) {
        capture.oriented=HeapAlloc(capture.heap,0,edit_plan.capacity);
        if(!capture.oriented)return acquisition_failed(page,TWC_CC_LOWMEMORY);
    }
    if(edit_plan.workspace) {
        capture.edit_work=HeapAlloc(capture.heap,0,edit_plan.workspace);
        if(!capture.edit_work)return acquisition_failed(page,TWC_CC_LOWMEMORY);
    }
    struct tw_page edited;condition=ep_apply(&input,palette_ready?&palette:NULL,&edits,capture.oriented?capture.oriented:capture.pixels,
        capture.oriented?edit_plan.capacity:pixel_capacity,capture.edit_work,edit_plan.workspace,&edited);
    if(condition)return acquisition_failed(page,condition);
    if(capture.edit_work) {
        if(!HeapFree(capture.heap,0,capture.edit_work)) {capture.quarantined=1;return acquisition_failed(page,TWC_CC_OPERATIONERROR);}
        capture.edit_work=NULL;
    }
    if(capture.oriented) {
        if(!HeapFree(capture.heap,0,capture.pixels)) {capture.quarantined=1;return acquisition_failed(page,TWC_CC_OPERATIONERROR);}
        capture.pixels=capture.oriented;capture.oriented=NULL;
    }
    if(acquisition_cancelled(owner)) {if(!free_buffers())return acquisition_failed(page,TWC_CC_OPERATIONERROR);return TWC_ACQUIRE_CANCEL;}
    *page=edited;page->lease=&capture;
    if(palette_ready && tw_source_attach_palette(context,page,&palette)) {
        page->data=NULL;page->lease=NULL;return acquisition_failed(page,TWC_CC_OPERATIONERROR);
    }
    if(owner->settings_job==TWC_SETTINGS_PREVIEW) {owner->preview_region=normalized;owner->preview_region_valid=1;}
    capture.page_held=1;progress(owner,0x6aa,1,1);return 0;
}
int capture_win32_release(void *context,const struct tw_page *page) {
    (void)context;
    if(capture.quarantined || !capture.page_held || page->lease!=&capture || page->data!=capture.pixels)return -1;
    if(!free_buffers())return -1;
    capture.page_held=0;return 0;
}
int capture_win32_idle(void) {
    return !capture.quarantined && !capture.page_held && !capture.device && !capture.frame && !capture.source && !capture.pixels && !capture.oriented && !capture.edit_work;
}
