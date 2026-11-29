/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include "twain_dib.h"
#include "twain_file.h"
#include "twain_palette.h"
#include "scan_edit_order.h"
_Static_assert(sizeof(struct tw_identity)==156,"TWAIN identity");
_Static_assert(sizeof(struct tw_status)==4 && sizeof(struct tw_image_info)==42,"TWAIN fixed layouts");
_Static_assert(sizeof(struct tw_pending)==6 && sizeof(struct tw_onevalue)==6,"TWAIN packed containers");
_Static_assert(offsetof(struct tw_image_memory,memory)==26,"TWAIN image buffer offset");
_Static_assert(sizeof(struct tw_frame)==16 && sizeof(struct tw_image_layout)==28,"TWAIN image layout");

static void zero(void *data,size_t size) {unsigned char *p=data;for(size_t i=0;i<size;i++)p[i]=0;}
static void copy(void *dest,const void *src,size_t size) {
    unsigned char *d=dest;const unsigned char *s=src;for(size_t i=0;i<size;i++)d[i]=s[i];
}
static void text(char target[34],const char *value) {unsigned i=0;for(;i<33 && value[i];i++)target[i]=value[i];target[i]=0;}
static uint16_t fail(struct tw_source *s,uint16_t cc) {s->condition=cc;return TWC_FAILURE;}
static int valid_page(const struct tw_source *);
static int valid_result(const struct tw_source *);
static int drop_page(struct tw_source *);
static uint16_t settings_complete(struct tw_source *,uint16_t);
static uint16_t collect_stream(struct tw_source *,int);
static void reset_stream(struct tw_source *s,int active) {
    s->stream_active=(uint16_t)active;s->stream_revision=s->stream_sequence=s->stream_waiting=s->stream_cache_sequence=0;
    s->stream_more=s->stream_ended=s->stream_ui_completed=0;zero(&s->stream_update,sizeof(s->stream_update));
}
void tw_source_initialize(struct tw_source *s,const struct tw_backend *b,struct tw_profile profile) {
    zero(s,sizeof(*s));if(b)s->backend=*b;s->profile=profile;s->state=3;s->xfer_count=1;s->xfer_mech=2;
    s->identity.version.major=1;s->identity.version.language=13;s->identity.version.country=1;
    text(s->identity.version.info,"Independent acquisition core");s->identity.protocol_major=1;s->identity.protocol_minor=9;
    s->indicators=1;s->identity.groups=3;text(s->identity.manufacturer,"m1136-reimplementation");
    text(s->identity.family,"M1136 independent flatbed");text(s->identity.product,"Independent M1136 source");
}
int tw_source_enable_memory_control(struct tw_source *s,const struct tw_memory_control *control) {
    if(!s || !control || (!control->cancelled && !control->progress) || s->state!=3 || s->owner || s->held ||
       s->uncertain || s->acquiring || s->memory_control.cancelled || s->memory_control.progress)return 0;
    s->memory_control=*control;return 1;
}
static int overlaps(const void *a,size_t an,const void *b,size_t bn) {
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (x<y+bn && y<x+an);
}
int tw_source_enable_page_queue(struct tw_source *s,struct tw_page_slot *slots,uint32_t capacity) {
    if(!s || !slots || !capacity || capacity>65534 || s->state!=3 || s->owner || s->held ||
       s->acquiring || s->uncertain || s->pending_pages ||
       overlaps(s,sizeof(*s),slots,(size_t)capacity*sizeof(*slots)))return 0;
    zero(slots,(size_t)capacity*sizeof(*slots));s->pending_pages=slots;s->pending_capacity=capacity;return 1;
}
int tw_source_enable_events(struct tw_source *s,const struct tw_event_backend *b) {
    if(!s || !b || !b->notify || s->state!=3 || s->owner || s->held || s->uncertain || s->acquiring || s->event_backend.notify)return 0;
    s->event_backend=*b;return 1;
}
int tw_source_enable_async(struct tw_source *s,const struct tw_async_backend *b) {
    if(!s || !b || !b->start || !b->collect || !b->finish || !s->event_backend.notify || !s->configurable || !s->backend.acquire ||
       s->state!=3 || s->owner || s->held || s->uncertain || s->acquiring || s->async_backend.start)return 0;
    s->async_backend=*b;return 1;
}
int tw_source_enable_stream(struct tw_source *s,const struct tw_stream_backend *b) {
    if(!s || !b || !b->receive || !b->discard || !s->async_backend.start || !s->pending_pages ||
       s->state!=3 || s->owner || s->held || s->uncertain || s->acquiring || s->stream_backend.receive)return 0;
    s->stream_backend=*b;return 1;
}
int tw_source_enable_windows(struct tw_source *s,const struct tw_window_backend *b) {
    if(!s || !b || !b->close || s->state!=3 || s->owner || s->held || s->acquiring || s->uncertain || s->windows.close)return 0;
    s->windows=*b;return 1;
}
int tw_source_enable_settings(struct tw_source *s,const struct tw_settings_backend *b) {
    if(!s || !b || !b->open || !b->command || !b->complete || !s->async_backend.start || !s->windows.close ||
       s->state!=3 || s->owner || s->held || s->acquiring || s->uncertain || s->settings_backend.open)return 0;
    s->settings_backend=*b;return 1;
}
int tw_source_enable_preview(struct tw_source *s,const struct tw_preview_backend *b) {
    if(!s || !b || !b->count || !b->take || !b->release || !b->clear || !b->info || !s->settings_backend.open ||
       s->state!=3 || s->owner || s->held || s->acquiring || s->uncertain || s->preview_backend.count)return 0;
    s->preview_backend=*b;return 1;
}
static uint16_t preview_count(struct tw_source *s,uint32_t *count) {
    *count=0;if(!s->settings_active || !s->preview_backend.count)return 0;
    uint16_t saved=s->callback_busy;s->callback_busy=1;
    uint16_t cc=s->preview_backend.count(s->preview_backend.context,count);s->callback_busy=saved;
    if(cc || *count>65534) {s->uncertain=1;return TWC_CC_OPERATIONERROR;}return 0;
}
static int clear_preview(struct tw_source *s) {
    if(s->settings_active && s->preview_backend.clear) {
        uint16_t saved=s->callback_busy;s->callback_busy=1;
        uint16_t cc=s->preview_backend.clear(s->preview_backend.context);s->callback_busy=saved;
        if(cc) {s->uncertain=1;return 0;}
    }
    s->preview_active=s->pending_preview=0;return 1;
}
static int close_windows(struct tw_source *s) {
    if(s->windows.close) {
        s->callback_busy=1;uint16_t cc=s->windows.close(s->windows.context);s->callback_busy=0;
        if(cc) {s->uncertain=1;return 0;}
    }
    return 1;
}
uint16_t tw_source_collect_async(struct tw_source *s,int mode) {
    if(!s || mode<0 || mode>2)return TWC_CC_BADVALUE;
    if(s->uncertain)return TWC_CC_OPERATIONERROR;
    if(s->stream_active)return collect_stream(s,mode);
    if(!s->async_pending)return s->async_error;
    const struct tw_source *snapshot=NULL;uint16_t cc=s->async_backend.collect(s->async_backend.context,mode,&snapshot);
    if(cc==TWC_ASYNC_PENDING)return cc;
    if(cc==TWC_ASYNC_UNCERTAIN || !snapshot || snapshot==s || snapshot->owner!=s->owner ||
       snapshot->session_generation!=s->session_generation || snapshot->async_generation!=s->async_generation ||
       snapshot->pending_pages!=s->pending_pages || snapshot->pending_capacity!=s->pending_capacity ||
       snapshot->pending_count>s->pending_capacity) {
        s->uncertain=1;s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;
    }
    copy(&s->page,&snapshot->page,sizeof(s->page));copy(&s->palette,&snapshot->palette,sizeof(s->palette));
    s->pending_count=snapshot->pending_count;s->pending_bytes=snapshot->pending_bytes;
    s->preview_region=snapshot->preview_region;s->preview_region_valid=snapshot->preview_region_valid;
    copy(s->palette8,snapshot->palette8,sizeof(s->palette8));s->async_pending=0;s->acquiring=0;
    s->held=s->page.data || s->page.lease;s->page_exported=0;s->async_completed=1;s->async_error=cc;s->ready_event=1;
    if(cc && (s->held || s->pending_count)) {s->uncertain=1;s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;}
    int valid=cc?1:valid_result(s->settings_job==TWC_SETTINGS_PREVIEW?snapshot:s);
    if(valid<0) {s->uncertain=1;s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;}
    if(!valid) {
        uint16_t wake=s->async_wake_seen;
        if(!drop_page(s))return s->condition=TWC_CC_OPERATIONERROR;
        s->async_completed=1;s->ready_event=1;s->async_error=TWC_CC_BADVALUE;s->async_wake_seen=wake;
    }
    if(s->settings_active && s->settings_job)return settings_complete(s,s->async_error);
    if(s->async_error)s->condition=s->async_error==TWC_ACQUIRE_CANCEL?0:s->async_error;
    return s->async_error;
}
static void async_notify_ready(struct tw_source *s) {
    if(s->async_completed && s->async_wake_seen && !s->async_notified && !s->uncertain &&
       (!s->settings_active || s->settings_job==TWC_SETTINGS_ACCEPT)) {
        s->async_notified=1;(void)tw_source_notify(s,TWC_XFERREADY);
    }
}
int tw_source_notify(struct tw_source *s,uint16_t message) {
    if(!s || !s->event_backend.notify || !s->owner || s->state<4 || s->state>7 || s->acquiring || s->uncertain ||
       (message!=0x101 && message!=0x102))return 0;
    struct tw_identity source,application;copy(&source,&s->identity,sizeof(source));copy(&application,&s->application,sizeof(application));uint32_t generation=s->session_generation;
    if(message==0x101) {s->state=6;s->ready_event=0;}
    uint16_t result=s->event_backend.notify(s->event_backend.context,&source,&application,message);
    if(message==0x102 && !result && s->session_generation==generation && s->owner==application.id)s->close_requested=1;
    return result==TWC_SUCCESS;
}
static uint16_t process_event(struct tw_source *s,struct tw_event *e) {
    struct prefix {void *window;uint32_t message;};
    if(!e || !e->event)return fail(s,TWC_CC_BADVALUE);
    uint32_t id=((const struct prefix *)e->event)->message;
    if(id>=0x108b && id<=0x1090 && s->settings_backend.command) {
        struct command {void *window;uint32_t message;uintptr_t session;intptr_t generation;};const struct command *c=e->event;
        if(s->settings_active && c->session==s->session_generation && (uintptr_t)c->generation==s->settings_generation) {
            uint16_t cc=s->settings_backend.command(s->settings_backend.context,s,(uint16_t)(id-0x108a));
            if(cc==TWC_ASYNC_UNCERTAIN)s->uncertain=1;
            if(cc && cc!=TWC_ASYNC_PENDING)s->condition=cc==TWC_ASYNC_UNCERTAIN?TWC_CC_OPERATIONERROR:cc;
        }
        return TWC_NOTDSEVENT;
    }
    if(((const struct prefix *)e->event)->message==0x108a) {
        if(s->async_backend.start) {
            struct message {void *window;uint32_t message;uintptr_t w;intptr_t l;};const struct message *m=e->event;
            if(m->w==s->session_generation && (uintptr_t)m->l==s->async_generation && (s->async_pending || s->async_completed)) {
                s->async_wake_seen=1;if(s->async_pending || s->stream_active)(void)tw_source_collect_async(s,s->stream_active && s->held?0:2);async_notify_ready(s);
            }
        } else (void)tw_source_notify(s,0x101);
        return TWC_NOTDSEVENT;
    }
    const struct tw_event_backend *b=&s->event_backend;
    if((b->settings_event && b->settings_event(b->context,e->event)) ||
       (b->progress_event && b->progress_event(b->context,e->event))) {e->message=0;return TWC_DSEVENT;}
    return TWC_NOTDSEVENT;
}
static int retire_page(struct tw_source *s) {
    if(s->uncertain || (s->async_pending && !s->stream_active))return 0;
    if(s->held) {
        uint16_t busy=s->callback_busy;s->callback_busy=1;
        int cc=s->preview_held?s->preview_backend.release(s->preview_backend.context,&s->page):
            s->backend.release?s->backend.release(s->backend.context,&s->page):-1;s->callback_busy=busy;
        if(cc) {s->uncertain=1;return 0;}
        s->held=s->preview_held=0;zero(&s->page,sizeof(s->page));
    }
    zero(&s->palette,sizeof(s->palette));s->row=0;s->done=0;s->ready_event=s->page_exported=0;
    return 1;
}
static int retire_reset_page(struct tw_source *s) {
    if(s->uncertain)return 0;
    if(s->reset_held) {
        uint16_t busy=s->callback_busy;s->callback_busy=1;
        int cc=s->reset_preview_held?s->preview_backend.release(s->preview_backend.context,&s->reset_page):
            s->backend.release?s->backend.release(s->backend.context,&s->reset_page):-1;s->callback_busy=busy;
        if(cc) {s->uncertain=1;return 0;}
        s->reset_held=s->reset_preview_held=0;zero(&s->reset_page,sizeof(s->reset_page));
    }
    return 1;
}
static void promote_page(struct tw_source *s) {
    copy(&s->page,&s->pending_pages[0].page,sizeof(s->page));copy(&s->palette,&s->pending_pages[0].palette,sizeof(s->palette));
    s->pending_bytes-=s->page.bytes;s->held=1;s->page_exported=0;
    for(uint32_t i=1;i<s->pending_count;i++)copy(&s->pending_pages[i-1],&s->pending_pages[i],sizeof(*s->pending_pages));
    s->pending_count--;zero(&s->pending_pages[s->pending_count],sizeof(*s->pending_pages));
}
static int drop_page(struct tw_source *s) {
    if(s->stream_active && tw_source_collect_async(s,1)==TWC_ASYNC_PENDING)return 0;
    if(!retire_reset_page(s))return 0;
    if(!retire_page(s))return 0;
    while(s->pending_count) {promote_page(s);if(!retire_page(s))return 0;}
    if(s->async_backend.finish) {
        uint16_t busy=s->callback_busy;s->callback_busy=1;
        uint16_t cc=s->async_backend.finish(s->async_backend.context);s->callback_busy=busy;
        if(cc) {s->uncertain=1;return 0;}
    }
    s->pending_bytes=0;s->pending_unknown=s->pending_preview=s->preview_active=0;
    zero(&s->preview_region,sizeof(s->preview_region));s->preview_region_valid=0;
    s->async_error=s->async_completed=s->async_notified=s->async_wake_seen=0;reset_stream(s,0);return 1;
}
static int reset_pages(struct tw_source *s) {
    if((s->async_pending || s->stream_active) && tw_source_collect_async(s,1)==TWC_ASYNC_PENDING)return 0;
    if(s->uncertain)return 0;
    /* Detach the active bitmap before flushing the vector. A second active
     * bitmap cannot replace an unresolved previous lease. */
    if(s->held) {
        if(!retire_reset_page(s))return 0;
        copy(&s->reset_page,&s->page,sizeof(s->page));s->reset_held=1;s->reset_preview_held=s->preview_held;
        s->held=s->preview_held=0;zero(&s->page,sizeof(s->page));
    }
    if(!retire_page(s))return 0;
    while(s->pending_count) {promote_page(s);if(!retire_page(s))return 0;}
    /* The backend module and capture owner must outlive the retained bitmap.
     * Full teardown (including finish) happens at its next retirement. */
    if(!s->reset_held && s->async_backend.finish) {
        uint16_t busy=s->callback_busy;s->callback_busy=1;
        uint16_t cc=s->async_backend.finish(s->async_backend.context);s->callback_busy=busy;
        if(cc) {s->uncertain=1;return 0;}
    }
    s->pending_bytes=0;s->preview_active=s->pending_preview=0;
    zero(&s->preview_region,sizeof(s->preview_region));s->preview_region_valid=0;
    s->async_error=s->async_completed=s->async_notified=s->async_wake_seen=0;reset_stream(s,0);return 1;
}
uint16_t tw_source_settings_scan(struct tw_source *s,uint16_t job,void *parent) {
    if(!s || (job!=TWC_SETTINGS_PREVIEW && job!=TWC_SETTINGS_ACCEPT))return TWC_CC_BADVALUE;
    if(!s->settings_active || s->state!=5 || s->callback_busy || s->async_pending || s->acquiring || s->uncertain || s->held || !s->async_backend.start)return TWC_CC_SEQERROR;
    uint16_t pending_unknown=s->pending_unknown;
    if(!drop_page(s))return TWC_CC_OPERATIONERROR;
    s->pending_unknown=pending_unknown;
    struct tw_profile profile=s->profile;struct tw_rect_mils roi=s->scan_roi;uint16_t selected=s->selected_present,orientation=s->orientation;int16_t brightness=s->brightness;int32_t contrast=s->contrast;struct te_list edits;te_copy(&edits,&s->edits);
    s->callback_busy=1;
    if(job==TWC_SETTINGS_PREVIEW) {
        s->profile.x_dpi=s->profile.y_dpi=s->settings_shared_source && s->settings_paper_preview?300:150;
        s->profile.pixel_type=profile.pixel_type<=1?1:2;
        s->scan_roi=(struct tw_rect_mils){0,0,8500,11690};s->selected_present=0;s->orientation=0;s->brightness=0;s->contrast=0;te_reset(&s->edits);
    }
    struct tw_scan_request request;uint16_t cc=tw_source_scan_request(s,&request);
    if(!cc) {
        s->settings_job=job;s->settings_cancelled=0;s->async_generation++;s->acquiring=s->async_pending=1;
        reset_stream(s,job==TWC_SETTINGS_ACCEPT && s->stream_backend.receive);
        cc=s->async_backend.start(s->async_backend.context,s,parent);
        if(!cc && s->stream_active)s->acquiring=0;
    }
    s->profile=profile;s->scan_roi=roi;s->selected_present=selected;s->orientation=orientation;s->brightness=brightness;s->contrast=contrast;te_copy(&s->edits,&edits);
    if(job==TWC_SETTINGS_PREVIEW)s->profile.y_dpi=s->profile.x_dpi;
    s->callback_busy=0;
    if(cc) {
        if(cc==TWC_ASYNC_UNCERTAIN) {s->uncertain=1;return TWC_CC_OPERATIONERROR;}
        s->settings_job=s->acquiring=s->async_pending=0;reset_stream(s,0);return cc;
    }
    return 0;
}
static uint16_t settings_complete(struct tw_source *s,uint16_t cc) {
    uint16_t job=s->settings_job;
    s->callback_busy=1;uint16_t shown=s->settings_backend.complete(s->settings_backend.context,s,job,cc);s->callback_busy=0;
    if(shown==TWC_ASYNC_UNCERTAIN) {s->uncertain=1;s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;}
    if(job==TWC_SETTINGS_PREVIEW || s->settings_cancelled) {
        uint16_t closing=s->settings_cancelled;
        uint16_t preview=s->pending_preview;
        if(!drop_page(s)) {s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;}
        if(job==TWC_SETTINGS_PREVIEW && !cc && !shown && !closing) {s->pending_unknown=1;s->pending_preview=preview;}
        s->settings_job=0;s->state=5;s->condition=shown==TWC_ACQUIRE_CANCEL?0:shown?shown:cc==TWC_ACQUIRE_CANCEL?0:cc;
        if(closing)(void)tw_source_notify(s,0x102);
    } else if(shown) {s->condition=shown;return shown;}
    return cc;
}
uint16_t tw_source_settings_cancel(struct tw_source *s) {
    if(!s || !s->settings_active || s->callback_busy || s->uncertain || s->state<5 || s->state>6)return TWC_CC_SEQERROR;
    s->settings_cancelled=1;
    if(s->async_pending) {
        uint16_t stream=s->stream_active;
        uint16_t cc=tw_source_collect_async(s,1);
        if(cc==TWC_ASYNC_PENDING)return cc;
        if(s->uncertain)return TWC_CC_OPERATIONERROR;
        if(stream) {(void)settings_complete(s,cc);return s->uncertain?TWC_CC_OPERATIONERROR:0;}
        return 0; /* completion already released/cancelled and asked close */
    }
    if(!drop_page(s) || !clear_preview(s))return TWC_CC_OPERATIONERROR;
    s->settings_job=0;(void)tw_source_notify(s,0x102);return 0;
}
uint16_t tw_source_accept_preview(struct tw_source *s) {
    if(!s || !s->settings_active || s->state!=5 || s->callback_busy || s->uncertain ||
       s->async_pending || s->acquiring || s->held || s->pending_count || !s->preview_backend.count)return TWC_CC_SEQERROR;
    uint32_t count;uint16_t cc=preview_count(s,&count);if(cc)return cc;if(!count)return TWC_CC_BADVALUE;
    s->callback_busy=1;cc=s->settings_backend.complete(s->settings_backend.context,s,TWC_SETTINGS_ACCEPT,0);s->callback_busy=0;
    if(cc) {if(cc==TWC_ASYNC_UNCERTAIN)s->uncertain=1;return cc;}
    s->preview_active=1;s->settings_job=TWC_SETTINGS_ACCEPT;s->row=0;s->done=0;
    (void)tw_source_notify(s,TWC_XFERREADY);return 0;
}
uint16_t tw_source_set_settings_mode(struct tw_source *s,uint16_t shared,uint16_t paper) {
    if(!s || shared>1 || paper>1)return TWC_CC_BADVALUE;
    if(!s->configurable || (s->state!=4 && s->state!=5) || s->callback_busy || s->acquiring ||
       s->async_pending || s->held || s->pending_count || s->uncertain)return TWC_CC_SEQERROR;
    s->settings_shared_source=shared;s->settings_paper_preview=paper;return 0;
}
uint16_t tw_source_set_scan_contrast(struct tw_source *s,int32_t value) {
    if(!s)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5 && s->state!=6) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    if(value< -1000 || value>1000)return TWC_CC_BADVALUE;
    return tw_source_set_scan_edit(s,4,value);
}
const struct tw_rect_mils *tw_source_scan_region(const struct tw_source *s) {
    return !s?NULL:s->selected_present?&s->selected_roi:&s->scan_roi;
}
uint16_t tw_source_select_preview(struct tw_source *s,const struct tw_rect_mils *roi) {
    if(!s || !roi)return TWC_CC_BADVALUE;
    if(!s->configurable || !s->settings_active || s->settings_job!=TWC_SETTINGS_PREVIEW || s->state!=5 ||
       !s->held || s->acquiring || s->async_pending || s->uncertain)return TWC_CC_SEQERROR;
    if(roi->left || roi->top || !roi->right || roi->right>15000 || !roi->bottom || roi->bottom>15000)return TWC_CC_BADVALUE;
    s->selected_roi=s->selected_extent=*roi;s->selected_present=s->pending_preview=1;return 0;
}
uint16_t tw_source_clear_selected(struct tw_source *s) {
    if(!s)return TWC_CC_BADVALUE;
    if(s->acquiring || s->async_pending || s->uncertain)return TWC_CC_SEQERROR;
    s->selected_present=s->pending_preview=0;zero(&s->selected_roi,sizeof(s->selected_roi));zero(&s->selected_extent,sizeof(s->selected_extent));return 0;
}
uint16_t tw_source_set_scan_region(struct tw_source *s,const struct tw_rect_mils *roi) {
    if(!s || !roi)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    uint32_t w=s->selected_present && s->selected_extent.right>8500?s->selected_extent.right:8500;
    uint32_t h=s->selected_present && s->selected_extent.bottom>11690?s->selected_extent.bottom:11690;
    if(roi->left>=roi->right || roi->top>=roi->bottom || roi->right>w || roi->bottom>h)return TWC_CC_BADVALUE;
    struct tw_rect_mils *target=s->selected_present?&s->selected_roi:&s->scan_roi;*target=*roi;return 0;
}
uint16_t tw_source_set_scan_size_region(struct tw_source *s,const int32_t roi[4]) {
    if(!s || !roi)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    for(unsigned i=0;i<4;i++)if(roi[i]<-1000000 || roi[i]>1000000)return TWC_CC_BADVALUE;
    if(roi[0]>=roi[2] || roi[1]>=roi[3] || roi[2]-roi[0]>15000 || roi[3]-roi[1]>15000)return TWC_CC_BADVALUE;
    struct tw_rect_mils *target=s->selected_present?&s->selected_roi:&s->scan_roi;
    *target=(struct tw_rect_mils){(uint32_t)roi[0],(uint32_t)roi[1],(uint32_t)roi[2],(uint32_t)roi[3]};return 0;
}
uint16_t tw_source_set_scan_orientation(struct tw_source *s,uint16_t value) {
    if(!s)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    if(value>7)return TWC_CC_BADVALUE;
    struct te_list edits;uint16_t cc=tw_source_copy_scan_edits(s,&edits);if(cc)return cc;
    (void)te_clear(&edits,1);(void)te_clear(&edits,5);
    if(value&4) {cc=te_add(&edits,1,1);if(cc)return cc;}
    int32_t angle=(value&3)==3?-9000:(value&3)*9000;
    if(angle) {cc=te_add(&edits,5,angle);if(cc)return cc;}
    return tw_source_set_scan_edits(s,&edits);
}
static uint16_t scan_edits_supported(const struct te_list *edits) {
    if(!te_valid(edits))return TWC_CC_BADVALUE;
    for(uint32_t i=0;i<edits->count;i++) {
        uint32_t kind=edits->records[i].kind;int32_t value=edits->records[i].value;
        if((kind==0 || kind==1) && value!=0 && value!=1)return TWC_CC_BADVALUE;
        if(kind==5 && (value< -18000 || value>18000 || value%9000))return TWC_CC_BADVALUE;
        if((kind==2 || kind==3 || kind==4 || kind>=7) && (value< -1000 || value>1000))return TWC_CC_BADVALUE;
        if(kind==6 && value<=0)return TWC_CC_BADVALUE;
    }
    return 0;
}
uint16_t tw_source_copy_scan_edits(const struct tw_source *s,struct te_list *out) {
    if(!s || !out || !te_valid(&s->edits) || s->brightness< -1000 || s->brightness>1000 || s->contrast< -1000 || s->contrast>1000 || s->orientation>7)return TWC_CC_BADVALUE;
    uint16_t cc=scan_edits_supported(&s->edits);if(cc)return cc;
    struct te_list next;te_copy(&next,&s->edits);uint16_t orientation=0;
    if(te_get(&next,2,0)!=s->brightness)cc=te_set(&next,2,s->brightness,0);
    if(!cc && te_get(&next,4,0)!=s->contrast)cc=te_set(&next,4,s->contrast,0);
    if(!cc && (te_orientation(&next,&orientation) || orientation!=s->orientation)) {
        (void)te_clear(&next,1);(void)te_clear(&next,5);
        if(s->orientation&4)cc=te_add(&next,1,1);
        int32_t angle=(s->orientation&3)==3?-9000:(s->orientation&3)*9000;
        if(!cc && angle)cc=te_add(&next,5,angle);
    }
    if(!cc) {te_copy(out,&next);}
    return cc;
}
uint16_t tw_source_set_scan_edits(struct tw_source *s,const struct te_list *edits) {
    if(!s || !edits || !te_valid(edits))return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5 && s->state!=6) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    uint16_t cc=scan_edits_supported(edits);if(cc)return cc;
    uint16_t orientation;cc=te_orientation(edits,&orientation);if(cc)return cc;
    int32_t brightness=te_get(edits,2,0),contrast=te_get(edits,4,0);te_copy(&s->edits,edits);s->brightness=(int16_t)brightness;s->contrast=contrast;s->orientation=orientation;return 0;
}
uint16_t tw_source_set_scan_edit(struct tw_source *s,uint32_t kind,int32_t value) {
    if(!s || kind>=TE_KINDS)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5 && s->state!=6) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    struct te_list edits;uint16_t cc=tw_source_copy_scan_edits(s,&edits);if(cc)return cc;
    cc=te_set(&edits,kind,value,kind==6?100:0);return cc?cc:tw_source_set_scan_edits(s,&edits);
}
uint16_t tw_source_attach_palette(struct tw_source *s,const struct tw_page *page,const struct tw_palette *palette) {
    if(!s || !page)return TWC_CC_BADVALUE;
    if(!s->acquiring || s->held || s->uncertain || page!=&s->page)return TWC_CC_SEQERROR;
    if(!page->data || !page->lease || (palette && !tw_palette_valid(page,palette)))return TWC_CC_BADVALUE;
    if(palette) {s->palette.count=palette->count;copy(s->palette.colors,palette->colors,palette->count*4);zero(s->palette.colors+palette->count,(256-palette->count)*4);}
    else zero(&s->palette,sizeof(s->palette));
    return 0;
}
const struct tw_palette *tw_source_page_palette(const struct tw_source *s,const struct tw_page *page) {
    return s && page==&s->page && s->held && !s->uncertain && s->palette.count &&
        tw_palette_valid(page,&s->palette)?&s->palette:NULL;
}
static void palette8_convert(struct tw_palette8 *out,const struct tw_palette *palette) {
    out->count=256;out->type=0;
    for(unsigned i=0;i<256;i++) {
        out->colors[i].red=palette->colors[i][2];
        out->colors[i].green=palette->colors[i][1];
        out->colors[i].blue=palette->colors[i][0];
        /* The original does not assign TW_ELEMENT8.Index. */
    }
}
static uint16_t palette8_metadata_state(const struct tw_source *s) {
    if(!s)return TWC_CC_BADVALUE;
    return s->state<3 || s->state>7 || s->acquiring || s->async_pending || s->uncertain?TWC_CC_SEQERROR:0;
}
static int palette8_input_valid(const struct tw_source *s,const struct tw_palette *palette) {
    if(!palette)return 0;
    uintptr_t a=(uintptr_t)s,b=(uintptr_t)palette;
    if(a<=b?b-a<sizeof(*s):a-b<sizeof(*palette))return 0;
    return palette->count==256;
}
uint16_t tw_source_palette8_store(struct tw_source *s,unsigned slot,const struct tw_palette *palette) {
    uint16_t cc=palette8_metadata_state(s);if(cc)return cc;
    if(slot>TWC_PALETTE_WEB || !palette8_input_valid(s,palette))return TWC_CC_BADVALUE;
    palette8_convert(&s->palette8[slot],palette);return 0;
}
uint16_t tw_source_palette8_conversion(struct tw_source *s,const struct tw_palette *palette) {
    if(!s || !palette)return TWC_CC_BADVALUE;
    if(!s->acquiring || s->state!=4 || s->held || s->uncertain)return TWC_CC_SEQERROR;
    uintptr_t a=(uintptr_t)s,b=(uintptr_t)palette;
    if((a<=b?b-a<sizeof(*s):a-b<sizeof(*palette)) || !palette->count || palette->count>256)return TWC_CC_BADVALUE;
    /* Acquired conversion updates SYSTEM for1004 and DEFAULT otherwise,
     * before brightness/scaling/ordered edits. Short GetColors buffers in the
     * original leave an uninitialized stack tail; define unused colors as0. */
    struct tw_palette8 *out=&s->palette8[s->palette_selector==1004?TWC_PALETTE_SYSTEM:TWC_PALETTE_DEFAULT];
    out->count=256;out->type=0;
    for(unsigned i=0;i<256;i++) {
        out->colors[i].red=i<palette->count?palette->colors[i][2]:0;
        out->colors[i].green=i<palette->count?palette->colors[i][1]:0;
        out->colors[i].blue=i<palette->count?palette->colors[i][0]:0;
    }
    return 0;
}
uint16_t tw_source_palette8_preview(struct tw_source *s,uint16_t allocated,uint16_t bits,const struct tw_palette *palette) {
    uint16_t cc=palette8_metadata_state(s);if(cc)return cc;
    if(allocated>1 || (allocated && bits==8 && !palette8_input_valid(s,palette)))return TWC_CC_BADVALUE;
    if(allocated && bits==8)copy(&s->preview_palette,palette,sizeof(*palette));
    else zero(&s->preview_palette,sizeof(s->preview_palette));
    s->preview_allocated=allocated;s->preview_bits=bits;return 0;
}
uint16_t tw_source_palette8_selector(struct tw_source *s,uint32_t value) {
    if(!s)return TWC_CC_BADVALUE;
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if((s->state!=4 && s->state!=5 && s->state!=6) || s->acquiring || s->async_pending || s->held || s->uncertain)return TWC_CC_SEQERROR;
    s->palette_selector=value;return 0;
}
int tw_source_enable_palette8_system(struct tw_source *s,const struct tw_palette_system_backend *backend) {
    if(!s || !backend || !backend->read || s->state!=3 || s->owner || s->held || s->uncertain ||
       s->acquiring || s->palette8_system_backend.read)return 0;
    s->palette8_system_backend=*backend;return 1;
}
uint16_t tw_source_palette8_initialize(struct tw_source *s) {
    if(!s)return TWC_CC_BADVALUE;
    if(s->acquiring || s->async_pending)return TWC_CC_SEQERROR;
    struct tw_palette8 *fixed=&s->palette8[TWC_PALETTE_DEFAULT],*web=&s->palette8[TWC_PALETTE_WEB];
    fixed->count=web->count=256;fixed->type=web->type=0;
    for(unsigned i=0;i<256;i++) {
        fixed->colors[i].blue=(uint8_t)((i&3)*85);
        fixed->colors[i].green=(uint8_t)((255*((i>>2)&7)+3)/7);
        fixed->colors[i].red=(uint8_t)((255*((i>>5)&7)+3)/7);
        web->colors[i].blue=(uint8_t)(i<216?(i%6)*51:0);
        web->colors[i].green=(uint8_t)(i<216?((i/6)%6)*51:0);
        web->colors[i].red=(uint8_t)(i<216?(i/36)*51:0);
    }
    s->palette8_system.reserved=0;
    uint16_t cc=s->palette8_system_backend.read?
        s->palette8_system_backend.read(s->palette8_system_backend.context,&s->palette8_system):0;
    if(!cc && s->palette8_system.reserved>256)cc=TWC_CC_BADVALUE;
    s->palette8_error=cc;if(cc)return cc;
    unsigned n=s->palette8_system.reserved,first=n/2,last=n-first,count=n<256?n+1:256;
    struct tw_palette8 *system=&s->palette8[TWC_PALETTE_SYSTEM];system->count=256;system->type=0;
    for(unsigned i=0;i<256;i++) {
        struct tw_element8 *out=&system->colors[i];
        if(i>=count) {
            out->red=fixed->colors[i].red;out->green=fixed->colors[i].green;out->blue=fixed->colors[i].blue;
        } else if(i<first || i>=256-last) {
            out->red=s->palette8_system.colors[i][2];out->green=s->palette8_system.colors[i][1];out->blue=s->palette8_system.colors[i][0];
        } else out->red=out->green=out->blue=0;
    }
    return 0;
}
static uint16_t image_palette8(struct tw_source *s,uint16_t msg,void *data) {
    /* DS_Entry clears the condition, but unsupported messages leave it zero. */
    if(msg!=TWC_GET)return TWC_FAILURE;
    unsigned slot=s->palette_selector==1002?TWC_PALETTE_DEFAULT:
        s->palette_selector==1004?TWC_PALETTE_SYSTEM:TWC_PALETTE_WEB;
    if(s->preview_allocated==1 && s->preview_bits==8) {
        palette8_convert(&s->palette8[TWC_PALETTE_PREVIEW],&s->preview_palette);
        slot=TWC_PALETTE_PREVIEW;
    }
    if(s->state<4 || s->state>6)return fail(s,TWC_CC_SEQERROR);
    if(!data)return fail(s,TWC_CC_BADVALUE);
    copy(data,&s->palette8[slot],sizeof(struct tw_palette8));return TWC_SUCCESS;
}
static int valid_page_parts(const struct tw_profile *profile,const struct tw_page *p,const struct tw_palette *palette) {
    uint32_t row=p->pixel_type==0?(((p->width+7)/8+3)&~3u):p->width*(p->pixel_type==2?3u:1u);
    return p->data && p->lease && (uintptr_t)p->data<=UINTPTR_MAX-p->bytes && p->pixel_type<=3 && (p->pixel_type!=3 || tw_palette_valid(p,palette)) && p->width && p->width<=65535 && p->height && p->height<=65535 &&
        p->stride>=row && (p->pixel_type!=0 || !(p->stride&3)) && p->stride<=TWC_MIN_BUFFER &&
        p->height<=TWC_MAX_PAGE/p->stride && p->bytes==p->stride*p->height &&
        p->pixel_type==profile->pixel_type && p->x_dpi==profile->x_dpi && p->y_dpi==profile->y_dpi &&
        p->x_dpi>0 && p->x_dpi<=32767 && p->y_dpi>0 && p->y_dpi<=32767;
}
static int valid_page(const struct tw_source *s) {return valid_page_parts(&s->profile,&s->page,&s->palette);}
static uint16_t take_preview(struct tw_source *s) {
    uint32_t count;uint16_t cc=preview_count(s,&count);if(cc)return cc;if(!count)return TWC_CC_SEQERROR;
    s->callback_busy=1;cc=s->preview_backend.take(s->preview_backend.context,s,&s->page,&s->palette,s->palette8);s->callback_busy=0;
    s->held=!!(s->page.data || s->page.lease);s->preview_held=s->held;
    if(cc==TWC_ASYNC_UNCERTAIN || (cc && s->held) || (!cc && !valid_page(s))) {
        s->uncertain=1;return TWC_CC_OPERATIONERROR;
    }
    return cc;
}
static int distinct_pages(const struct tw_page *a,const struct tw_page *b) {
    return a->lease!=b->lease && !overlaps(a->data,a->bytes,b->data,b->bytes);
}
static uint16_t stream_uncertain(struct tw_source *s) {
    s->uncertain=1;s->condition=TWC_CC_OPERATIONERROR;return TWC_CC_OPERATIONERROR;
}
static uint16_t stream_receive(struct tw_source *s,int mode) {
    uint32_t used=s->pending_bytes+(s->held?s->page.bytes:0);
    if(used>TWC_MAX_PAGE || s->pending_count>s->pending_capacity)return stream_uncertain(s);
    uint32_t room=s->held && s->pending_count==s->pending_capacity?0:TWC_MAX_PAGE-used;
    struct tw_stream_update *u=&s->stream_update;zero(u,sizeof(*u));
    uint16_t busy=s->callback_busy;s->callback_busy=1;
    uint16_t cc=s->stream_backend.receive(s->stream_backend.context,mode,room,s->stream_revision,u);
    s->callback_busy=busy;
    if(cc) {
        if(cc==TWC_ASYNC_UNCERTAIN || u->has_page || u->image.page.data || u->image.page.lease)return stream_uncertain(s);
        if(cc!=TWC_ASYNC_PENDING)s->async_error=cc;
        return cc;
    }
    if(u->owner!=s->owner || u->session!=s->session_generation || u->generation!=s->async_generation ||
       !u->revision || u->revision<s->stream_revision || u->has_page>1 || u->more_pages>1 || u->ended>1 ||
       (u->ended && u->more_pages) || (s->stream_ended && !u->ended) ||
       (u->revision==s->stream_revision && (u->more_pages!=s->stream_more || u->ended!=s->stream_ended)) ||
       u->waiting>65535 || u->blocked_bytes>TWC_MAX_PAGE ||
       (u->has_page && (!u->image.page.data || !u->image.page.lease || u->blocked_bytes ||
        u->image_sequence!=s->stream_sequence+1 || u->image_sequence>65535)) ||
       (!u->has_page && (u->image.page.data || u->image.page.lease || u->image_sequence)) ||
       u->waiting>65535-(s->stream_sequence+u->has_page) ||
       (!u->has_page && ((u->blocked_bytes!=0)!=(u->waiting!=0))))return stream_uncertain(s);
    if(u->cache_valid>1 || (!u->cache_valid && u->cache_sequence) ||
       (u->cache_valid && (!u->cache_sequence || u->cache_sequence>65535 || u->cache_sequence<s->stream_cache_sequence)))return stream_uncertain(s);
    if(u->cache_valid)for(unsigned i=0;i<4;i++)if((u->palette8[i].count && u->palette8[i].count!=256) || u->palette8[i].type)return stream_uncertain(s);
    if(u->cache_valid && u->cache_sequence>s->stream_cache_sequence) {
        copy(s->palette8,u->palette8,sizeof(s->palette8));s->stream_cache_sequence=u->cache_sequence;
    }
    s->stream_revision=u->revision;s->stream_more=u->more_pages;s->stream_ended=u->ended;s->stream_waiting=u->waiting;
    if(!u->has_page)return 0;
    struct tw_page *p=&u->image.page;
    /* A malformed/aliased lease is retained, never guessed to be releasable. */
    if(overlaps(p->data,p->bytes,s,sizeof(*s)) ||
       overlaps(p->data,p->bytes,s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)) ||
       (s->held && !distinct_pages(&s->page,p)))return stream_uncertain(s);
    for(uint32_t i=0;i<s->pending_count;i++)if(!distinct_pages(&s->pending_pages[i].page,p))return stream_uncertain(s);
    if(!valid_page_parts(&s->profile,p,&u->image.palette) || p->bytes>room) {
        busy=s->callback_busy;s->callback_busy=1;
        int released=s->backend.release?s->backend.release(s->backend.context,p):-1;s->callback_busy=busy;
        if(released)return stream_uncertain(s);
        zero(&u->image,sizeof(u->image));u->has_page=0;s->stream_sequence=u->image_sequence;s->async_error=TWC_CC_BADVALUE;
        return TWC_CC_BADVALUE;
    }
    if(!s->held) {
        copy(&s->page,p,sizeof(*p));copy(&s->palette,&u->image.palette,sizeof(s->palette));
        s->held=1;s->row=s->done=s->page_exported=0;s->ready_event=s->async_completed=1;
    } else {
        copy(&s->pending_pages[s->pending_count],&u->image,sizeof(u->image));s->pending_count++;s->pending_bytes+=p->bytes;
    }
    s->stream_sequence=u->image_sequence;zero(&u->image,sizeof(u->image));u->has_page=0;return 0;
}
static uint16_t collect_stream(struct tw_source *s,int mode) {
    uint16_t received=0;
    if(mode!=1) {
        received=stream_receive(s,mode);
        if(s->uncertain)return TWC_CC_OPERATIONERROR;
    }
    if(s->async_pending) {
        const struct tw_source *snapshot=NULL;uint16_t busy=s->callback_busy;s->callback_busy=1;
        uint16_t cc=s->async_backend.collect(s->async_backend.context,mode==1?1:0,&snapshot);s->callback_busy=busy;
        if(cc==TWC_ASYNC_PENDING) {
            if(snapshot)return stream_uncertain(s);
            if(mode==1)return cc;
        } else {
            if(cc==TWC_ASYNC_UNCERTAIN || !snapshot || snapshot==s || snapshot->owner!=s->owner ||
               snapshot->session_generation!=s->session_generation || snapshot->async_generation!=s->async_generation ||
               snapshot->pending_pages!=s->pending_pages || snapshot->pending_capacity!=s->pending_capacity ||
               snapshot->held || snapshot->page.data || snapshot->page.lease || snapshot->pending_count || snapshot->pending_bytes)
                return stream_uncertain(s);
            s->async_pending=s->acquiring=0;
            s->preview_region=snapshot->preview_region;s->preview_region_valid=snapshot->preview_region_valid;
            copy(s->palette8,snapshot->palette8,sizeof(s->palette8));
            /* EndJob can race the receipt made before joining. Refresh the
             * coherent channel snapshot after the producer is known settled. */
            if(mode!=1) {
                received=stream_receive(s,0);
                if(s->uncertain)return TWC_CC_OPERATIONERROR;
            }
            if(cc)s->async_error=cc;
            else if(mode!=1 && !s->stream_ended)s->async_error=TWC_CC_BADVALUE;
        }
    }
    if(mode==1) {
        uint16_t busy=s->callback_busy;s->callback_busy=1;
        uint16_t cc=s->stream_backend.discard(s->stream_backend.context);s->callback_busy=busy;
        if(cc)return stream_uncertain(s);
        s->stream_waiting=s->stream_more=0;s->stream_ended=1;return s->async_error;
    }
    if(s->held || !s->async_pending) {
        s->async_completed=1;s->ready_event=1;
        if(!s->held && !s->stream_waiting && !s->async_error)s->async_error=TWC_ACQUIRE_CANCEL;
        if(s->settings_active && s->settings_job && !s->stream_ui_completed) {
            s->stream_ui_completed=1;return settings_complete(s,s->async_error);
        }
    }
    if(s->async_error)s->condition=s->async_error==TWC_ACQUIRE_CANCEL?0:s->async_error;
    return s->held?0:s->async_error?s->async_error:s->async_pending?TWC_ASYNC_PENDING:received;
}
uint16_t tw_source_enqueue_page(struct tw_source *s,const struct tw_page *p,const struct tw_palette *palette) {
    if(!s || !p)return TWC_CC_BADVALUE;
    if(!s->acquiring || s->held || s->uncertain || !s->pending_pages)return TWC_CC_SEQERROR;
    if(s->pending_count>=s->pending_capacity)return TWC_CC_LOWMEMORY;
    if(!valid_page(s) || !valid_page_parts(&s->profile,p,palette) ||
       (palette && !tw_palette_valid(p,palette)) || !distinct_pages(&s->page,p) ||
       s->pending_bytes>TWC_MAX_PAGE-s->page.bytes || p->bytes>TWC_MAX_PAGE-s->page.bytes-s->pending_bytes ||
       overlaps(s->page.data,s->page.bytes,s,sizeof(*s)) ||
       overlaps(s->page.data,s->page.bytes,s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)) ||
       overlaps(p->data,p->bytes,s,sizeof(*s)) ||
       overlaps(p->data,p->bytes,s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)) ||
       overlaps(p,sizeof(*p),s,sizeof(*s)) || overlaps(p,sizeof(*p),s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)) ||
       (palette && (overlaps(palette,sizeof(*palette),s,sizeof(*s)) ||
        overlaps(palette,sizeof(*palette),s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)))))return TWC_CC_BADVALUE;
    for(uint32_t i=0;i<s->pending_count;i++)if(!distinct_pages(&s->pending_pages[i].page,p))return TWC_CC_BADVALUE;
    struct tw_page_slot *slot=&s->pending_pages[s->pending_count];copy(&slot->page,p,sizeof(slot->page));zero(&slot->palette,sizeof(slot->palette));
    if(palette)copy(&slot->palette,palette,sizeof(slot->palette));
    s->pending_count++;s->pending_bytes+=p->bytes;return 0;
}
static int valid_result(const struct tw_source *s) {
    if(s->pending_count>s->pending_capacity || (s->pending_count && !s->pending_pages))return -1;
    for(uint32_t i=0;i<s->pending_count;i++) {
        const struct tw_page_slot *slot=&s->pending_pages[i];
        if(!distinct_pages(&s->page,&slot->page))return -1;
        for(uint32_t j=0;j<i;j++)if(!distinct_pages(&s->pending_pages[j].page,&slot->page))return -1;
    }
    if(!valid_page(s))return 0;
    uint32_t bytes=0;
    for(uint32_t i=0;i<s->pending_count;i++) {
        const struct tw_page_slot *slot=&s->pending_pages[i];
        if(!valid_page_parts(&s->profile,&slot->page,&slot->palette) || slot->page.bytes>TWC_MAX_PAGE-bytes)return 0;
        bytes+=slot->page.bytes;
    }
    return bytes==s->pending_bytes && bytes<=TWC_MAX_PAGE-s->page.bytes;
}
static uint32_t fixed_item(uint16_t whole) {struct tw_fix f={(int16_t)whole,0};uint32_t raw;copy(&raw,&f,4);return raw;}
static int cap_value(struct tw_source *s,uint16_t cap,uint16_t *type,uint32_t *value) {
    switch(cap) {
    case 1:*type=1;*value=s->configurable?(uint32_t)(int32_t)s->xfer_count:(uint16_t)s->xfer_count;return 1;
    case 0x100e:*type=6;*value=1;return 1;
    case 0x100b:*type=6;*value=s->indicators;return 1;
    case 0x100:*type=4;*value=0;return 1; /* TWCP_NONE */
    case 0x101:*type=4;*value=s->profile.pixel_type;return 1;
    case 0x102:*type=4;*value=s->configurable?s->units:0;return 1;
    case 0x103:*type=4;*value=s->xfer_mech;return 1;
    case 0x1118:*type=7;*value=fixed_item(s->profile.x_dpi);return 1;
    case 0x1119:*type=7;*value=fixed_item(s->profile.y_dpi);return 1;
    case 0x112b:*type=4;*value=s->configurable?s->bit_depth:s->profile.pixel_type==0?1:s->profile.pixel_type==2?24:8;return 1;
    case 0x1101:if(!s->configurable)return 0;*type=4;*value=(uint32_t)(int32_t)s->brightness;return 1;
    case 0x110c:if(!s->file_enabled)return 0;*type=1;*value=2;return 1;
    case 0x1111:case 0x1112:
        if(!s->configurable)return 0;
        *type=7;*value=tw_scan_physical_item(s,cap);return 1;
    case 0x111c:case 0x111f:case 0x1120:
        if(!s->configurable)return 0;
        *type=4;*value=cap==0x111c?1:0;return 1;
    default:return 0;
    }
}
static uint16_t capability(struct tw_source *s,uint16_t msg,struct tw_capability *c) {
    uint16_t type;uint32_t value;
    if(!c)return fail(s,TWC_CC_BADVALUE);
    /* Acquired DS_Entry has no MSG_QUERYSUPPORT branch. It clears the
     * condition and returns failure without touching the caller's container. */
    if(s->configurable && msg==TWC_QUERYSUPPORT)return fail(s,0);
    if(c->cap==0x1005 && msg!=TWC_QUERYSUPPORT) {
        static const uint16_t caps[]={1,0x100,0x101,0x102,0x103,0x1005,0x100b,0x100e,0x1118,0x1119,0x112b};
        static const uint16_t scan_caps[]={1,0x100,0x101,0x102,0x103,0x1005,0x100b,0x100e,0x1101,0x1111,0x1112,0x1118,0x1119,0x111c,0x111f,0x1120,0x112b};
        static const uint16_t file_caps[]={1,0x100,0x101,0x102,0x103,0x1005,0x100b,0x100e,0x1101,0x110c,0x1111,0x1112,0x1118,0x1119,0x111c,0x111f,0x1120,0x112b};
        uint32_t count=s->file_enabled?18:s->configurable?17:11;
        if(msg!=TWC_GET && !(s->configurable && (msg==TWC_GETCURRENT || msg==TWC_GETDEFAULT)))return fail(s,s->configurable?TWC_CC_CAPUNSUPPORTED:TWC_CC_CAPBADOPERATION);
        if(!s->backend.allocate || !s->backend.lock || !s->backend.unlock || !s->backend.free)return fail(s,TWC_CC_LOWMEMORY);
        void *handle=s->backend.allocate(s->backend.context,6+2*count);
        if(!handle)return fail(s,TWC_CC_LOWMEMORY);
        unsigned char *p=s->backend.lock(s->backend.context,handle);
        if(!p) {s->backend.free(s->backend.context,handle);return fail(s,TWC_CC_LOWMEMORY);}
        uint16_t item_type=4;copy(p,&item_type,2);copy(p+2,&count,4);copy(p+6,s->file_enabled?file_caps:s->configurable?scan_caps:caps,2*count);
        s->backend.unlock(s->backend.context,handle);c->container=3;c->handle=handle;return TWC_SUCCESS;
    }
    if(c->cap==0x1005 && msg==TWC_QUERYSUPPORT) {type=5;value=1|32;}
    else {
    if(!cap_value(s,c->cap,&type,&value))return fail(s,TWC_CC_CAPUNSUPPORTED);
    int unit_read=s->configurable && c->cap==0x102 &&
        (msg==TWC_GET || msg==TWC_GETCURRENT || msg==TWC_GETDEFAULT || msg==TWC_RESET);
    if(unit_read && msg==TWC_RESET) {
        if(s->state!=4)return fail(s,TWC_CC_SEQERROR);
        s->units=0;value=0;tw_scan_refresh_physical(s);
    }
    uint16_t unit_container=(c->container==4 || c->container==5)?c->container:s->units_default_container;
    int selection_read=s->configurable && c->cap!=0x102 &&
        (msg==TWC_GET || msg==TWC_GETCURRENT || msg==TWC_GETDEFAULT || msg==TWC_RESET);
    if(selection_read || (unit_read && unit_container==4)) {
        uint16_t item_type;uint32_t values[11],count,current,default_index;
        if(tw_scan_cap_enumeration(s,c->cap,&item_type,values,&count,&current,&default_index)) {
            if(msg==TWC_RESET && c->cap!=0x102) {
                if(s->state!=4)return fail(s,TWC_CC_SEQERROR);
                uint16_t cc=tw_scan_cap_reset(s,c->cap);if(cc)return fail(s,cc);
                (void)tw_scan_cap_enumeration(s,c->cap,&item_type,values,&count,&current,&default_index);
            }
            if(!s->backend.allocate || !s->backend.lock || !s->backend.unlock || !s->backend.free)return fail(s,TWC_CC_LOWMEMORY);
            uint32_t item_size=(item_type==4 || item_type==1)?2:4;
            void *handle=s->backend.allocate(s->backend.context,14+count*item_size);
            if(!handle)return fail(s,TWC_CC_LOWMEMORY);
            unsigned char *p=s->backend.lock(s->backend.context,handle);
            if(!p) {s->backend.free(s->backend.context,handle);return fail(s,TWC_CC_LOWMEMORY);}
            copy(p,&item_type,2);copy(p+2,&count,4);copy(p+6,&current,4);copy(p+10,&default_index,4);
            for(uint32_t i=0;i<count;i++) {
                if(item_size==2) {uint16_t item=(uint16_t)values[i];copy(p+14+i*item_size,&item,2);}
                else copy(p+14+i*item_size,&values[i],4);
            }
            s->backend.unlock(s->backend.context,handle);c->container=4;c->handle=handle;return TWC_SUCCESS;
        }
    }
    if(msg==TWC_SET) {
        if(s->state!=4)return fail(s,TWC_CC_SEQERROR);
        if(c->cap==0x100b) {
            uint16_t cc=tw_scan_indicators_container(s,c);
            /* Original reports SUCCESS even when its scalar decoder fails. */
            s->condition=cc;return TWC_SUCCESS;
        }
        if(c->cap==0x1111 || c->cap==0x1112 || (s->configurable && c->cap==0x100e))return fail(s,TWC_CC_CAPUNSUPPORTED);
        if(c->cap==0x102 && s->configurable) {
            uint16_t cc=tw_scan_units_container(s,c);tw_scan_refresh_physical(s);return cc?fail(s,cc):TWC_SUCCESS;
        }
        if(c->cap==0x1101 && s->configurable) {
            uint16_t cc=tw_scan_brightness_container(s,c);return cc?fail(s,cc):TWC_SUCCESS;
        }
        if(s->configurable) {
            uint16_t cc;
            if(c->cap==1)cc=tw_scan_count_container(s,c);
            else if(c->cap==0x1118 || c->cap==0x1119)cc=tw_scan_resolution_container(s,c);
            else if(c->cap==0x100 || c->cap==0x101 || c->cap==0x103 || c->cap==0x110c || c->cap==0x112b || c->cap==0x111c)
                cc=tw_scan_selection_container(s,c);
            else goto scalar_set;
            return cc?fail(s,cc):TWC_SUCCESS;
        }
scalar_set:
        if(c->container!=5 || !c->handle || !s->backend.lock || !s->backend.unlock)return fail(s,TWC_CC_BADVALUE);
        struct tw_onevalue *v=s->backend.lock(s->backend.context,c->handle);
        if(!v)return fail(s,TWC_CC_LOWMEMORY);
        uint16_t requested_type=v->type;uint32_t requested=v->item;s->backend.unlock(s->backend.context,c->handle);
        if(requested_type!=type)return fail(s,TWC_CC_BADVALUE);
        if(c->cap==1) {
            int16_t count=(int16_t)(uint16_t)requested;
            if(count!=1 && count!=-1)return fail(s,TWC_CC_BADVALUE);
            s->xfer_count=count;return TWC_SUCCESS;
        }
        if((type==1 || type==4 || type==6)?(uint16_t)requested!=(uint16_t)value:requested!=value)return fail(s,TWC_CC_BADVALUE);
        return TWC_SUCCESS;
    }
    if(msg!=TWC_GET && msg!=TWC_GETCURRENT && msg!=TWC_GETDEFAULT && msg!=TWC_RESET && msg!=TWC_QUERYSUPPORT)
        return fail(s,TWC_CC_CAPBADOPERATION);
    if(msg==TWC_RESET && s->state!=4)return fail(s,TWC_CC_SEQERROR);
    /* Original GETDEFAULT returns the current brightness. RESET explicitly
     * stores zero before it allocates the returned UINT16 ONEVALUE. */
    if(c->cap==0x1101 && msg==TWC_RESET) {s->brightness=0;(void)te_clear(&s->edits,2);value=0;}
    if(c->cap==0x100b && (msg==TWC_GETDEFAULT || msg==TWC_RESET)) {value=1;if(msg==TWC_RESET)s->indicators=1;}
    if(msg==TWC_RESET && c->cap==1) {s->xfer_count=s->configurable?-1:1;if(s->configurable)type=4;}
    if((msg==TWC_GETDEFAULT || msg==TWC_RESET) && c->cap==1)value=s->configurable?0xffffffffu:1;
    if(msg==TWC_QUERYSUPPORT) {type=5;value=(c->cap==0x1111 || c->cap==0x1112)?1|4|8|16|32:1|2|4|8|16|32;}
    }
    if(!s->backend.allocate || !s->backend.lock || !s->backend.unlock || !s->backend.free)return fail(s,TWC_CC_LOWMEMORY);
    void *handle=s->backend.allocate(s->backend.context,6);
    if(!handle)return fail(s,TWC_CC_LOWMEMORY);
    struct tw_onevalue *v=s->backend.lock(s->backend.context,handle);
    if(!v) {s->backend.free(s->backend.context,handle);return fail(s,TWC_CC_LOWMEMORY);}
    v->type=type;v->item=value;s->backend.unlock(s->backend.context,handle);c->container=5;c->handle=handle;
    return TWC_SUCCESS; /* Application owns this returned container. */
}
static uint16_t image_memory(struct tw_source *s,struct tw_image_memory *x) {
    if(s->uncertain)return fail(s,TWC_CC_OPERATIONERROR);
    if(!x || !x->memory.data || x->memory.length<TWC_MIN_BUFFER || x->memory.length>0x7fffffffu)return fail(s,TWC_CC_BADVALUE);
    if(s->state!=6 && s->state!=7)return fail(s,TWC_CC_SEQERROR);
    if(!s->held || s->done)return fail(s,TWC_CC_SEQERROR);
    s->page_exported=1;
    uint32_t reference=x->memory.flags&(8|16);
    if(reference!=8 && reference!=16)return fail(s,TWC_CC_BADVALUE);
    uint32_t logical=s->page.pixel_type==0?(s->page.width+7)/8:s->page.width*(s->page.pixel_type==2?3u:1u);
    uint32_t stride=(logical+3)&~3u,rows=x->memory.length/stride,remaining=s->page.height-s->row;
    if(rows>remaining)rows=remaining;
    x->compression=0;x->bytes_per_row=stride;x->columns=s->page.width;x->rows=0;
    x->x_offset=0;x->y_offset=s->row;x->bytes_written=0;s->state=7;
    void *target=x->memory.data;int locked=reference==16;
    if(locked) {
        if(!s->backend.lock || !s->backend.unlock)return fail(s,TWC_CC_LOWMEMORY);
        target=s->backend.lock(s->backend.context,x->memory.data);
        if(!target)return fail(s,TWC_CC_LOWMEMORY);
        if(s->memory_handle_size && x->memory.length>s->memory_handle_size(x->memory.data)) {
            s->backend.unlock(s->backend.context,x->memory.data);
            return fail(s,TWC_CC_BADVALUE);
        }
    }
    uint32_t bytes=rows*stride;
    int alias=overlaps(target,bytes,s->page.data,s->page.bytes) ||
        (s->pending_pages && overlaps(target,bytes,s->pending_pages,(size_t)s->pending_capacity*sizeof(*s->pending_pages)));
    for(uint32_t i=0;i<s->pending_count && !alias;i++)alias=overlaps(target,bytes,s->pending_pages[i].page.data,s->pending_pages[i].page.bytes);
    if(alias) {
        if(locked)s->backend.unlock(s->backend.context,x->memory.data);
        return fail(s,TWC_CC_BADVALUE);
    }
    int cancelled=0;
    for(uint32_t i=0;i<rows;i++) {
        if(s->memory_control.cancelled && s->memory_control.cancelled(s->memory_control.context)) {cancelled=1;break;}
        copy((unsigned char *)target+(size_t)i*stride,s->page.data+(size_t)s->row*s->page.stride,s->page.pixel_type==0?stride:logical);
        s->row++;x->rows++;x->bytes_written+=stride;
        if(s->memory_control.progress)s->memory_control.progress(s->memory_control.context,s->row,s->page.height);
    }
    if(locked)s->backend.unlock(s->backend.context,x->memory.data);
    if(cancelled) {if(!drop_page(s) || !clear_preview(s))return fail(s,TWC_CC_OPERATIONERROR);s->done=1;return TWC_CANCEL;}
    if(s->row==s->page.height) {s->done=1;return TWC_XFERDONE;}
    return TWC_SUCCESS;
}
static uint16_t image_native(struct tw_source *s,void *out) {
    if(s->state!=6 || !s->held || s->done || s->uncertain)return fail(s,TWC_CC_SEQERROR);
    if(s->xfer_mech!=0)return fail(s,TWC_CC_BADPROTOCOL);
    if(!out)return fail(s,TWC_CC_BADVALUE);
    s->page_exported=1;
    const struct tw_palette *palette=tw_source_page_palette(s,&s->page);
    uint32_t size;uint16_t cc=tw_dib_palette_size(&s->page,palette,&size);if(cc)return fail(s,cc);
    if(!s->backend.allocate || !s->backend.lock || !s->backend.unlock || !s->backend.free)return fail(s,TWC_CC_LOWMEMORY);
    void *handle=s->backend.allocate(s->backend.context,size);
    if(!handle)return fail(s,TWC_CC_LOWMEMORY);
    void *pixels=s->backend.lock(s->backend.context,handle);
    if(!pixels) {s->backend.free(s->backend.context,handle);return fail(s,TWC_CC_LOWMEMORY);}
    cc=tw_dib_palette_encode(&s->page,palette,pixels,size);s->backend.unlock(s->backend.context,handle);
    if(cc) {s->backend.free(s->backend.context,handle);return fail(s,cc);}
    /* The application owns the unlocked DIB handle. Source reset/close only
     * releases its separate immutable snapshot, never this returned handle. */
    copy(out,&handle,sizeof(handle));s->row=s->page.height;s->done=1;s->state=7;return TWC_XFERDONE;
}
uint16_t tw_source_entry(struct tw_source *s,const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    /* The studied source rejects a foreign app before changing its condition. */
    if(s->owner && (!origin || origin->id!=s->owner))return TWC_FAILURE;
    if(s->callback_busy)return TWC_FAILURE;
    /* Original memory export validates this header before waiting for a
     * worker or selecting/popping an image, including at invalid states. */
    if(!s->uncertain && !(s->async_error && !s->held) && dg==TWC_IMAGE && dat==TWC_IMAGE_MEMORY && msg==TWC_GET) {
        const struct tw_image_memory *x=data;
        if(!x || !x->memory.data || x->memory.length<TWC_MIN_BUFFER || x->memory.length>0x7fffffffu)return fail(s,TWC_CC_BADVALUE);
    }
    uint32_t generation=s->session_generation;
    if((s->async_pending || s->stream_active) && !s->uncertain)(void)tw_source_collect_async(s,0);
    async_notify_ready(s);
    if(generation!=s->session_generation)return msg==TWC_PROCESSEVENT?TWC_NOTDSEVENT:TWC_FAILURE;
    if(msg==TWC_PROCESSEVENT && s->event_backend.notify)return process_event(s,data);
    if(dg==TWC_CONTROL && dat==TWC_STATUS && msg==TWC_GET) {
        if(s->state<4 || s->state>7)return fail(s,TWC_CC_SEQERROR);
        if(!data)return fail(s,TWC_CC_BADVALUE);
        struct tw_status *status=data;status->condition=s->condition;status->reserved=0;s->condition=0;return TWC_SUCCESS;
    }
    s->condition=0;
    if(dg==TWC_IMAGE && msg==TWC_GET && s->preview_active && !s->held && s->state==6 &&
       (dat==TWC_IMAGE_INFO || dat==TWC_IMAGE_MEMORY || dat==TWC_IMAGE_NATIVE || dat==TWC_IMAGE_FILE)) {
        uint16_t cc;
        if(dat==TWC_IMAGE_INFO) {
            if(!data)return fail(s,TWC_CC_BADVALUE);
            s->callback_busy=1;cc=s->preview_backend.info(s->preview_backend.context,s,data);s->callback_busy=0;
            if(cc==TWC_ASYNC_UNCERTAIN) {s->uncertain=1;cc=TWC_CC_OPERATIONERROR;}
            return cc?fail(s,cc):TWC_SUCCESS;
        }
        if(dat==TWC_IMAGE_NATIVE && (!data || s->xfer_mech!=0))return fail(s,s->xfer_mech!=0?TWC_CC_BADPROTOCOL:TWC_CC_BADVALUE);
        if(dat==TWC_IMAGE_FILE && (!s->file_enabled || s->xfer_mech!=1 || !s->file_path[0]))
            return fail(s,!s->file_enabled || s->xfer_mech!=1?TWC_CC_BADPROTOCOL:TWC_CC_BADVALUE);
        cc=take_preview(s);if(cc)return fail(s,cc);
    }
    if(dg==TWC_IMAGE && msg==TWC_GET && s->stream_active && !s->held && (s->state==6 || s->state==7) &&
       (dat==TWC_IMAGE_INFO || dat==TWC_IMAGE_MEMORY || dat==TWC_IMAGE_NATIVE || dat==TWC_IMAGE_FILE)) {
        if(tw_source_collect_async(s,2)==TWC_ASYNC_PENDING)return fail(s,TWC_CC_OPERATIONERROR);
    }
    if(dg==TWC_IMAGE && msg==TWC_GET && (dat==TWC_IMAGE_MEMORY || dat==TWC_IMAGE_NATIVE || dat==TWC_IMAGE_FILE)) {
        if(s->async_pending && !s->stream_active)return fail(s,s->uncertain?TWC_CC_OPERATIONERROR:TWC_CC_SEQERROR);
        if(s->async_error && !s->uncertain && !s->held) {(void)tw_source_notify(s,0x102);return TWC_CANCEL;}
    }
    if(dg==TWC_IMAGE && dat==TWC_PALETTE8)return image_palette8(s,msg,data);
    if(dg==TWC_IMAGE && dat==TWC_IMAGE_MEMORY && msg==TWC_GET) {
        s->callback_busy=1;uint16_t result=image_memory(s,data);s->callback_busy=0;return result;
    }
    if(dg==TWC_CONTROL && dat==TWC_UI && msg==TWC_ENABLEDS)(void)tw_source_palette8_initialize(s);
    if(dg==TWC_CONTROL && dat==TWC_IDENTITY) {
        if(msg==TWC_GET) {if(!data)return fail(s,TWC_CC_BADVALUE);copy(data,&s->identity,156);return TWC_SUCCESS;}
        if(msg==TWC_OPENDS) {
            if(s->state!=3)return fail(s,TWC_CC_SEQERROR);
            if(!origin || !origin->id || !data)return fail(s,TWC_CC_BADVALUE);
            s->owner=origin->id;s->identity.id=((struct tw_identity *)data)->id;s->xfer_count=1;
            s->settings_shared_source=s->settings_paper_preview=0;
            copy(&s->application,origin,sizeof(s->application));s->session_generation++;s->close_requested=0;
            if(s->configurable) {const struct tw_rect_mils full={0,0,8500,11690};s->profile=s->defaults;s->scan_roi=full;(void)tw_source_clear_selected(s);s->xfer_mech=0;s->units=0;s->bit_depth=s->profile.pixel_type==0?1:s->profile.pixel_type==2?24:8;s->brightness=0;s->contrast=0;s->orientation=0;te_reset(&s->edits);s->xfer_count=-1;tw_scan_refresh_physical(s);}
            if(s->file_enabled) {for(unsigned i=0;i<260;i++)s->file_path[i]=0;s->file_setup_format=2;}
            s->state=4;return TWC_SUCCESS;
        }
        if(msg==TWC_CLOSEDS) {
            if(s->state<4 || s->state>7)return fail(s,TWC_CC_SEQERROR);
            if(s->async_pending && tw_source_collect_async(s,1)==TWC_ASYNC_PENDING)return fail(s,TWC_CC_OPERATIONERROR);
            if(!drop_page(s) || !close_windows(s))return fail(s,TWC_CC_OPERATIONERROR);
            s->condition=0;
            s->owner=0;s->state=3;s->session_generation++;s->close_requested=0;s->settings_active=s->settings_job=s->settings_cancelled=0;zero(&s->application,sizeof(s->application));return TWC_SUCCESS;
        }
        return fail(s,TWC_CC_BADPROTOCOL);
    }
    /* Pending consumers in the original dispatcher have their own state
     * rules, including GET and nonzero ENDXFER in states3/4/5/8. */
    int pending_dispatch=dg==TWC_CONTROL && dat==TWC_PENDING &&
        (msg==TWC_GET || msg==TWC_ENDXFER || msg==TWC_RESET) && s->state>=3 && s->state<=8;
    if((s->state<4 || s->state>7) && !pending_dispatch)return fail(s,TWC_CC_SEQERROR);
    if(s->uncertain)return fail(s,TWC_CC_OPERATIONERROR);
    if(dg==TWC_CONTROL) {
        if(dat==TWC_CAPABILITY)return capability(s,msg,data);
        if(dat==TWC_SETUP_FILE && s->file_enabled) {uint16_t cc=tw_file_setup(s,msg,data);return cc?fail(s,cc):TWC_SUCCESS;}
        if(dat==TWC_SETUP_MEMORY && msg==TWC_GET) {
            if(s->state==7)return fail(s,TWC_CC_SEQERROR);
            if(!data)return fail(s,TWC_CC_BADVALUE);
            struct tw_setup_memory *m=data;m->minimum=16384;m->maximum=0x7fffffff;m->preferred=0x200000;return TWC_SUCCESS;
        }
        if(dat==TWC_XFERGROUP && msg==TWC_GET) {if(!data)return fail(s,TWC_CC_BADVALUE);*(uint32_t *)data=2;return TWC_SUCCESS;}
        if(dat==TWC_UI && msg==TWC_ENABLEDS) {
            if(s->state!=4)return fail(s,TWC_CC_SEQERROR);
            if(!data)return fail(s,TWC_CC_BADVALUE);
            struct tw_ui *ui=data;
            if(ui->show_ui) {
                if(!s->settings_backend.open)return fail(s,TWC_CC_OPERATIONERROR);
                s->settings_generation++;s->settings_active=1;s->settings_job=s->settings_cancelled=0;s->state=5;ui->modal_ui=0;
                s->callback_busy=1;uint16_t cc=s->settings_backend.open(s->settings_backend.context,s,ui->parent);s->callback_busy=0;
                if(cc) {
                    if(cc==TWC_ASYNC_UNCERTAIN) {s->uncertain=1;return fail(s,TWC_CC_OPERATIONERROR);}
                    s->settings_active=0;s->state=4;return fail(s,cc);
                }
                return TWC_SUCCESS;
            }
            if(!s->backend.acquire)return fail(s,TWC_CC_NODS);
            if(s->async_backend.start) {
                struct tw_scan_request request;uint16_t cc=tw_source_scan_request(s,&request);if(cc)return fail(s,cc);
                zero(&s->page,sizeof(s->page));zero(&s->palette,sizeof(s->palette));s->row=0;s->done=0;
                s->async_completed=s->async_notified=s->async_wake_seen=s->async_error=s->ready_event=0;
                s->pending_unknown=1;s->pending_preview=0;s->async_generation++;s->acquiring=1;s->async_pending=1;ui->modal_ui=0;
                reset_stream(s,s->stream_backend.receive!=NULL);
                cc=s->async_backend.start(s->async_backend.context,s,ui->parent);
                if(cc) {
                    if(cc==TWC_ASYNC_UNCERTAIN) {s->uncertain=1;return fail(s,TWC_CC_OPERATIONERROR);}
                    s->acquiring=0;s->async_pending=0;reset_stream(s,0);return fail(s,cc);
                }
                if(s->stream_active)s->acquiring=0;
                s->state=6;return TWC_SUCCESS;
            }
            zero(&s->page,sizeof(s->page));zero(&s->palette,sizeof(s->palette));s->pending_unknown=1;s->pending_preview=0;s->acquiring=1;
            uint16_t cc=s->backend.acquire(s->backend.context,&s->page);s->acquiring=0;
            if(cc) {
                if(s->page.data || s->page.lease || s->pending_count) {s->uncertain=1;s->held=!!(s->page.data || s->page.lease);return fail(s,TWC_CC_OPERATIONERROR);}
                if(cc==TWC_ACQUIRE_CANCEL)return TWC_CANCEL;
                return fail(s,cc);
            }
            s->held=1;s->page_exported=0;
            int valid=valid_result(s);
            if(valid<0) {s->uncertain=1;return fail(s,TWC_CC_OPERATIONERROR);}
            if(!valid) {if(!drop_page(s))return fail(s,TWC_CC_OPERATIONERROR);return fail(s,TWC_CC_BADVALUE);}
            ui->modal_ui=0;s->row=0;s->done=0;s->state=s->event_backend.notify?6:5;s->ready_event=1;return TWC_SUCCESS;
        }
        if(dat==TWC_UI && msg==TWC_DISABLEDS) {
            if(s->state<5 || s->state>7)return fail(s,TWC_CC_SEQERROR);
            if(s->async_pending && tw_source_collect_async(s,1)==TWC_ASYNC_PENDING)return fail(s,TWC_CC_OPERATIONERROR);
            if(!drop_page(s) || !close_windows(s))return fail(s,TWC_CC_OPERATIONERROR);
            s->condition=0;
            s->state=4;s->settings_active=s->settings_job=s->settings_cancelled=0;return TWC_SUCCESS;
        }
        if(dat==TWC_EVENT && msg==TWC_PROCESSEVENT) {
            if(s->state<5)return fail(s,TWC_CC_SEQERROR);
            if(!data)return fail(s,TWC_CC_BADVALUE);
            struct tw_event *event=data;event->message=0;
            if(s->ready_event && s->backend.is_event && s->backend.is_event(s->backend.context,event->event)) {
                event->message=TWC_XFERREADY;s->ready_event=0;s->state=6;return TWC_DSEVENT;
            }
            return TWC_NOTDSEVENT;
        }
        if(dat==TWC_PENDING) {
            if(!data)return fail(s,TWC_CC_BADVALUE);
            struct tw_pending *p=data;
            if(msg==TWC_GET) {
                if((s->state<4 || s->state>7) && s->pending_unknown!=1)return fail(s,TWC_CC_SEQERROR);
                uint32_t available=s->pending_count+(s->held && !s->page_exported && !s->preview_held)+s->stream_waiting;
                if(s->async_pending && (!s->stream_active || !available) && tw_source_collect_async(s,2)==TWC_ASYNC_PENDING)return fail(s,TWC_CC_OPERATIONERROR);
                if(s->uncertain)return fail(s,TWC_CC_OPERATIONERROR);
                uint32_t preview=0;if(preview_count(s,&preview))return fail(s,TWC_CC_OPERATIONERROR);
                uint32_t count=s->pending_count+(s->held && !s->page_exported && !s->preview_held)+s->stream_waiting+
                    (s->preview_backend.count?preview:s->state==5?s->pending_preview:0);
                p->count=(uint16_t)(count && s->pending_unknown?65535:count);return TWC_SUCCESS;
            }
            if(msg==TWC_ENDXFER || msg==TWC_RESET) {
                if(msg==TWC_RESET) {
                    if(s->state!=6 && s->state!=7)return fail(s,TWC_CC_SEQERROR);
                    if(!reset_pages(s) || !clear_preview(s))return fail(s,TWC_CC_OPERATIONERROR);
                    p->count=0;s->state=5;s->condition=0;return TWC_SUCCESS;
                }
                if(s->state!=6 && s->state!=7) {
                    /* END always retires the active export, even if Count0
                     * subsequently fails the sequence check. Nonzero input
                     * is preserved and enters6 without flushing the vector. */
                    uint16_t retained=s->reset_held;
                    if(!retire_reset_page(s) || !retire_page(s))return fail(s,TWC_CC_OPERATIONERROR);
                    if(retained && !s->pending_count && !s->stream_active && s->async_backend.finish) {
                        uint16_t busy=s->callback_busy;s->callback_busy=1;
                        uint16_t cc=s->async_backend.finish(s->async_backend.context);s->callback_busy=busy;
                        if(cc) {s->uncertain=1;return fail(s,TWC_CC_OPERATIONERROR);}
                    }
                    if(!p->count)return fail(s,TWC_CC_SEQERROR);
                    uint32_t count;if(preview_count(s,&count))return fail(s,TWC_CC_OPERATIONERROR);
                    if(count)s->preview_active=1;
                    s->state=6;return TWC_SUCCESS;
                }
                if(msg==TWC_ENDXFER && s->state==7 && s->preview_active) {
                    uint32_t count;if(preview_count(s,&count))return fail(s,TWC_CC_OPERATIONERROR);
                    if(count) {
                        if(!retire_page(s))return fail(s,TWC_CC_OPERATIONERROR);
                        p->count=(uint16_t)count;s->state=6;return TWC_SUCCESS;
                    }
                }
                if(msg==TWC_ENDXFER && s->state==7 && s->stream_active && (s->stream_more || s->pending_count || s->stream_waiting)) {
                    if(!retire_page(s))return fail(s,TWC_CC_OPERATIONERROR);
                    if(s->pending_count)promote_page(s);
                    s->state=6;
                    (void)tw_source_collect_async(s,0);
                    if(s->uncertain)return fail(s,TWC_CC_OPERATIONERROR);
                    uint32_t count=s->pending_count+s->held+s->stream_waiting;
                    p->count=(uint16_t)(s->stream_more?65535:count);return TWC_SUCCESS;
                }
                if(s->async_pending && tw_source_collect_async(s,1)==TWC_ASYNC_PENDING)return fail(s,TWC_CC_OPERATIONERROR);
                if(msg==TWC_ENDXFER && s->state==7 && s->pending_count) {
                    uint16_t count=(uint16_t)s->pending_count;
                    if(!retire_page(s))return fail(s,TWC_CC_OPERATIONERROR);
                    promote_page(s);p->count=count;s->state=6;return TWC_SUCCESS;
                }
                if(s->state==6 && (!reset_pages(s) || !clear_preview(s)))return fail(s,TWC_CC_OPERATIONERROR);
                if(!drop_page(s) || (s->state!=6 && !clear_preview(s)))return fail(s,TWC_CC_OPERATIONERROR);
                p->count=0;s->state=6;s->condition=0;
                if(s->event_backend.notify)(void)tw_source_notify(s,0x102);
                return TWC_SUCCESS;
            }
        }
    } else if(dg==TWC_IMAGE) {
        if(dat==TWC_IMAGE_LAYOUT && s->configurable) {
            uint16_t cc=tw_scan_layout(s,msg,data);return cc?fail(s,cc):TWC_SUCCESS;
        }
        if(dat==TWC_IMAGE_NATIVE && msg==TWC_GET)return image_native(s,data);
        if(dat==TWC_IMAGE_FILE && msg==TWC_GET && s->file_enabled) {
            uint16_t cc=tw_file_transfer(s);return cc?fail(s,cc):TWC_XFERDONE;
        }
        if(dat==TWC_IMAGE_INFO && msg==TWC_GET) {
            if((s->state!=6 && s->state!=7) || !s->held)return fail(s,TWC_CC_SEQERROR);
            if(!data)return fail(s,TWC_CC_BADVALUE);
            uint16_t cc=tw_source_describe_page(&s->page,data);return cc?fail(s,cc):TWC_SUCCESS;
        }
    }
    return fail(s,TWC_CC_BADPROTOCOL);
}
uint16_t tw_source_describe_page(const struct tw_page *p,struct tw_image_info *i) {
    if(!p || !i || !p->width || !p->height || p->width>0x7fffffffu || p->height>0x7fffffffu ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 || p->pixel_type>3)return TWC_CC_BADVALUE;
    zero(i,sizeof(*i));i->x_dpi.whole=(int16_t)p->x_dpi;i->y_dpi.whole=(int16_t)p->y_dpi;
    i->width=(int32_t)p->width;i->height=(int32_t)p->height;i->samples=p->pixel_type==2?3:1;
    for(int n=0;n<i->samples;n++)i->bits[n]=p->pixel_type==0?1:8;
    i->bits_per_pixel=(int16_t)(p->pixel_type==0?1:8*i->samples);i->pixel_type=(int16_t)p->pixel_type;return 0;
}
