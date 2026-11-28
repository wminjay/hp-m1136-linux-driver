/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic retained export flows. */
#define PREVIEW_TRANSFER_TEST_ENTRY preview_transfer_fixture_main
#include "test_twain_preview_transfer.c"
static void invalid_headers(void) {
    unsigned state,count,active,length,present,cancel;
    while(scanf("%u %u %u %u %u %u",&state,&count,&active,&length,&present,&cancel)==6) {
        struct tw_source source;struct tw_page_slot slots[3];unsigned char buffer[16384];
        tw_source_initialize(&source,NULL,(struct tw_profile){1,150,150});assert(tw_source_enable_page_queue(&source,slots,3));
        source.owner=42;source.state=(uint16_t)state;source.held=(uint16_t)active;source.pending_count=count;source.pending_bytes=count*4;
        source.async_error=cancel?TWC_ACQUIRE_CANCEL:0;
        struct tw_image_memory x;memset(&x,0xa5,sizeof(x));x.memory=(struct tw_memory){8,length,present?buffer:NULL};
        unsigned char before[sizeof(x)];memcpy(before,&x,sizeof(x));
        uint16_t rc=tw_source_entry(&source,&app,2,TWC_IMAGE_MEMORY,TWC_GET,&x);
        assert(!memcmp(before,&x,sizeof(x)));
        printf("%u %u %u %u %u\n",rc,source.condition,source.state,source.pending_count,source.held);
    }
}
int main(int argc,char **argv) {
    if(argc==2) {assert(!strcmp(argv[1],"--invalid"));invalid_headers();return 0;}
    assert(argc==4);const char *mode=argv[1];unsigned pixel=(unsigned)atoi(argv[2]),method=(unsigned)atoi(argv[3]);
    assert(pixel<4 && method<3);
    f.ui_mode="ui-list-preview-export-staging";f.selected_dpi=150;f.selected_pixel=pixel<=1?1:2;
    f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;f.bottom=1169;f.right=850;provider.count=3;provider.stream=1;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,method);
    if(pixel==3)assert(!twain_capture_set_palette_selector(1002));
    if(method==1) {struct tw_setup_file setup={"C:\\DriverLab\\staging.bmp",2,0};assert(!call(1,TWC_SETUP_FILE,TWC_SET,&setup));}
    struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));
    ui_button(1018);ui_dispatch();run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    void *second_master=NULL;
    for(unsigned i=0;i<31;i++)if(f.allocations[i]==f.ui_master)second_master=f.allocations[i+1];
    assert(second_master);
    struct tw_pending pending={1,0xa5a5a5a5};assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending));
    for(unsigned page=0;page<3;page++) {
        unsigned live=f.live,retired=f.ui_master_attempts;struct tw_image_info info,again;
        assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info));
        for(unsigned repeat=0;repeat<5;repeat++) {
            assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&again) && !memcmp(&info,&again,sizeof(info)));
            assert(f.live==live && f.ui_master_attempts==retired && f.ui_nav_total==3-page);
            pending_count(65535);
        }
        unsigned char bytes[16384];struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){8,sizeof(bytes),bytes};
        assert(call(2,TWC_IMAGE_INFO,TWC_GET,NULL)==TWC_FAILURE);
        assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==TWC_FAILURE);
        uint32_t bad[]={0,16383,0x80000000};
        for(unsigned i=0;i<3;i++) {transfer.memory.length=bad[i];assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_FAILURE);}
        transfer.memory.length=sizeof(bytes);transfer.memory.data=NULL;assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_FAILURE);
        transfer.memory.data=bytes;
        assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,NULL)==TWC_FAILURE);
        assert(f.live==live && f.ui_master_attempts==retired && f.ui_nav_total==3-page);
        if(!strcmp(mode,"clear-fail")) {
            transfer.memory.flags=0;assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_FAILURE);
            assert(f.ui_nav_total==2 && f.ui_master_attempts==retired);
            live=f.live;retired=f.ui_master_attempts;f.ui_master=second_master;f.ui_master_fail=1;
            assert(call(1,TWC_PENDING,TWC_ENDXFER,&pending)==TWC_FAILURE && f.live==live && f.ui_master_attempts==retired+1);
            f.ui_master_fail=0;assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE && f.live==live && f.ui_master_attempts==retired+1);
            return 0;
        }
        if(!strcmp(mode,"alloc") && !page) {
            f.ui_rotation_alloc_fail=1;
            assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&again) && f.ui_rotation_alloc_fail==1);
            assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_FAILURE && f.ui_nav_total==3 && f.ui_master_attempts==retired);
            assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&again) && !memcmp(&info,&again,sizeof(info)));pending_count(65535);
        }
        emit_transfer(method,&info);assert(f.ui_nav_total==2-page && f.ui_master_attempts==retired);
        pending_count(page==2?0:65535);
        assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && pending.count==2-page && pending.eoj==0xa5a5a5a5);
    }
    assert(f.starts==1 && !f.live && !f.module_owned);
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));return 0;
}
