/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_settings_win32.h"
#include "twain_settings_win32_api.h"
#include "twain_stream_win32.h"
#include "twain_progress_win32.h"
#include "twain_preview.h"
#include "twain_dib.h"
#include "scanner_capture_win32.h"
#include "scan_orientation.h"
#include "scan_preview_edit.h"
#include "scan_edit_order.h"
#include "twain_dimensions.h"
#include "twain_size_edit.h"
#include "twain_number.h"
#include "scan_image_list.h"
#include "scan_image_edits.h"
#include "twain_settings_transition.h"
struct preview_image {
    struct tw_page page;
    struct te_list edits;
    struct tw_rect_mils extent,region,selected_roi;
    struct ts_rect size_region;
    unsigned size_pending;
    unsigned char pixels[];
};
static struct {
    void *module,*window,*parent,*pane,*heap;
    struct tw_source *source;
    uint32_t thread,session,generation;
    uintptr_t timer;
    unsigned alive,uncertain,init_error,auto_fired,queued,image_ready;
    unsigned char *original_pixels,*scaled,*workspace,*dib,*oriented,*edited;
    struct tw_page original;
    struct tw_palette palette,preview_cache;
    uint32_t width,height,bitmap_width,bitmap_height,dib_header;
    unsigned subclassed,dragging;
    int drag_handle;int32_t drag_x,drag_y;
    uint32_t physical_width,physical_height;
    struct ts_rect bounds,tracker,drag_tracker;
    struct tw_rect_mils region,visual_region,drag_region,drag_visual;
    unsigned has_palette,tracker_valid,keep_ratio,ratio_reset,controls_ready;
    uint16_t orientation,pending_orientation;
    uint16_t dimension_unit;
    uint32_t ratio_width,ratio_height;
    struct ts_rect size_region,size_tracker_bounds;
    struct tz_input size_input;
    double size_ratio;
    unsigned size_pending,size_invalid,size_updating,size_deferred,size_physical_edit,size_tracker_hold;
    uint16_t size_tracker_orientation;
    struct te_list edits,defaults;
    struct sil_list images;
    void *image_slots[8]; /* One joined, bounded batch; New Scan flushes it. */
    struct preview_image *current,*unpublished;
    uint32_t image_bytes,changed_kinds;
    int32_t selected_index,last_selected;
    uint16_t format_pixel;
    unsigned modal,empty_controls,rescan_required;
    struct tw_source transfer_snapshot; /* Serialized borrowed render metadata. */
} view;
static const uint16_t resolutions[]={75,100,150,200,300,600,1200,2400,4800,9600,19200};
static const uint16_t pixels[]={2,1,0,3};
static const uint16_t percentages[]={50,100,150,200,300,400,600};
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static void copy(void *to,const void *from,size_t n) {unsigned char *d=to;const unsigned char *s=from;for(size_t i=0;i<n;i++)d[i]=s[i];}
static int gui(void) {return !view.module || view.thread==GetCurrentThreadId();}
static void label(int id,const char *text) {uint16_t value[96];unsigned i=0;for(;i<95 && text[i];i++)value[i]=(unsigned char)text[i];value[i]=0;(void)SetDlgItemTextW(view.window,id,value);}
static void status(const char *text) {label(1012,text);}
static uint16_t queue(uint16_t);
static uint16_t render(struct tw_source *);
static uint16_t size_commit(struct tz_input *);
static void navigation(void) {
    if(!view.alive)return;
    const int ids[]={1067,1068,1069,1071};
    for(unsigned i=0;i<4;i++) {void *control=GetDlgItem(view.window,ids[i]);if(control)(void)ShowWindow(control,view.images.count>1);}
    (void)SendDlgItemMessageW(view.window,1067,0x465,0,view.images.count?view.images.count-1:0);
    (void)SendDlgItemMessageW(view.window,1067,0x467,0,view.images.current<0?0:view.images.current);
    (void)SetDlgItemInt(view.window,1068,view.images.current<0?0:(uint32_t)view.images.current+1,0);
    (void)SetDlgItemInt(view.window,1069,view.images.count,0);
}
static void save_image(void) {
    if(!view.current)return;
    te_copy(&view.current->edits,&view.edits);view.current->region=view.region;
    view.current->selected_roi=view.source->selected_roi;
    view.current->size_region=view.size_region;view.current->size_pending=view.size_pending;
}
static void size_ratio_refresh(void) {
    intptr_t scale=SendDlgItemMessageW(view.window,1020,0x147,0,0);
    if(scale>=0 && scale<7)(void)tz_scaled_ratio((uint32_t)(view.size_region.right-view.size_region.left),(uint32_t)(view.size_region.bottom-view.size_region.top),percentages[scale],view.pending_orientation,&view.size_ratio);
}
static void dimensions_display(void) {
    if(!view.alive || !view.window || !view.source)return;
    intptr_t dpi=SendDlgItemMessageW(view.window,1016,0x147,0,0),scale=SendDlgItemMessageW(view.window,1020,0x147,0,0);
    if(dpi<0 || dpi>=11 || scale<0 || scale>=7)return;
    struct td_layout result;
    if(td_prepare((uint32_t)(view.size_region.right-view.size_region.left),(uint32_t)(view.size_region.bottom-view.size_region.top),resolutions[dpi],percentages[scale],view.dimension_unit,view.pending_orientation,0,&result))return;
    unsigned updating=view.size_updating;view.size_updating=1;
    if(!view.size_deferred) {
        (void)SetDlgItemTextW(view.window,1007,result.text[0]);(void)SetDlgItemTextW(view.window,1008,result.text[1]);view.size_invalid=0;
    }
    for(unsigned pair=1;pair<2;pair++) {
        uint16_t text[64];unsigned n=0;
        for(unsigned i=0;i<24 && result.text[2*pair][i];i++)text[n++]=result.text[2*pair][i];
        text[n++]=' ';text[n++]='x';text[n++]=' ';
        for(unsigned i=0;i<24 && result.text[2*pair+1][i];i++)text[n++]=result.text[2*pair+1][i];
        text[n]=0;(void)SetDlgItemTextW(view.window,1151+(int)pair,text);
    }
    view.size_updating=updating;
}
static void dimensions_write(void) {
    if(!view.size_pending)view.size_region=(struct ts_rect){(int32_t)view.region.left,(int32_t)view.region.top,(int32_t)view.region.right,(int32_t)view.region.bottom};
    uint32_t values[]={view.region.left,view.region.top,view.region.right-view.region.left,view.region.bottom-view.region.top};
    for(unsigned i=0;i<4;i++) {uint16_t text[8];if(!ts_format_mils(values[i],text,8))(void)SetDlgItemTextW(view.window,1110+(int)i,text);}
    dimensions_display();
}
static void visual(void) {
    view.tracker_valid=0;
    if(!view.image_ready || !view.physical_width || !view.physical_height)return;
    struct ts_rect area;if(!GetClientRect(view.pane,&area))return;
    int32_t x=area.left+(area.right-area.left-(int32_t)view.width)/2,y=area.top+(area.bottom-area.top-(int32_t)view.height)/2;
    view.bounds=(struct ts_rect){x,y,x+(int32_t)view.width,y+(int32_t)view.height};view.visual_region=view.region;
    unsigned hold=view.size_tracker_hold && view.size_tracker_orientation==view.orientation && view.bounds.left==view.size_tracker_bounds.left && view.bounds.top==view.size_tracker_bounds.top && view.bounds.right==view.size_tracker_bounds.right && view.bounds.bottom==view.size_tracker_bounds.bottom;
    if(view.visual_region.right>view.physical_width)view.visual_region.right=view.physical_width;
    if(view.visual_region.bottom>view.physical_height)view.visual_region.bottom=view.physical_height;
    if(view.visual_region.left>=view.visual_region.right || view.visual_region.top>=view.visual_region.bottom)view.visual_region=(struct tw_rect_mils){0,0,view.physical_width,view.physical_height};
    if(hold)view.tracker_valid=1;
    else {view.size_tracker_hold=0;if(!ts_to_oriented(&view.bounds,view.physical_width,view.physical_height,&view.visual_region,view.orientation,&view.tracker) && view.tracker.left<view.tracker.right && view.tracker.top<view.tracker.bottom)view.tracker_valid=1;}
    if(view.tracker_valid) {
        if(view.ratio_reset && !view.dragging) {view.ratio_width=(uint32_t)(view.tracker.right-view.tracker.left);view.ratio_height=(uint32_t)(view.tracker.bottom-view.tracker.top);view.ratio_reset=0;}
    }
}
static void stop_drag(int restore,int publish) {
    if(!view.dragging)return;
    view.dragging=0;
    if(restore) {view.region=view.drag_region;visual();dimensions_write();}
    if(GetCapture()==view.pane)(void)ReleaseCapture();
    if(view.alive && view.pane)(void)InvalidateRect(view.pane,NULL,1);
    if(publish)(void)queue(TWC_SETTINGS_REGION);
}
static uint16_t dimensions_value(struct tw_rect_mils *out) {
    uint32_t values[4];
    for(unsigned i=0;i<4;i++) {uint16_t text[32];uint32_t n=GetDlgItemTextW(view.window,1110+(int)i,text,32);if(n>=31 || ts_parse_mils(text,n,&values[i]))return TWC_CC_BADVALUE;}
    uint32_t w=view.source->selected_present && view.physical_width>8500?view.physical_width:8500;
    uint32_t h=view.source->selected_present && view.physical_height>11690?view.physical_height:11690;
    if(!values[2] || !values[3] || values[0]>w || values[1]>h || values[2]>w-values[0] || values[3]>h-values[1])return TWC_CC_BADVALUE;
    *out=(struct tw_rect_mils){values[0],values[1],values[0]+values[2],values[1]+values[3]};return 0;
}
static uint16_t dimensions_read(int refresh) {
    struct tw_rect_mils roi=view.region;unsigned preserve=view.size_pending && !view.size_physical_edit;
    uint16_t cc=preserve?0:dimensions_value(&roi);if(cc)return cc;if(view.pending_orientation>7)return TWC_CC_BADVALUE;
    cc=tw_source_set_scan_edits(view.source,&view.defaults);if(cc)return cc;
    if(!preserve) {cc=tw_source_set_scan_region(view.source,&roi);if(cc)return cc;}
    unsigned changed=view.region.left!=roi.left || view.region.top!=roi.top || view.region.right!=roi.right || view.region.bottom!=roi.bottom || view.orientation!=view.pending_orientation;
    if(changed) {view.ratio_reset=1;view.size_tracker_hold=0;}
    view.region=roi;
    if(!preserve) {view.size_pending=0;view.size_region=(struct ts_rect){(int32_t)roi.left,(int32_t)roi.top,(int32_t)roi.right,(int32_t)roi.bottom};}
    view.size_physical_edit=0;
    if(changed)size_ratio_refresh();
    dimensions_display();
    if(view.orientation!=view.pending_orientation) {view.orientation=view.pending_orientation;view.ratio_reset=1;if(refresh && view.original_pixels)return render(view.source);}
    save_image();
    if(!refresh)return 0;
    visual();if(view.image_ready)(void)InvalidateRect(view.pane,NULL,1);return 0;
}
static uint32_t size_unicode_space(void *context,uint16_t ch) {
    (void)context;uint16_t category=0;return GetStringTypeW(1,&ch,1,&category)?category&8:0;
}
static void size_focus(uint16_t axis) {
    unsigned saved=view.size_updating;view.size_updating=1;
    void *control=GetDlgItem(view.window,1007+(int)axis);
    if(control)(void)SetFocus(control);
    (void)SendDlgItemMessageW(view.window,1007+(int)axis,0xb1,0,-1);
    view.size_updating=saved;
}
static uint16_t size_commit(struct tz_input *input) {
    input->region=view.size_region;
    struct tz_result result;uint16_t cc;
    if(view.original_pixels) {
        input->source_width=view.original.width;input->source_height=view.original.height;input->source_dpi=view.original.x_dpi;cc=tz_edit(input,&result);
    } else {
        uint32_t raw[2]={view.source->physical_width,view.source->physical_height};double physical[2];
        for(unsigned i=0;i<2;i++)physical[i]=(int16_t)(raw[i]&65535)+(raw[i]>>16)/65536.0;
        cc=tz_edit_physical(input,physical,&result);
    }
    if(cc) {view.size_invalid=1;status("Unable to update selection dimensions.");return cc;}
    if(!result.accepted) {
        view.size_invalid=1;
        if(result.decision!=2) {status(result.decision==1?"Enter a selection dimension within the available area.":"The constrained dimension does not fit the available area.");size_focus(input->axis);}
        return 0;
    }
    struct ts_rect next_tracker=view.tracker;unsigned numeric_tracker=view.image_ready && view.tracker_valid && input->orientation==view.orientation;
    if(numeric_tracker) {cc=ts_numeric_resize(&view.bounds,&view.tracker,result.tracker,&next_tracker);if(cc) {view.size_invalid=1;status("Unable to resize the selection frame.");return cc;}}
    int32_t w=view.source->selected_present && view.physical_width>8500?(int32_t)view.physical_width:8500;
    int32_t h=view.source->selected_present && view.physical_height>11690?(int32_t)view.physical_height:11690;
    unsigned fits=result.region.left>=0 && result.region.top>=0 && result.region.left<result.region.right && result.region.top<result.region.bottom && result.region.right<=w && result.region.bottom<=h;
    int32_t raw[4]={result.region.left,result.region.top,result.region.right,result.region.bottom};
    cc=tw_source_set_scan_size_region(view.source,raw);
    if(cc) {view.size_invalid=1;status("Unable to publish selection dimensions.");return cc;}
    if(fits) {
        view.region=(struct tw_rect_mils){(uint32_t)result.region.left,(uint32_t)result.region.top,(uint32_t)result.region.right,(uint32_t)result.region.bottom};
    }
    view.size_region=result.region;view.size_pending=!fits;view.size_invalid=0;
    if(numeric_tracker) {view.tracker=next_tracker;view.size_tracker_bounds=view.bounds;view.size_tracker_orientation=view.orientation;view.size_tracker_hold=1;}
    dimensions_write();visual();
    if(view.image_ready)(void)InvalidateRect(view.pane,NULL,0);
    save_image();status(fits?"Selection ready":"Selection includes an area outside the scanner bed.");return 0;
}
static void size_read(uint16_t axis) {
    static uint16_t text[65536];struct tz_input input;zero(&input,sizeof(input));
    intptr_t dpi=SendDlgItemMessageW(view.window,1016,0x147,0,0);
    if(dpi<0 || dpi>=11)return;
    input.selected_dpi=resolutions[dpi];input.unit=view.dimension_unit;input.orientation=view.pending_orientation;input.axis=axis;input.constrain=(uint16_t)view.keep_ratio;input.ratio=view.size_ratio;
    view.size_updating=1;double values[2];uint16_t cc=0;
    for(unsigned i=0;i<2 && !cc;i++) {
        void *control=GetDlgItem(view.window,1007+(int)i);int length=control?GetWindowTextLengthW(control):-1;
        if(length<0 || length>65535) {cc=TWC_CC_BADVALUE;break;}
        uint32_t count=GetDlgItemTextW(view.window,1007+(int)i,text,65536);cc=tn_parse(text,count,size_unicode_space,NULL,values+i);zero(text,(count<65536?count+1:65536)*2);
    }
    if(!cc) {
        input.width=values[0];input.height=values[1];
        if(view.queued) {view.size_input=input;view.size_deferred=1;}
        else (void)size_commit(&input);
    } else {view.size_invalid=1;status("Unable to read selection dimensions.");size_focus(axis);}
    view.size_updating=0;
}
static int release(unsigned char **p) {
    if(*p) {if(!HeapFree(view.heap,0,*p)) {view.uncertain=1;return 0;}*p=NULL;}
    return 1;
}
static uint16_t clear_display(void) {
    stop_drag(0,0);
    view.image_ready=view.tracker_valid=0;
    if(!release(&view.workspace) || !release(&view.scaled) || !release(&view.oriented) || !release(&view.edited) || !release(&view.dib))return TWC_ASYNC_UNCERTAIN;
    view.width=view.height=view.dib_header=0;
    (void)tw_source_palette8_preview(view.source,0,0,NULL);
    if(view.alive && view.pane) {(void)InvalidateRect(view.pane,NULL,1);}
    return 0;
}
static int release_image(void *context,void *image) {
    (void)context;
    if(!HeapFree(view.heap,0,image)) {view.uncertain=1;return 1;}
    return 0;
}
static uint16_t clear_images(void) {
    uint16_t cc=clear_display();if(cc)return cc;
    view.original_pixels=NULL;view.current=NULL;
    if(view.images.count) {
        if(sil_reset(&view.images,release_image,NULL))return TWC_ASYNC_UNCERTAIN;
    }
    if(view.unpublished) {
        if(!HeapFree(view.heap,0,view.unpublished)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        view.unpublished=NULL;
    }
    view.image_bytes=0;view.last_selected=-1;navigation();
    zero(&view.original,sizeof(view.original));zero(&view.palette,sizeof(view.palette));view.has_palette=0;view.physical_width=view.physical_height=0;return 0;
}
static int editable(unsigned c) {return c==TWC_SETTINGS_REGION || c==TWC_SETTINGS_EDIT;}
static int idle_view(void) {return view.controls_ready && !view.modal && !view.uncertain && view.source->state==5 && !view.source->acquiring && !view.source->async_pending && !view.source->held;}
static int idle_edit(void) {return idle_view() && (!view.queued || editable(view.queued));}
static uint16_t retire(void) {
    if(view.module && !FreeLibrary(view.module)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    if(view.source && tw_source_clear_selected(view.source))return TWC_ASYNC_UNCERTAIN;
    zero(&view,sizeof(view));return 0;
}
static void busy(int active) {
    if(view.alive) {(void)EnableWindow(view.window,!active);status(active?"Scanning...":"Ready");}
}
static uint16_t queue(uint16_t command) {
    if(command!=TWC_SETTINGS_CANCEL && ((view.queued && !editable(view.queued)) || view.source->acquiring || view.source->state!=5))return 0;
    if(command==TWC_SETTINGS_REGION && view.queued==TWC_SETTINGS_EDIT)return 0;
    if(view.queued==command)return 0;
    view.queued=command;
    if(!PostMessageW(view.parent,0x108a+command,view.session,(intptr_t)view.generation)) {view.queued=0;status("Unable to start the requested action.");return TWC_CC_OPERATIONERROR;}
    return 0;
}
static void stop_timer(void) {if(view.timer) {(void)KillTimer(view.window,view.timer);view.timer=0;}view.auto_fired=1;}
/* Construct a standard independent dialog. Main geometry, preview pane and
 * New Scan/Accept/Cancel IDs follow1001; the compact settings area is an
 * independent presentation while original tab/edit coverage remains open. */
struct template {union {uint32_t aligned;uint16_t words[1536];} buffer;size_t count;};
static void word(struct template *t,uint16_t n) {t->buffer.words[t->count++]=n;}
static void dword(struct template *t,uint32_t n) {word(t,(uint16_t)n);word(t,(uint16_t)(n>>16));}
static void string(struct template *t,const char *s) {do {word(t,(unsigned char)*s);}while(*s++);}
static void item(struct template *t,uint32_t style,int x,int y,int width,int height,uint16_t id,uint16_t atom,const char *title) {
    if(t->count&1) {word(t,0);}
    dword(t,style);dword(t,0);word(t,(uint16_t)x);word(t,(uint16_t)y);word(t,(uint16_t)width);word(t,(uint16_t)height);word(t,id);word(t,65535);word(t,atom);string(t,title);word(t,0);
}
static void navigator_item(struct template *t) {
    if(t->count&1)word(t,0);
    dword(t,0x40010040);dword(t,0);word(t,48);word(t,3);word(t,40);word(t,13);word(t,1067);
    string(t,"msctls_updown32");word(t,0);word(t,0);
}
static void make_template(struct template *t) {
    t->count=0;dword(t,0x80c800c8);dword(t,0);word(t,58);word(t,0);word(t,0);word(t,457);word(t,427);word(t,0);word(t,0);string(t,"Independent M1136 Scan");word(t,8);string(t,"MS Shell Dlg");
    navigator_item(t);item(t,0x40020000,98,4,30,10,1068,130,"0");item(t,0x40020000,130,4,18,10,1071,130,"of");item(t,0x40020000,152,4,40,10,1069,130,"0");
    item(t,0x5000010d,48,19,162,286,1019,130,"");
    item(t,0x50010000,237,404,61,14,1018,128,"New Scan");item(t,0x50010000,322,404,50,14,1003,128,"Accept");item(t,0x50010000,396,404,50,14,2,128,"Cancel");
    item(t,0x50020000,51,390,178,24,1012,130,"Ready");
    item(t,0x50010000,48,310,50,14,1120,128,"Rotate left");item(t,0x50010000,103,310,50,14,1121,128,"Rotate right");item(t,0x50010000,158,310,50,14,1122,128,"Mirror");
    item(t,0x50020000,48,336,60,10,65535,130,"Size units");item(t,0x50210003,113,333,97,60,1150,133,"");
    item(t,0x50020000,48,354,45,10,65535,130,"Selection W/H");item(t,0x50810080,97,351,49,14,1007,129,"");
    item(t,0x50020000,148,354,8,10,65535,130,"x");item(t,0x50810080,160,351,50,14,1008,129,"");
    item(t,0x50020000,48,372,45,10,65535,130,"Output");item(t,0x50020000,97,372,113,10,1152,130,"");
    item(t,0x50020000,240,20,170,12,65535,130,"Image type");
    item(t,0x50030009,240,40,95,12,1101,128,"Color");item(t,0x50010009,340,40,95,12,1102,128,"Grayscale");item(t,0x50010009,240,58,100,12,1103,128,"Black and white");item(t,0x50010009,340,58,95,12,1104,128,"256 colors");
    item(t,0x50020000,240,87,80,10,65535,130,"Resolution (dpi)");item(t,0x50210003,330,84,90,100,1016,133,"");
    item(t,0x50020000,240,115,80,10,65535,130,"Brightness");item(t,0x50810080,330,112,90,14,1025,129,"");
    item(t,0x50020000,240,143,80,10,65535,130,"Contrast");item(t,0x50810080,330,140,90,14,1026,129,"");
    item(t,0x50020000,240,171,80,10,65535,130,"Color palette");item(t,0x50210003,330,168,90,60,1014,133,"");
    item(t,0x50010003,240,193,80,12,1130,128,"Invert colors");
    item(t,0x50020000,326,193,52,10,65535,130,"Saturation");item(t,0x50810080,380,190,55,14,1143,129,"");
    item(t,0x50020000,240,213,55,10,65535,130,"Red");item(t,0x50810080,240,224,55,14,1140,129,"");
    item(t,0x50020000,306,213,55,10,65535,130,"Green");item(t,0x50810080,306,224,55,14,1141,129,"");
    item(t,0x50020000,372,213,55,10,65535,130,"Blue");item(t,0x50810080,372,224,55,14,1142,129,"");
    item(t,0x50020000,240,249,80,10,65535,130,"Sharpen");item(t,0x50810080,330,246,90,14,1144,129,"");
    item(t,0x50020000,240,265,80,10,65535,130,"Output scale (%)");item(t,0x50210003,330,262,90,100,1020,133,"");
    item(t,0x50020000,240,277,180,10,65535,130,"Scanner area (inches)");
    item(t,0x50020000,240,295,30,10,65535,130,"Left");item(t,0x50810080,274,292,55,14,1110,129,"");
    item(t,0x50020000,343,295,30,10,65535,130,"Top");item(t,0x50810080,380,292,55,14,1111,129,"");
    item(t,0x50020000,240,319,30,10,65535,130,"Width");item(t,0x50810080,274,316,55,14,1112,129,"");
    item(t,0x50020000,343,319,34,10,65535,130,"Height");item(t,0x50810080,380,316,55,14,1113,129,"");
    item(t,0x50010000,240,343,89,14,1114,128,"Full image");item(t,0x50010000,350,343,85,14,1115,128,"Apply selection");
    item(t,0x50010003,240,363,205,10,1123,128,"Keep selection proportions");
}
static uint16_t panels(uint16_t pixel,int reset) {
    unsigned ready=view.controls_ready;view.controls_ready=0;
    uint32_t kinds=reset?tst_reset_kinds(view.format_pixel,pixel):0;
    struct te_list defaults,edits;te_copy(&defaults,&view.defaults);te_copy(&edits,&view.edits);
    uint16_t cc=0;
    for(uint32_t kind=2;kind<TE_KINDS && !cc;kind++)if(kinds&(1u<<kind))cc=sie_set(&defaults,&edits,kind,0);
    if(cc) {view.controls_ready=ready;return cc;}
    te_copy(&view.defaults,&defaults);te_copy(&view.edits,&edits);
    const int ids[]={0,0,1025,1144,1026,0,0,1140,1141,1142,1143};
    for(unsigned kind=2;kind<TE_KINDS;kind++)if(kinds&(1u<<kind))(void)SetDlgItemInt(view.window,ids[kind],0,1);
    for(unsigned i=0;i<4;i++) {
        void *control=GetDlgItem(view.window,1140+(int)i);if(control)(void)EnableWindow(control,pixel>=2);
    }
    void *contrast=GetDlgItem(view.window,1026),*sharp=GetDlgItem(view.window,1144);
    if(contrast)(void)EnableWindow(contrast,pixel!=0);
    if(sharp)(void)EnableWindow(sharp,pixel!=0);
    view.format_pixel=pixel;view.controls_ready=ready;return 0;
}
static void controls(void) {
    struct tw_source *s=view.source;
    if(tw_source_copy_scan_edits(s,&view.edits))view.init_error=1;
    te_copy(&view.defaults,&view.edits);
    for(unsigned i=0;i<4;i++)(void)SendDlgItemMessageW(view.window,1101+(int)i,0xf1,pixels[i]==s->profile.pixel_type,0);
    for(unsigned i=0;i<11;i++) {
        uint16_t value[8];unsigned number=resolutions[i],digits=0;do {value[digits++]=(uint16_t)('0'+number%10);number/=10;}while(number);
        for(unsigned j=0;j<digits/2;j++) {uint16_t v=value[j];value[j]=value[digits-j-1];value[digits-j-1]=v;}value[digits]=0;
        (void)SendDlgItemMessageW(view.window,1016,0x143,0,(intptr_t)value);
        if(resolutions[i]==s->profile.x_dpi)(void)SendDlgItemMessageW(view.window,1016,0x14e,i,0);
    }
    static const uint16_t names[3][8]={{'D','e','f','a','u','l','t',0},{'S','y','s','t','e','m',0,0},{'W','e','b',0,0,0,0,0}};
    for(unsigned i=0;i<3;i++)(void)SendDlgItemMessageW(view.window,1014,0x143,0,(intptr_t)names[i]);
    (void)SendDlgItemMessageW(view.window,1014,0x14e,s->palette_selector==1002?0:s->palette_selector==1004?1:2,0);
    (void)SetDlgItemInt(view.window,1025,(uint32_t)(int32_t)s->brightness,1);(void)SetDlgItemInt(view.window,1026,(uint32_t)s->contrast,1);
    (void)SendDlgItemMessageW(view.window,1130,0xf1,te_get(&view.edits,0,0)==1,0);
    for(unsigned i=0;i<4;i++)(void)SetDlgItemInt(view.window,1140+(int)i,(uint32_t)te_get(&view.edits,7+i,0),1);
    (void)SetDlgItemInt(view.window,1144,(uint32_t)te_get(&view.edits,3,0),1);
    for(unsigned i=0;i<7;i++) {
        uint16_t text[4];unsigned n=percentages[i],digits=n>=100?3:2;
        text[digits]=0;for(unsigned j=digits;j;j--) {text[j-1]=(uint16_t)('0'+n%10);n/=10;}
        (void)SendDlgItemMessageW(view.window,1020,0x143,0,(intptr_t)text);
    }
    unsigned selected=1;for(unsigned i=0;i<7;i++)if(percentages[i]==te_get(&view.edits,6,100))selected=i;
    (void)SendDlgItemMessageW(view.window,1020,0x14e,selected,0);
    static const uint16_t units[4][8]={{'i','n','c','h','e','s',0},{'c','m',0},{'p','o','i','n','t','s',0},{'p','i','x','e','l','s',0}};
    for(unsigned i=0;i<4;i++)(void)SendDlgItemMessageW(view.window,1150,0x143,0,(intptr_t)units[i]);
    view.dimension_unit=0;(void)SendDlgItemMessageW(view.window,1150,0x14e,0,0);
    if(panels(s->profile.pixel_type,0))view.init_error=1;
    const struct tw_rect_mils *active=tw_source_scan_region(s);
    view.size_region=(struct ts_rect){(int32_t)active->left,(int32_t)active->top,(int32_t)active->right,(int32_t)active->bottom};
    view.size_pending=view.size_region.left<0 || view.size_region.top<0 || view.size_region.right>8500 || view.size_region.bottom>11690;
    view.region=view.size_pending?(struct tw_rect_mils){0,0,8500,11690}:*active;
    view.orientation=view.pending_orientation=s->orientation;view.ratio_reset=1;view.keep_ratio=1;view.size_ratio=1;dimensions_write();size_ratio_refresh();(void)SendDlgItemMessageW(view.window,1123,0xf1,1,0);
    for(unsigned i=0;i<2;i++)(void)SendDlgItemMessageW(view.window,1007+(int)i,0xc5,65535,0);
}
static uint16_t selection(struct tw_source *s) {
    unsigned found=4;
    for(unsigned i=0;i<4;i++)if(SendDlgItemMessageW(view.window,1101+(int)i,0xf0,0,0)==1) {if(found!=4)return TWC_CC_BADVALUE;found=i;}
    intptr_t dpi=SendDlgItemMessageW(view.window,1016,0x147,0,0),palette=SendDlgItemMessageW(view.window,1014,0x147,0,0);int good_b=0,good_c=0;
    int32_t brightness=(int32_t)GetDlgItemInt(view.window,1025,&good_b,1),contrast=(int32_t)GetDlgItemInt(view.window,1026,&good_c,1);
    if(found==4 || dpi<0 || dpi>=11 || palette<0 || palette>2 || !good_b || !good_c || brightness< -1000 || brightness>1000 || contrast< -1000 || contrast>1000)return TWC_CC_BADVALUE;
    struct te_list edits;te_copy(&edits,&view.edits);uint16_t cc=0;
    intptr_t scale=SendDlgItemMessageW(view.window,1020,0x147,0,0);
    if(scale<0 || scale>=7)return TWC_CC_BADVALUE;
    if(te_get(&edits,6,100)!=percentages[scale])cc=te_set(&edits,6,percentages[scale],100);
    if(!cc && te_get(&edits,2,0)!=brightness)cc=te_set(&edits,2,brightness,0);
    if(!cc && te_get(&edits,4,0)!=contrast)cc=te_set(&edits,4,contrast,0);
    int good_s=0;int32_t sharpen=(int32_t)GetDlgItemInt(view.window,1144,&good_s,1);
    if(!good_s || sharpen< -1000 || sharpen>1000)return TWC_CC_BADVALUE;
    if(!cc && te_get(&edits,3,0)!=sharpen)cc=te_set(&edits,3,sharpen,0);
    int32_t invert=SendDlgItemMessageW(view.window,1130,0xf0,0,0)==1;
    if(!cc && te_get(&edits,0,0)!=invert)cc=te_set(&edits,0,invert,0);
    for(unsigned i=0;i<4;i++) {
        int good=1;int32_t value=pixels[found]>=2?(int32_t)GetDlgItemInt(view.window,1140+(int)i,&good,1):0;
        if(!good || value< -1000 || value>1000)return TWC_CC_BADVALUE;
        if(!cc && te_get(&edits,7+i,0)!=value)cc=te_set(&edits,7+i,value,0);
    }
    struct te_list defaults;te_copy(&defaults,&view.defaults);
    const struct te_list *old=view.current?&view.current->edits:view.empty_controls?&view.edits:&view.defaults;
    for(unsigned kind=0;!cc && kind<TE_KINDS;kind++) {
        int32_t fallback=kind==6?100:0,value=te_get(&edits,kind,fallback);
        if((view.changed_kinds&(1u<<kind)) || value==te_get(old,kind,fallback))continue;
        if((kind>=2 && kind<=4) || kind>=7)cc=sie_set(&defaults,NULL,kind,value);
        else if(kind==6)cc=te_set(&defaults,kind,value,fallback);
        /* Toggle/rotation/mirror actions change defaults independently. */
    }
    if(!cc) {cc=tw_source_set_scan_edits(s,&defaults);}
    if(cc)return cc;
    te_copy(&view.defaults,&defaults);view.changed_kinds=0;
    te_copy(&view.edits,&edits);
    s->profile.pixel_type=pixels[found];s->profile.x_dpi=s->profile.y_dpi=resolutions[dpi];s->bit_depth=pixels[found]==0?1:pixels[found]==2?24:8;
    s->palette_selector=palette==0?1002:palette==1?1004:0;return 0;
}
static int confirm_rescan(int dpi) {
    const char *message=dpi?"This resolution requires a new scan. Clear the existing previews and continue?":
        "This output format requires a new scan. Clear the existing previews and continue?";
    const char *caption="New scan required";uint16_t text[128],title[32];unsigned i;
    for(i=0;message[i];i++) {text[i]=(uint16_t)(unsigned char)message[i];}text[i]=0;
    for(i=0;caption[i];i++) {title[i]=(uint16_t)(unsigned char)caption[i];}title[i]=0;
    view.modal=1;int reply=MessageBoxW(view.window,text,title,0x31);view.modal=0;
    if(!view.alive || !view.module || !gui()) {view.uncertain=1;return -1;}
    /* The original cancels specifically on IDCANCEL; retain that observed
     * decision for every other result, including the API's zero failure. */
    return reply!=2;
}
static void pixel_controls(uint16_t pixel) {
    unsigned ready=view.controls_ready;view.controls_ready=0;
    for(unsigned i=0;i<4;i++)(void)SendDlgItemMessageW(view.window,1101+(int)i,0xf1,pixels[i]==pixel,0);
    view.controls_ready=ready;
}
static void dpi_control(uint32_t dpi) {
    for(unsigned i=0;i<11;i++)if(resolutions[i]==dpi) {(void)SendDlgItemMessageW(view.window,1016,0x14e,i,0);break;}
}
static uint16_t clear_for_setting(void) {
    uint16_t cc=clear_images();if(cc)return cc;
    cc=tw_source_clear_selected(view.source);if(cc)return cc;
    te_reset(&view.edits);view.empty_controls=view.rescan_required=1;
    view.orientation=view.pending_orientation=0;view.changed_kinds=0;
    unsigned ready=view.controls_ready;view.controls_ready=0;
    for(unsigned i=0;i<2;i++)(void)SetDlgItemInt(view.window,1025+(int)i,0,1);
    for(unsigned i=0;i<5;i++)(void)SetDlgItemInt(view.window,1140+(int)i,0,1);
    (void)SendDlgItemMessageW(view.window,1130,0xf1,0,0);(void)SendDlgItemMessageW(view.window,1020,0x14e,1,0);
    view.controls_ready=ready;
    const struct tw_rect_mils *roi=tw_source_scan_region(view.source);
    view.region=*roi;view.size_region=(struct ts_rect){(int32_t)roi->left,(int32_t)roi->top,(int32_t)roi->right,(int32_t)roi->bottom};
    view.size_pending=view.size_invalid=view.size_deferred=view.size_tracker_hold=view.size_physical_edit=0;
    view.ratio_reset=1;dimensions_write();size_ratio_refresh();
    if(view.pane)(void)InvalidateRect(view.pane,NULL,1);
    status("Press New Scan to replace the cleared previews.");return 0;
}
static uint16_t format_changed(uint16_t target) {
    struct tw_source *s=view.source;uint16_t old=s->profile.pixel_type;
    uint32_t master=view.current?tst_output_id(view.current->page.pixel_type):0x8016;
    int flush=tst_format_prompt(s->settings_shared_source,s->settings_paper_preview,master,target);
    stop_drag(0,0);
    if(flush) {
        int accepted=confirm_rescan(0);
        if(accepted<0)return TWC_ASYNC_UNCERTAIN;
        if(!accepted) {pixel_controls(old);return 0;}
    }
    uint16_t cc=panels(target,1);if(cc) {pixel_controls(old);return cc;}
    s->profile.pixel_type=target;s->bit_depth=target==0?1:target==2?24:8;
    if(target==3) {s->palette_selector=1002;(void)SendDlgItemMessageW(view.window,1014,0x14e,0,0);}
    cc=tw_source_set_scan_edits(s,&view.defaults);if(cc)return cc;
    if(flush)cc=clear_for_setting();else save_image();
    if(!cc)(void)queue(TWC_SETTINGS_EDIT);
    return cc;
}
static uint16_t resolution_changed(void) {
    struct tw_source *s=view.source;intptr_t index=SendDlgItemMessageW(view.window,1016,0x147,0,0);
    if(index<0 || index>=11)return TWC_CC_BADVALUE;
    uint32_t target=resolutions[index],master=view.current?view.current->page.x_dpi:19200;
    int flush=tst_dpi_prompt(s->settings_shared_source,s->settings_paper_preview,master,target);
    stop_drag(0,0);
    if(flush) {
        int accepted=confirm_rescan(1);
        if(accepted<0)return TWC_ASYNC_UNCERTAIN;
        if(!accepted) {dpi_control(s->profile.x_dpi);return 0;}
    }
    s->profile.x_dpi=s->profile.y_dpi=target;
    uint16_t cc=tw_source_set_scan_edits(s,&view.defaults);
    if(!cc && flush)cc=clear_for_setting();
    if(!cc) {dimensions_write();size_ratio_refresh();(void)queue(TWC_SETTINGS_EDIT);}return cc;
}
static void configuration_error(uint16_t cc) {
    if(cc==TWC_ASYNC_UNCERTAIN) {view.uncertain=1;view.source->uncertain=1;}
    if(cc) {view.source->condition=cc==TWC_ASYNC_UNCERTAIN?TWC_CC_OPERATIONERROR:cc;status("Unable to change this setting.");}
}
static uint16_t render(struct tw_source *s) {
    void *selected=NULL;uint16_t selected_cc=sil_get(&view.images,UINT32_MAX,&selected);
    if(selected_cc || selected!=view.current || !view.current || view.original_pixels!=view.current->page.data)return TWC_ASYNC_UNCERTAIN;
    uint16_t cc=clear_display();if(cc)return cc;
    struct ts_rect area;if(!GetClientRect(view.pane,&area) || area.right-area.left<=2 || area.bottom-area.top<=2)return TWC_CC_BADVALUE;
    uint32_t cw=(uint32_t)(area.right-area.left-2),ch=(uint32_t)(area.bottom-area.top-2);
    /* Original CopyBitmapToPreview first fits the unedited physical master.
     * Edits operate on a clone of that cache; window zoom only draws it. */
    struct tp_layout cache;cc=tp_plan(view.original.width,view.original.height,cw,ch,view.original.pixel_type,&cache);if(cc)return cc;
    view.scaled=HeapAlloc(view.heap,0,cache.bytes);
    if(cache.workspace)view.workspace=HeapAlloc(view.heap,0,cache.workspace);
    if(!view.scaled || (cache.workspace && !view.workspace))return clear_display()?TWC_ASYNC_UNCERTAIN:TWC_CC_LOWMEMORY;
    cc=tp_prepare(&view.original,NULL,cw,ch,view.scaled,cache.bytes,view.workspace,cache.workspace);
    if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    if(!release(&view.workspace))return TWC_ASYNC_UNCERTAIN;
    const struct tw_page fitted={view.scaled,NULL,cache.bytes,cache.width,cache.height,cache.stride,view.original.x_dpi,view.original.y_dpi,view.original.pixel_type};
    const struct spe_options options={s->profile.pixel_type,s->xfer_mech,(int16_t)te_get(&view.edits,2,0),te_get(&view.edits,4,0),&view.edits};struct spe_full_layout edit_plan;
    cc=spe_master_plan(&fitted,&options,view.original.height,&edit_plan);if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    view.edited=HeapAlloc(view.heap,0,edit_plan.edit.capacity);if(!view.edited)return clear_display()?TWC_ASYNC_UNCERTAIN:TWC_CC_LOWMEMORY;
    if(edit_plan.edit.workspace) {
        view.oriented=HeapAlloc(view.heap,0,edit_plan.edit.workspace);if(!view.oriented)return clear_display()?TWC_ASYNC_UNCERTAIN:TWC_CC_LOWMEMORY;
    }
    struct tw_page input;cc=spe_master_prepare(&fitted,&options,view.original.height,view.edited,edit_plan.edit.capacity,
        view.oriented,edit_plan.edit.workspace,&view.palette,&input);
    if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    view.has_palette=view.palette.count!=0;
    const struct tw_palette *palette=view.has_palette?&view.palette:NULL;struct tp_extent display;
    cc=tp_zoom_fit(input.width,input.height,cw,ch,&display);if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    uint32_t bytes=0;cc=tw_dib_palette_size(&input,palette,&bytes);if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    view.dib=HeapAlloc(view.heap,0,bytes);if(!view.dib)return clear_display()?TWC_ASYNC_UNCERTAIN:TWC_CC_LOWMEMORY;
    cc=tw_dib_palette_encode(&input,palette,view.dib,bytes);if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    if(!release(&view.workspace) || !release(&view.scaled) || !release(&view.oriented) || !release(&view.edited))return TWC_ASYNC_UNCERTAIN;
    view.width=display.width;view.height=display.height;view.bitmap_width=input.width;view.bitmap_height=input.height;
    view.dib_header=40+(input.pixel_type==1?1024:input.pixel_type==3?4*view.palette.count:0);
    copy(&view.preview_cache,&view.palette,sizeof(view.preview_cache));view.preview_cache.count=256;
    cc=tw_source_palette8_preview(s,1,(uint16_t)(input.pixel_type==0?1:input.pixel_type==2?24:8),input.pixel_type==1 || input.pixel_type==3?&view.preview_cache:NULL);
    if(cc)return clear_display()?TWC_ASYNC_UNCERTAIN:cc;
    view.image_ready=1;visual();(void)InvalidateRect(view.pane,NULL,1);return 0;
}
static uint16_t load_image(struct tw_source *s) {
    void *item=NULL;uint16_t cc=sil_get(&view.images,UINT32_MAX,&item);
    if(cc || !item)return TWC_CC_BADVALUE;
    struct preview_image *image=item;
    view.current=image;view.original=image->page;view.original_pixels=image->pixels;
    view.empty_controls=view.rescan_required=0;
    te_copy(&view.edits,&image->edits);
    cc=te_orientation(&view.edits,&view.orientation);if(cc)return cc;
    view.pending_orientation=view.orientation;
    view.region=image->region;view.size_region=image->size_region;view.size_pending=image->size_pending;
    view.size_invalid=view.size_deferred=view.size_tracker_hold=view.size_physical_edit=0;
    view.physical_width=image->extent.right;view.physical_height=image->extent.bottom;
    s->selected_present=s->pending_preview=1;s->selected_extent=image->extent;s->selected_roi=image->selected_roi;
    unsigned ready=view.controls_ready;view.controls_ready=0;
    (void)SetDlgItemInt(view.window,1025,(uint32_t)te_get(&view.edits,2,0),1);
    (void)SetDlgItemInt(view.window,1026,(uint32_t)te_get(&view.edits,4,0),1);
    (void)SetDlgItemInt(view.window,1144,(uint32_t)te_get(&view.edits,3,0),1);
    for(unsigned i=0;i<4;i++)(void)SetDlgItemInt(view.window,1140+(int)i,(uint32_t)te_get(&view.edits,7+i,0),1);
    (void)SendDlgItemMessageW(view.window,1130,0xf1,te_get(&view.edits,0,0)==1,0);
    for(unsigned i=0;i<7;i++)if(percentages[i]==te_get(&view.edits,6,100))
        (void)SendDlgItemMessageW(view.window,1020,0x14e,i,0);
    view.controls_ready=ready;view.ratio_reset=1;
    dimensions_write();size_ratio_refresh();navigation();
    return render(s);
}
static uint16_t prepare(struct tw_source *s) {
    if(view.images.count || view.original_pixels || view.unpublished)return TWC_ASYNC_UNCERTAIN;
    view.heap=GetProcessHeap();if(!view.heap)return TWC_CC_LOWMEMORY;
    uint16_t cc=0;
    if(s->pending_count>=8)return TWC_CC_LOWMEMORY;
    for(uint32_t i=0;i<=s->pending_count;i++) {
        const struct tw_page *page=i?&s->pending_pages[i-1].page:&s->page;
        if(page->bytes>TWC_MAX_PAGE-view.image_bytes) {cc=TWC_CC_LOWMEMORY;break;}
        struct preview_image *image=HeapAlloc(view.heap,0,sizeof(*image)+page->bytes);
        if(!image) {cc=TWC_CC_LOWMEMORY;break;}
        view.unpublished=image;zero(image,sizeof(*image));
        copy(image->pixels,page->data,page->bytes);image->page=*page;
        image->page.data=image->pixels;image->page.lease=NULL;
        cc=tw_bound_preview_region(page,&image->extent);
        if(cc && !s->pending_count && s->preview_region_valid) {image->extent=s->preview_region;cc=0;}
        if(!cc && (image->extent.left || image->extent.top || !image->extent.right || image->extent.right>15000 || !image->extent.bottom || image->extent.bottom>15000))cc=TWC_CC_BADVALUE;
        if(cc)break;
        /* CScannedImageData constructs an empty CImageEdits. Selection reads
         * that page's records; it does not clone the job defaults. */
        te_reset(&image->edits);
        image->region=image->selected_roi=image->extent;
        image->size_region=(struct ts_rect){0,0,(int32_t)image->extent.right,(int32_t)image->extent.bottom};
        cc=sil_add(&view.images,image);if(cc)break;
        view.image_bytes+=page->bytes;view.unpublished=NULL;
    }
    if(!cc) {view.last_selected=view.images.current;cc=load_image(s);}
    return cc && cc!=TWC_ASYNC_UNCERTAIN?(clear_images()?TWC_ASYNC_UNCERTAIN:cc):cc;
}
static uint16_t complete(void *context,struct tw_source *s,uint16_t job,uint16_t cc) {
    (void)context;if(s!=view.source || !view.alive || view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    void *progress=tw_progress_win32_target();if(progress)(void)ShowWindow(progress,0);
    if(job==TWC_SETTINGS_ACCEPT || s->settings_cancelled) {(void)ShowWindow(view.window,0);return 0;}
    if(!cc)cc=prepare(s);
    if(cc==TWC_ASYNC_UNCERTAIN)return cc;
    busy(0);status(!cc?"Preview ready":cc==TWC_ACQUIRE_CANCEL?"Scan cancelled":"Scan failed. Try New Scan.");return cc;
}
static uint16_t command(void *context,struct tw_source *s,uint16_t action) {
    (void)context;if(s!=view.source || !view.alive || view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    if(view.queued!=action)return 0;
    view.queued=0;
    if(action==TWC_SETTINGS_CANCEL) {
        s->callback_busy=1;stop_drag(0,0);stop_timer();(void)ShowWindow(view.window,0);s->callback_busy=0;
        return tw_source_settings_cancel(s);
    }
    if(s->state!=5 || s->acquiring || s->async_pending || s->held)return TWC_CC_SEQERROR;
    if(action==TWC_SETTINGS_SELECT) {
        s->callback_busy=1;stop_drag(0,0);
        uint16_t cc=selection(s);if(!cc)cc=dimensions_read(0);
        if(!cc && view.size_deferred) {struct tz_input input=view.size_input;view.size_deferred=0;cc=size_commit(&input);}
        if(!cc && view.size_invalid)cc=TWC_CC_BADVALUE;
        uint16_t changed=0;
        if(!cc)cc=sie_scroll(&view.images,&view.last_selected,8,view.selected_index,&changed);
        if(!cc && changed)cc=load_image(s);
        navigation();status(cc?"Unable to select this image.":"Preview ready");s->callback_busy=0;return cc;
    }
    if(action==TWC_SETTINGS_REGION || action==TWC_SETTINGS_EDIT) {
        s->callback_busy=1;uint16_t cc=0;
        if(action==TWC_SETTINGS_EDIT)cc=selection(s);
        if(!cc)cc=dimensions_read(action==TWC_SETTINGS_REGION);
        if(!cc && action==TWC_SETTINGS_EDIT && view.original_pixels)cc=render(s);
        if(!cc && view.size_deferred) {
            struct tz_input input=view.size_input;view.size_deferred=0;if(input.orientation==view.pending_orientation)input.ratio=view.size_ratio;cc=size_commit(&input);s->callback_busy=0;return cc;
        }
        if(!cc)save_image();
        status(cc==TWC_CC_BADVALUE?"Enter valid image settings and a flatbed selection.":cc?"Unable to update preview.":view.rescan_required?"Press New Scan to replace the cleared previews.":action==TWC_SETTINGS_EDIT?"Image settings ready":"Selection ready");s->callback_busy=0;return cc;
    }
    s->callback_busy=1;stop_drag(0,0);stop_timer();
    if(view.size_invalid && !view.size_deferred) {status("Enter valid selection dimensions before scanning.");s->callback_busy=0;return TWC_CC_BADVALUE;}
    uint16_t cc=selection(s);if(!cc)cc=dimensions_read(0);
    if(!cc && view.size_deferred) {struct tz_input input=view.size_input;view.size_deferred=0;if(input.orientation==view.pending_orientation)input.ratio=view.size_ratio;cc=size_commit(&input);}
    if(!cc && view.size_invalid) {status("Enter valid selection dimensions before scanning.");cc=TWC_CC_BADVALUE;}
    if(!cc && action==TWC_SETTINGS_ACCEPT && s->settings_shared_source && s->settings_paper_preview) {
        save_image();s->callback_busy=0;
        if(!view.images.count) {status("Press New Scan before accepting these settings.");return 0;}
        return tw_source_accept_preview(s);
    }
    if(!cc && action==TWC_SETTINGS_ACCEPT) {struct tw_scan_request request;cc=tw_source_scan_request(s,&request);}
    if(!cc && action==TWC_SETTINGS_PREVIEW)cc=tw_source_clear_selected(s);
    if(!cc)cc=clear_images();
    if(!cc)cc=tw_progress_win32_open(view.window,s->indicators,NULL,tw_bound_request_cancel);
    if(!cc) {s->acquire_control.progress_context=tw_progress_win32_target();s->acquire_control.progress=tw_progress_win32_update;busy(1);}
    s->callback_busy=0;
    if(!cc)cc=tw_source_settings_scan(s,action,view.parent);
    if(cc==TWC_ASYNC_UNCERTAIN)view.uncertain=1;
    if(cc && !s->uncertain && !view.uncertain) {s->callback_busy=1;busy(0);status("Unable to scan with these settings.");s->callback_busy=0;}
    if(view.uncertain) {s->uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    return cc;
}
static intptr_t procedure(void *window,uint32_t message,uintptr_t w,intptr_t l) {
    if(message==0x110) {
        if(!view.module || view.window || (void *)l!=&view)return 0;
        view.window=window;view.alive=1;view.pane=GetDlgItem(window,1019);if(!view.pane)view.init_error=1;
        else if(SetWindowSubclass(view.pane,tw_settings_win32_pane_procedure,0x1136,(uintptr_t)&view))view.subclassed=1;
        else view.init_error=1;
        controls();view.controls_ready=1;navigation();return 1;
    }
    if(window!=view.window || !view.alive)return 0;
    if(message==0x82) {view.alive=0;return 0;}
    if(message==0x113 && w==view.timer && !view.auto_fired) {stop_timer();(void)queue(TWC_SETTINGS_PREVIEW);return 1;}
    if(message==0x10) {(void)queue(TWC_SETTINGS_CANCEL);return 1;}
    if(message==0x114 && (void *)l==GetDlgItem(view.window,1067) && (idle_edit() || (view.queued==TWC_SETTINGS_SELECT && idle_view()))) {
        if((uint16_t)w==8 && ((int32_t)(uint16_t)(w>>16)!=view.last_selected || view.queued==TWC_SETTINGS_SELECT)) {
            view.selected_index=(int32_t)(uint16_t)(w>>16);(void)queue(TWC_SETTINGS_SELECT);
        }
        return 1;
    }
    if(message==0x111 && !(uint16_t)(w>>16)) {
        uint16_t id=(uint16_t)w;
        if(id==1018 || id==1003 || id==2) {stop_drag(0,0);(void)queue(id==1018?TWC_SETTINGS_PREVIEW:id==1003?TWC_SETTINGS_ACCEPT:TWC_SETTINGS_CANCEL);return 1;}
        if(id>=1101 && id<=1104 && idle_edit()) {configuration_error(format_changed(pixels[id-1101]));return 1;}
        if(id>=1120 && id<=1122 && idle_edit()) {
            stop_drag(0,0);uint16_t next;
            struct te_list defaults;te_copy(&defaults,&view.defaults);
            uint16_t cc=id==1122?te_mirror(&defaults):te_rotate(&defaults,id==1121?9000:-9000);
            if(!cc)cc=id==1122?te_mirror(&view.edits):te_rotate(&view.edits,id==1121?9000:-9000);
            if(!cc)cc=te_orientation(&view.edits,&next);
            if(!cc) {te_copy(&view.defaults,&defaults);view.pending_orientation=next;(void)queue(TWC_SETTINGS_REGION);}return 1;
        }
        if(id==1123 && idle_edit()) {stop_drag(0,0);view.keep_ratio=SendDlgItemMessageW(view.window,1123,0xf0,0,0)==1;if(view.keep_ratio)size_ratio_refresh();view.ratio_reset=1;visual();return 1;}
        if(id==1130 && idle_edit()) {stop_drag(0,0);struct te_list defaults;te_copy(&defaults,&view.defaults);
            uint16_t cc=te_set(&defaults,0,te_get(&defaults,0,0)?0:1,0);
            if(!cc)cc=te_set(&view.edits,0,SendDlgItemMessageW(view.window,1130,0xf0,0,0)==1,0);
            if(!cc) {te_copy(&view.defaults,&defaults);(void)queue(TWC_SETTINGS_EDIT);}return 1;}
        if(id==1114 && idle_edit()) {
            stop_drag(0,0);view.size_pending=view.size_invalid=view.size_deferred=view.size_tracker_hold=0;view.region=(struct tw_rect_mils){0,0,view.image_ready && view.physical_width?view.physical_width:8500,view.image_ready && view.physical_height?view.physical_height:11690};view.ratio_reset=1;visual();dimensions_write();size_ratio_refresh();(void)queue(TWC_SETTINGS_REGION);return 1;
        }
        if(id==1115) {view.size_physical_edit=1;(void)queue(TWC_SETTINGS_REGION);return 1;}
    }
    if(message==0x111 && idle_edit() && (uint16_t)(w>>16)==0x300 && ((uint16_t)w==1025 || (uint16_t)w==1026 || ((uint16_t)w>=1140 && (uint16_t)w<=1144))) {
        uint16_t id=(uint16_t)w;uint32_t kind=id==1025?2:id==1026?4:id==1144?3:7+id-1140;int good=0;int32_t value=(int32_t)GetDlgItemInt(view.window,id,&good,1);
        if(good && value>=-1000 && value<=1000 && !sie_set(&view.defaults,&view.edits,kind,value))view.changed_kinds|=1u<<kind;
        stop_drag(0,0);(void)queue(TWC_SETTINGS_EDIT);return 1;
    }
    if(message==0x111 && idle_edit() && (uint16_t)(w>>16)==1 && (uint16_t)w==1016) {configuration_error(resolution_changed());return 1;}
    if(message==0x111 && idle_edit() && (uint16_t)(w>>16)==1 && ((uint16_t)w==1014 || (uint16_t)w==1020)) {
        stop_drag(0,0);
        if((uint16_t)w==1020) {
            intptr_t index=SendDlgItemMessageW(view.window,1020,0x147,0,0);uint16_t cc=TWC_CC_BADVALUE;
            if(index>=0 && index<7) {
                struct te_list defaults,edits;te_copy(&defaults,&view.defaults);te_copy(&edits,&view.edits);
                cc=te_set(&defaults,6,percentages[index],100);if(!cc)cc=te_set(&edits,6,percentages[index],100);
                if(!cc) {te_copy(&view.defaults,&defaults);te_copy(&view.edits,&edits);}
            }
            configuration_error(cc);
        }
        (void)queue(TWC_SETTINGS_EDIT);return 1;
    }
    if(message==0x111 && idle_edit() && (uint16_t)(w>>16)==1 && (uint16_t)w==1150) {
        intptr_t unit=SendDlgItemMessageW(view.window,1150,0x147,0,0);
        stop_drag(0,0);if(unit>=0 && unit<4) {view.dimension_unit=(uint16_t)unit;dimensions_display();}return 1;
    }
    if(message==0x111 && (uint16_t)(w>>16)==0x200 && ((uint16_t)w==1007 || (uint16_t)w==1008)) {
        if(!view.size_updating && idle_edit()) {stop_drag(0,0);size_read((uint16_t)w-1007);}return 1;
    }
    if(message==0x111 && (uint16_t)(w>>16)==0x200 && (uint16_t)w>=1110 && (uint16_t)w<=1113) {view.ratio_reset=1;view.size_physical_edit=1;(void)queue(TWC_SETTINGS_REGION);return 1;}
    if(message==0x2b && l) {
        const struct ts_draw_item *item=(const struct ts_draw_item *)l;
        if(item->id!=1019 || item->window!=view.pane)return 0;
        (void)FillRect(item->dc,&item->area,GetStockObject(2));
        if(view.image_ready && view.dib && !view.uncertain) {
            int x=item->area.left+(item->area.right-item->area.left-(int)view.width)/2,y=item->area.top+(item->area.bottom-item->area.top-(int)view.height)/2;
            (void)StretchDIBits(item->dc,x,y,(int)view.width,(int)view.height,0,0,(int)view.bitmap_width,(int)view.bitmap_height,view.dib+view.dib_header,view.dib,0,0xcc0020);
            if(view.tracker_valid) {
                (void)DrawFocusRect(item->dc,&view.tracker);
                for(unsigned i=0;i<8;i++) {struct ts_rect handle;if(!ts_handle(&view.tracker,i,&handle))(void)FillRect(item->dc,&handle,GetStockObject(4));}
            }
        }
        /* DLGPROC's TRUE signals handling; DWLP_MSGRESULT supplies the
         * WM_DRAWITEM result returned by the dialog manager to its sender.
         * Set it last: nested GDI/dialog messages may reset the slot. */
        (void)ts_set_window_long(window,0,1);
        return 1;
    }
    return 0;
}
static void pointer_cursor(int hit) {
    unsigned id=hit==0 || hit==2?32642:hit==1 || hit==3?32643:hit==4 || hit==6?32645:hit==5 || hit==7?32644:hit==8?32649:32512;
    void *cursor=LoadCursorW(NULL,(const uint16_t *)(uintptr_t)id);if(cursor)(void)SetCursor(cursor);
}
static void drag_update(int32_t x,int32_t y) {
    struct ts_rect r=view.drag_tracker;int32_t dx=x-view.drag_x,dy=y-view.drag_y;int h=view.drag_handle;
    if(h==0 || h==3 || h==7 || h==8)r.left+=dx;
    if(h==1 || h==2 || h==5 || h==8)r.right+=dx;
    if(h==0 || h==1 || h==4 || h==8)r.top+=dy;
    if(h==2 || h==3 || h==6 || h==8)r.bottom+=dy;
    struct ts_rect clip={view.bounds.left+1,view.bounds.top+1,view.bounds.right-1,view.bounds.bottom-1};uint32_t w,hgt;
    if(ts_minimum(&view.bounds,&w,&hgt))return;
    if(view.keep_ratio?ts_adjust_constrained(&clip,w,hgt,(unsigned)h,view.ratio_width,view.ratio_height,&r):ts_adjust(&clip,w,hgt,(unsigned)h,&r))return;
    struct tw_rect_mils roi;
    if(ts_from_oriented(&view.bounds,view.physical_width,view.physical_height,&r,&view.drag_tracker,&view.drag_visual,view.orientation,&roi))return;
    view.size_tracker_hold=view.size_pending=view.size_invalid=0;view.tracker=r;view.region=view.visual_region=roi;dimensions_write();size_ratio_refresh();(void)InvalidateRect(view.pane,NULL,1);(void)queue(TWC_SETTINGS_REGION);
}
static intptr_t pane(void *window,uint32_t msg,uintptr_t w,intptr_t l) {
    if(msg==0x82) {
        stop_drag(0,0);
        if(RemoveWindowSubclass(window,tw_settings_win32_pane_procedure,0x1136))view.subclassed=0;else view.uncertain=1;
        return DefSubclassProc(window,msg,w,l);
    }
    if(msg==0x1f || (msg==0x215 && (void *)l!=window) || (msg==0x100 && w==0x1b) || msg==8) {
        if(view.dragging) {stop_drag(1,1);return 0;}
    }
    if(msg==5) {stop_drag(1,1);view.ratio_reset=1;visual();(void)InvalidateRect(window,NULL,1);}
    if(msg==0x201 && view.image_ready && view.tracker_valid && view.orientation==view.pending_orientation && view.physical_width && view.physical_height && !view.uncertain &&
       view.source->state==5 && !view.source->acquiring && (!view.queued || view.queued==TWC_SETTINGS_REGION)) {
        stop_drag(0,0);(void)SetFocus(window);if(view.size_pending)view.size_tracker_hold=0;view.size_pending=view.size_invalid=0;struct tw_rect_mils current;if(!dimensions_value(&current))view.region=current;visual();
        int32_t x=(int16_t)((uintptr_t)l&65535),y=(int16_t)(((uintptr_t)l>>16)&65535);int hit=ts_hit(&view.tracker,x,y);
        if(hit<0) {
            view.size_tracker_hold=0;view.region=(struct tw_rect_mils){0,0,view.physical_width,view.physical_height};visual();dimensions_write();size_ratio_refresh();(void)InvalidateRect(window,NULL,1);(void)queue(TWC_SETTINGS_REGION);return 0;
        }
        view.drag_x=x;view.drag_y=y;view.drag_handle=hit;view.drag_tracker=view.tracker;view.drag_region=view.region;view.drag_visual=view.visual_region;view.dragging=1;
        (void)SetCapture(window);if(GetCapture()!=window) {stop_drag(1,0);return 0;}pointer_cursor(hit);return 0;
    }
    if(msg==0x200 || msg==0x202) {
        int32_t x=(int16_t)((uintptr_t)l&65535),y=(int16_t)(((uintptr_t)l>>16)&65535);
        if(view.dragging) {
            if(GetCapture()!=window || (msg==0x200 && !(w&1)))stop_drag(1,1);
            else {drag_update(x,y);if(msg==0x202)stop_drag(0,1);}
            return 0;
        }
        if(msg==0x200 && view.image_ready)pointer_cursor(view.tracker_valid?ts_hit(&view.tracker,x,y):-1);
    }
    return DefSubclassProc(window,msg,w,l);
}
intptr_t SW_CALL tw_settings_win32_pane_procedure(void *window,uint32_t msg,uintptr_t w,intptr_t l,uintptr_t id,uintptr_t data) {
    if(window!=view.pane || id!=0x1136 || data!=(uintptr_t)&view || !view.source || !gui())return DefSubclassProc(window,msg,w,l);
    struct tw_source *s=view.source;uint16_t busy=s->callback_busy;s->callback_busy=1;intptr_t result=pane(window,msg,w,l);s->callback_busy=busy;return result;
}
intptr_t SW_CALL tw_settings_win32_procedure(void *window,uint32_t message,uintptr_t w,intptr_t l) {
    /* Queue-only callbacks reject Source reentry, including painting. Destruct
     * and DSM callbacks occur later inside a normal DS entry lifetime. */
    if(!view.source || !gui())return 0;
    struct tw_source *s=view.source;uint16_t saved=s->callback_busy;s->callback_busy=1;
    intptr_t result=procedure(window,message,w,l);if(view.uncertain)s->uncertain=1;s->callback_busy=saved;return result;
}
static uint16_t open(void *context,struct tw_source *s,void *parent) {
    (void)context;if(view.module || view.uncertain)return TWC_ASYNC_UNCERTAIN;
    if(!GetModuleHandleExW(4,(const uint16_t *)(uintptr_t)tw_settings_win32_procedure,&view.module)) {
        if(view.module) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}return TWC_CC_LOWMEMORY;
    }
    if(!view.module) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    view.thread=GetCurrentThreadId();view.source=s;view.parent=parent;view.session=s->session_generation;view.generation=s->settings_generation;
    if(sil_initialize(&view.images,view.image_slots,8)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    view.last_selected=-1;
    const struct tw_common_controls navigation_controls={sizeof(navigation_controls),0x10};
    if(!InitCommonControlsEx(&navigation_controls))return retire()?TWC_ASYNC_UNCERTAIN:TWC_CC_OPERATIONERROR;
    struct template t;make_template(&t);void *window=CreateDialogIndirectParamW(view.module,t.buffer.words,parent,tw_settings_win32_procedure,(intptr_t)&view);
    if(!window) {if(view.window) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}uint16_t cc=retire();return cc?cc:TWC_CC_LOWMEMORY;}
    if(window!=view.window || !view.alive) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    if(view.init_error) {if(!DestroyWindow(window) || view.alive || view.subclassed || view.uncertain) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}uint16_t cc=retire();return cc?cc:TWC_CC_OPERATIONERROR;}
    uint16_t cc=tw_progress_win32_open(window,0,NULL,tw_bound_request_cancel);if(cc) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    if(GetKeyState(0xa2)>=0 && GetKeyState(0xa3)>=0 && capture_win32_idle())view.timer=SetTimer(window,0x72be,400,NULL);
    (void)ShowWindow(window,1);return 0;
}
uint16_t tw_settings_win32_close(void *context) {
    (void)context;if(view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    uint16_t cc=tw_progress_win32_close(NULL);if(cc)return cc;
    if(view.alive) {stop_timer();if(!DestroyWindow(view.window) || view.alive) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}}
    if(view.subclassed || (view.pane && GetCapture()==view.pane)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    if(view.uncertain)return TWC_ASYNC_UNCERTAIN;
    if(view.module && clear_images())return TWC_ASYNC_UNCERTAIN;
    return retire();
}
int tw_settings_win32_event(void *context,const void *event) {
    (void)context;if(!view.alive || view.uncertain || !gui() || !event)return 0;
    const struct tw_win32_message *message=event;
    if(view.dragging && message->window==view.pane && message->message==0x100 && message->w==0x1b) {
        uint16_t saved=view.source->callback_busy;view.source->callback_busy=1;stop_drag(1,1);view.source->callback_busy=saved;return 1;
    }
    if(message->window==view.parent && message->message==0x113)return 1;
    return !!IsDialogMessageW(view.window,(struct tw_win32_message *)event);
}
const struct tw_settings_backend *tw_settings_win32_backend(void) {
    static const struct tw_settings_backend backend={NULL,open,command,complete};return &backend;
}
static uint16_t count_retained(void *context,uint32_t *count) {
    (void)context;*count=0;if(!view.module)return 0;
    if(view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    void *first=NULL;uint16_t cc=sil_first(&view.images,&first);if(cc || (view.images.count && !first))return TWC_ASYNC_UNCERTAIN;
    *count=view.images.count;return 0;
}
static uint16_t take_retained(void *context,const struct tw_source *s,struct tw_page *page,struct tw_palette *palette,struct tw_palette8 caches[4]) {
    (void)context;
    if(s!=view.source || !view.alive || view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    if(view.queued)return TWC_CC_SEQERROR;
    void *item=NULL;uint16_t cc=sil_first(&view.images,&item);if(cc || !item)return TWC_CC_SEQERROR;
    save_image();cc=clear_display();if(cc)return cc;
    struct preview_image *image=item;struct tw_source *snapshot=&view.transfer_snapshot;copy(snapshot,s,sizeof(*snapshot));
    te_copy(&snapshot->edits,&image->edits);snapshot->brightness=(int16_t)te_get(&image->edits,2,0);snapshot->contrast=te_get(&image->edits,4,0);
    cc=te_orientation(&image->edits,&snapshot->orientation);if(cc)return cc;
    cc=capture_win32_render_retained(snapshot,&image->page,&image->selected_roi,page,palette);if(cc)return cc;
    copy(caches,snapshot->palette8,sizeof(snapshot->palette8));
    void *taken=NULL;if(sil_pop(&view.images,&taken) || taken!=image) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    view.image_bytes-=image->page.bytes;view.last_selected=view.images.current;
    if(view.current==image) {view.current=NULL;view.original_pixels=NULL;zero(&view.original,sizeof(view.original));}
    view.unpublished=image;
    if(release_image(NULL,image))return TWC_ASYNC_UNCERTAIN;
    view.unpublished=NULL;navigation();return 0;
}
static uint16_t info_retained(void *context,const struct tw_source *s,struct tw_image_info *info) {
    (void)context;
    if(s!=view.source || !view.alive || view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    if(view.queued)return TWC_CC_SEQERROR;
    void *item=NULL;uint16_t cc=sil_first(&view.images,&item);if(cc || !item)return TWC_CC_SEQERROR;
    save_image();const struct preview_image *image=item;struct tw_source *snapshot=&view.transfer_snapshot;copy(snapshot,s,sizeof(*snapshot));
    te_copy(&snapshot->edits,&image->edits);snapshot->brightness=(int16_t)te_get(&image->edits,2,0);snapshot->contrast=te_get(&image->edits,4,0);
    cc=te_orientation(&image->edits,&snapshot->orientation);if(cc)return cc;
    return capture_win32_retained_info(snapshot,&image->page,&image->selected_roi,info);
}
static int release_retained(void *context,const struct tw_page *page) {
    (void)context;return capture_win32_release(NULL,page);
}
static uint16_t clear_retained(void *context) {
    (void)context;if(!view.module)return 0;
    if(view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    view.queued=0;stop_timer();
    uint16_t cc=clear_images();if(!cc)cc=tw_source_clear_selected(view.source);return cc;
}
const struct tw_preview_backend *tw_settings_win32_preview_backend(void) {
    static const struct tw_preview_backend backend={NULL,count_retained,take_retained,release_retained,clear_retained,info_retained};return &backend;
}
