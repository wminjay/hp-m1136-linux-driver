/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const struct tw_rect_mils defaults={1000,2000,3000,5000};
static void initialize(struct tw_source *s) {
    tw_source_initialize(s,NULL,(struct tw_profile){1,150,150});assert(tw_source_enable_scan_settings(s));
    s->state=5;s->settings_active=1;s->settings_job=TWC_SETTINGS_PREVIEW;s->held=1;s->scan_roi=defaults;
}
static void lifecycle(void) {
    struct tw_source s;initialize(&s);const struct tw_rect_mils observed={0,0,8501,11691};
    assert(!tw_source_scan_region(NULL) && tw_source_scan_region(&s)==&s.scan_roi);
    assert(tw_source_select_preview(NULL,&observed)==10 && tw_source_select_preview(&s,NULL)==10);
    struct tw_source before=s;
    const struct tw_rect_mils bad[]={{1,0,8500,11690},{0,1,8500,11690},{0,0,0,11690},{0,0,8500,0},{0,0,15001,10},{0,0,10,15001}};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++)assert(tw_source_select_preview(&s,bad+i)==10 && !memcmp(&s,&before,sizeof(s)));
    s.async_pending=1;before=s;assert(tw_source_select_preview(&s,&observed)==11 && !memcmp(&s,&before,sizeof(s)));s.async_pending=0;
    s.acquiring=1;assert(tw_source_select_preview(&s,&observed)==11);s.acquiring=0;s.held=0;assert(tw_source_select_preview(&s,&observed)==11);s.held=1;
    assert(!tw_source_select_preview(&s,&observed) && tw_source_scan_region(&s)==&s.selected_roi && !memcmp(&s.scan_roi,&defaults,16) && !memcmp(&s.selected_extent,&observed,16));
    s.held=0;assert(!tw_source_set_scan_region(&s,&observed));struct tw_scan_request request;assert(!tw_source_scan_request(&s,&request) && request.top==0 && request.left==0 && request.right==850 && request.bottom==1169);
    const int32_t raw[]={-9,-1,8510,11700};assert(!tw_source_set_scan_size_region(&s,raw) && !memcmp(&s.selected_roi,raw,16) && !memcmp(&s.scan_roi,&defaults,16) && !memcmp(&s.selected_extent,&observed,16));
    s.acquiring=1;before=s;assert(tw_source_clear_selected(&s)==11 && !memcmp(&s,&before,sizeof(s)));s.acquiring=0;
    assert(!tw_source_clear_selected(&s) && !s.selected_present && tw_source_scan_region(&s)==&s.scan_roi && !memcmp(&s.scan_roi,&defaults,16));
    assert(!tw_source_clear_selected(&s) && tw_source_clear_selected(NULL)==10);
}
static struct tw_source snapshot;
static unsigned releases,finishes,completes;
static unsigned char pixels[33*32];
static uint16_t collect(void *context,int mode,const struct tw_source **out) {(void)context;assert(mode==2);*out=&snapshot;return 0;}
static int release_page(void *context,const struct tw_page *page) {(void)context;assert(page->data==pixels && page->lease==pixels);releases++;return 0;}
static uint16_t finish(void *context) {(void)context;finishes++;return 0;}
static uint16_t complete(void *context,struct tw_source *s,uint16_t job,uint16_t cc) {
    (void)context;assert(!cc && job==1 && s->held && !s->async_pending && !s->acquiring && s->preview_region_valid);
    assert(s->preview_region.right==220 && s->preview_region.bottom==213);completes++;
    return tw_source_select_preview(s,&s->preview_region);
}
static void publish(void) {
    struct tw_source s;initialize(&s);s.held=0;s.acquiring=s.async_pending=1;s.async_backend.collect=collect;s.async_backend.finish=finish;s.backend.release=release_page;s.settings_backend.complete=complete;
    snapshot=s;snapshot.page=(struct tw_page){pixels,pixels,sizeof(pixels),33,32,33,150,150,1};snapshot.preview_region=(struct tw_rect_mils){0,0,220,213};snapshot.preview_region_valid=1;
    assert(!tw_source_collect_async(&s,2) && releases==1 && finishes==1 && completes==1 && !s.held && !s.preview_region_valid && s.selected_present);
    assert(!memcmp(&s.scan_roi,&defaults,16) && s.selected_roi.right==220 && s.selected_extent.bottom==213 && s.state==5);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--layout")) {
        int32_t input[6];while(fread(input,1,sizeof(input),stdin)==sizeof(input)) {
            struct tw_source s;initialize(&s);struct tw_rect_mils region;memcpy(&region,input,16);assert(!tw_source_select_preview(&s,&region));s.units=(uint16_t)input[4];s.profile.x_dpi=s.profile.y_dpi=(uint16_t)input[5];
            struct {unsigned char before[16];struct tw_image_layout value;unsigned char after[16];} out;memset(&out,0xa5,sizeof(out));assert(!tw_scan_layout(&s,TWC_GET,&out.value));
            for(unsigned i=0;i<16;i++)assert(out.before[i]==0xa5 && out.after[i]==0xa5);
            assert(!memcmp(&s.scan_roi,&defaults,16) && !memcmp(&s.selected_roi,&region,16) && fwrite(&out.value,1,28,stdout)==28);
        }
        assert(feof(stdin) && !ferror(stdin));return 0;
    }
    assert(argc==1);lifecycle();publish();puts("selected region ownership, receiver publication and original Layout passed; synthetic only");return 0;
}
