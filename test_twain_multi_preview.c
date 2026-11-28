/* SPDX-License-Identifier: GPL-2.0-or-later. Memory-only complete bound path. */
#include "scan_edit_pipeline.h"
#include "scan_edit_order.h"
#define PROVIDER_TEST_ENTRY provider_fixture_main
#include "test_scan_live_provider.c"
static void select_image(unsigned index) {
    assert(f.settings_dialog(opaque(151),0x114,8u|((uintptr_t)index<<16),(intptr_t)opaque(190))==1);
    if(f.ui_action)ui_dispatch();
    assert(f.ui_nav_current==index+1 && f.ui_nav_position==index && !f.worker_active && !f.module_owned);
}
static uint32_t dib_hash(void) {
    ui_draw();uint32_t v=2166136261u;
    for(unsigned i=0;i<f.ui_dib_bytes;i++)v=(v^f.ui_dib[i])*16777619u;
    return v;
}
static int16_t default_brightness(void) {
    struct tw_capability cap={.cap=0x1101};
    assert(!call(1,TWC_CAPABILITY,TWC_GETCURRENT,&cap));
    const struct tw_onevalue *value=GlobalLock(cap.handle);
    int16_t whole=(int16_t)value->item;
    GlobalUnlock(cap.handle);GlobalFree(cap.handle);return whole;
}
#ifndef MULTI_PREVIEW_TEST_ENTRY
#define MULTI_PREVIEW_TEST_ENTRY main
#endif
int MULTI_PREVIEW_TEST_ENTRY(int argc,char **argv) {
    if(argc>=3 && !strcmp(argv[1],"bound"))return retained_fixture_main(argc-1,argv+1);
    if(argc>=3 && !strcmp(argv[1],"provider"))return provider_fixture_main(argc-1,argv+1);
    assert(argc==3);unsigned pixel=(unsigned)atoi(argv[2]);assert(pixel<4);
    unsigned failure=!strcmp(argv[1],"view-alloc"),limit=!strcmp(argv[1],"limit"),
        quarantine=!strcmp(argv[1],"free-fail"),empty=!strcmp(argv[1],"empty");
    f.ui_mode=failure?"ui-live-multi-view-alloc":quarantine?"ui-list-ui-live-multi":"ui-live-multi";
    f.selected_dpi=150;f.selected_pixel=pixel<=1?1:2;f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;
    f.bottom=1169;f.right=850;provider.count=limit?9:3;provider.stream=1;provider.extra=1;provider.empty=empty;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);assert(!twain_capture_set_edit(2,317));
    struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));
    ui_button(1018);ui_dispatch();assert(f.worker_active && !f.starts && !f.live);
    run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    assert(!f.worker_active && !f.module_owned && !f.changed_owned && !f.space_owned && !f.dsm_ready);
    if(failure || limit || empty) {
        assert(!f.live && !f.ui_nav_total && !f.ui_nav_visible);
        assert(f.starts==1 && (limit?f.stream_cancel_commands==1:!f.stream_cancel_commands));
    } else {
        assert(f.live==4 && f.ui_nav_total==3 && f.ui_nav_current==3 && f.ui_nav_visible==15);
        assert(!f.ui_brightness && default_brightness()==317);
        if(!strcmp(argv[1],"navigate")) {
            unsigned posts=f.ui_posts;
            assert(f.settings_dialog(opaque(151),0x114,8u,(intptr_t)opaque(190))==1);
            assert(f.settings_dialog(opaque(151),0x114,8u|1u<<16,(intptr_t)opaque(190))==1 && f.ui_posts==posts+1);
            ui_dispatch();assert(f.ui_nav_current==2);
            posts=f.ui_posts;
            assert(f.settings_dialog(opaque(151),0x114,8u,(intptr_t)opaque(190))==1);
            assert(f.settings_dialog(opaque(151),0x114,8u|1u<<16,(intptr_t)opaque(190))==1 && f.ui_posts==posts+1);
            ui_dispatch();assert(f.ui_nav_current==2 && f.starts==1 && f.live==4);
        }
        uint32_t hash[3];
        for(unsigned i=0;i<3;i++) {
            select_image(i);ui_assert_roi(0,0,(3+i)*1000/150,(2+i)*1000/150);hash[i]=dib_hash();
        }
        assert(hash[0]!=hash[1] && hash[1]!=hash[2]);
        select_image(0);ui_live_change(-500,250);ui_dispatch();uint32_t edited=dib_hash();assert(edited!=hash[0]);
        assert(default_brightness()==-500);
        select_image(1);assert(!f.ui_brightness && !f.ui_contrast && dib_hash()==hash[1] && default_brightness()==-500);
        ui_live_change(683,0);ui_dispatch();uint32_t edited_second=dib_hash();assert(edited_second!=hash[1]);
        select_image(0);assert(f.ui_brightness==-500 && f.ui_contrast==250 && dib_hash()==edited && default_brightness()==683);
        ui_text(0,"0");ui_text(1,"0");ui_text(2,"0.010");ui_text(3,"0.008");ui_button(1115);ui_dispatch();
        ui_assert_roi(0,0,10,8);select_image(1);ui_assert_roi(0,0,26,20);
        assert(dib_hash()==edited_second);select_image(0);ui_assert_roi(0,0,10,8);
        /* Ignored scroll code, foreign control, repeated selection and stale
         * generation must not switch the current page or acquire again. */
        unsigned posts=f.ui_posts;
        assert(f.settings_dialog(opaque(151),0x114,1u|2u<<16,(intptr_t)opaque(190))==1 && f.ui_posts==posts);
        assert(!f.settings_dialog(opaque(151),0x114,8u|2u<<16,(intptr_t)opaque(191)) && f.ui_posts==posts);
        select_image(0);assert(f.ui_posts==posts);
        if(quarantine) {
            assert(f.ui_master);f.ui_master_fail=1;ui_button(1018);ui_dispatch();
            assert(f.ui_master_attempts==1 && f.live==3 && !f.worker_active && f.starts==1);
            f.ui_master_fail=0;assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE);
            assert(f.ui_master_attempts==1 && f.live==3 && f.settings_owned);
            puts("PASS quarantined multi-preview ownership; synthetic only");return 0;
        }
        /* A second New Scan replaces the entire batch. */
        provider.count=2;ui_button(1018);ui_dispatch();assert(f.worker_active && !f.live);
        run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
        assert(f.ui_nav_total==2 && f.ui_nav_current==2 && f.live==3 && f.starts==2);
        select_image(0);assert(!f.ui_brightness && default_brightness()==683);
    }
    if(!strcmp(argv[1],"order")) {
        assert(pixel==2);select_image(1);ui_live_change(0,-683);ui_sharp_change(683);ui_dispatch();
        ui_text(0,"0");ui_text(1,"0");ui_text(2,"8.500");ui_text(3,"11.690");ui_button(1115);ui_dispatch();
        provider.stream=0;provider.index=1;provider.count=1;f.right=850;f.bottom=1169;
    }
    if(!strcmp(argv[1],"accept") || !strcmp(argv[1],"order")) {
        if(strcmp(argv[1],"order")) {select_image(1);provider.count=1;f.right=f.bottom=2;}ui_button(1003);ui_dispatch();
        assert(f.worker_active && !f.live);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
        assert(f.dsm_ready==1 && !f.settings_show && f.module_owned);
        struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info));
        assert(info.width==(!strcmp(argv[1],"order")?4:3) && info.height==(!strcmp(argv[1],"order")?3:2));
        unsigned char buffer[16384];struct tw_image_memory memory={0};
        memory.memory=(struct tw_memory){0xa, sizeof(buffer),buffer};
        assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&memory)==TWC_XFERDONE && memory.rows==(!strcmp(argv[1],"order")?3u:2u) && memory.bytes_written);
        if(!strcmp(argv[1],"order")) {
            unsigned char raw[36],expected[4096],opposite[4096],work[4096];
            for(unsigned y=0;y<3;y++)for(unsigned x=0;x<4;x++)for(unsigned channel=0;channel<3;channel++)raw[y*12+x*3+channel]=(unsigned char)(53+x*31+y*79+channel*47);
            struct tw_page input={raw,NULL,36,4,3,12,150,150,2},result;struct te_list records;te_reset(&records);
            assert(!te_add(&records,4,-683) && !te_add(&records,3,683));
            assert(!ep_apply(&input,NULL,&records,expected,sizeof(expected),work,sizeof(work),&result));
            te_reset(&records);assert(!te_add(&records,3,683) && !te_add(&records,4,-683));
            assert(!ep_apply(&input,NULL,&records,opposite,sizeof(opposite),work,sizeof(work),&result));
            assert(memcmp(expected,opposite,36));
            assert(memory.bytes_written==36 && !memcmp(buffer,expected,36));
        }
        struct tw_pending pending={.count=42,.eoj=0xa5a5a5a5};
        assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && pending.eoj==0xa5a5a5a5 && !f.live && !f.module_owned);
    }
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui));
    assert(!f.live && !f.module_owned && !f.settings_owned && !f.window_owned && !f.critical[0] && !f.critical[1]);
    assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
    puts("PASS bound multi-preview navigation, per-page pixels/edits/ROI and ownership; synthetic only");
    return 0;
}
