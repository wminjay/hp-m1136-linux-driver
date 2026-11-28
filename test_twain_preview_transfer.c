/* SPDX-License-Identifier: GPL-2.0-or-later. Bound memory-only vector handoff. */
#define MULTI_PREVIEW_TEST_ENTRY multi_preview_fixture_main
#include "test_twain_multi_preview.c"
static void pending_count(uint16_t expected) {
    struct tw_pending p={.count=42,.eoj=0xa5a5a5a5};
    assert(!call(1,TWC_PENDING,TWC_GET,&p) && p.count==expected && p.eoj==0xa5a5a5a5);
}
static void edit_variant(unsigned index) {
    select_image(index);f.ui_invert=1;ui_button(1130);ui_live_change(73,100);ui_orientation_set(5);ui_dispatch();
    f.ui_scale=3;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();
}
static void emit_transfer(unsigned method,const struct tw_image_info *info) {
    unsigned char memory[16384]={0};const unsigned char *data=memory;void *handle=NULL;uint32_t bytes=0,stride=0;
    if(method==2) {
        struct tw_image_memory x={0};x.memory=(struct tw_memory){8,sizeof(memory),memory};
        assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==TWC_XFERDONE && x.rows==(uint32_t)info->height);
        bytes=x.bytes_written;stride=x.bytes_per_row;
    } else if(method==0) {
        assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==TWC_XFERDONE && handle);data=GlobalLock(handle);
        unsigned bits=(unsigned)data[14]|(unsigned)data[15]<<8;
        stride=(((uint32_t)info->width*bits+31)/32)*4;
        bytes=40+(bits<=8?(1u<<bits)*4:0)+stride*(uint32_t)info->height;
    } else {
        assert(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==TWC_XFERDONE);data=f.file;bytes=f.file_used;
    }
    uint32_t fields[]={(uint32_t)info->width,(uint32_t)info->height,(uint16_t)info->x_dpi.whole,
        (uint16_t)info->y_dpi.whole,(uint16_t)info->pixel_type,method,stride,bytes};
    assert(fwrite(fields,sizeof(fields),1,stdout)==1 && fwrite(data,1,bytes,stdout)==bytes);
    if(handle) {GlobalUnlock(handle);GlobalFree(handle);}
}
#ifndef PREVIEW_TRANSFER_TEST_ENTRY
#define PREVIEW_TRANSFER_TEST_ENTRY main
#endif
int PREVIEW_TRANSFER_TEST_ENTRY(int argc,char **argv) {
    if(argc>=3 && !strcmp(argv[1],"multi"))return multi_preview_fixture_main(argc-1,argv+1);
    assert(argc==4);const char *mode=argv[1];unsigned pixel=(unsigned)atoi(argv[2]),method=(unsigned)atoi(argv[3]);assert(pixel<4 && method<3);
    f.ui_mode=!strcmp(mode,"master-free")?"ui-list-preview-transfer":"ui-preview-transfer";
    f.selected_dpi=150;f.selected_pixel=pixel<=1?1:2;f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;
    f.bottom=1169;f.right=850;provider.count=3;provider.stream=1;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,method);
    if(pixel==3)assert(!twain_capture_set_palette_selector(1002));
    if(method==1) {struct tw_setup_file setup={"C:\\DriverLab\\preview.bmp",2,0};assert(!call(1,TWC_SETUP_FILE,TWC_SET,&setup));}
    struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));pending_count(0);
    ui_button(1018);ui_dispatch();run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    assert(f.live==4 && f.ui_nav_total==3 && !f.module_owned && !f.dsm_ready);pending_count(65535);
    if(!strcmp(mode,"edited")) {edit_variant(0);edit_variant(2);select_image(1);}
    if(!strcmp(mode,"crop")) {
        select_image(0);ui_text(0,"0");ui_text(1,"0");ui_text(2,"0.010");ui_text(3,"0.008");ui_button(1115);ui_dispatch();
        select_image(1);
    }
    if(!strcmp(mode,"reset-queued")) {
        assert(f.settings_dialog(opaque(151),0x114,8u,(intptr_t)opaque(190))==1 && f.ui_action);
    }
    struct tw_pending p={.count=0,.eoj=0xa5a5a5a5};
    assert(call(1,TWC_PENDING,TWC_ENDXFER,&p)==TWC_FAILURE && !p.count && p.eoj==0xa5a5a5a5);pending_count(65535);
    if(!strcmp(mode,"cancel")) {ui_button(2);ui_dispatch();pending_count(0);assert(!f.live && f.dsm_close==1);}
    else {
        p.count=1;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==1 && p.eoj==0xa5a5a5a5);pending_count(65535);
        if(!strcmp(mode,"reset-before") || !strcmp(mode,"reset-queued") || !strcmp(mode,"end-before")) {
            assert(!call(1,TWC_PENDING,!strcmp(mode,"end-before")?TWC_ENDXFER:TWC_RESET,&p) && !p.count && p.eoj==0xa5a5a5a5);
            if(!strcmp(mode,"reset-queued"))ui_dispatch();
            pending_count(0);assert(!f.live && !f.ui_nav_total);
        } else {
            for(unsigned i=0;i<3;i++) {
                struct tw_image_info info;
                unsigned char scratch[16384];struct tw_image_memory probe={0};probe.memory=(struct tw_memory){8,sizeof(scratch),scratch};
                if(!strcmp(mode,"alloc") && !i) {
                    f.ui_rotation_alloc_fail=1;
                    assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && f.live==4 && f.ui_nav_total==3);
                    assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&probe)==TWC_FAILURE && f.live==3 && f.ui_nav_total==3);pending_count(65535);
                }
                if(!strcmp(mode,"master-free") && !i)f.ui_master_fail=1;
                uint16_t rc=call(2,TWC_IMAGE_INFO,TWC_GET,&info);
                if(!strcmp(mode,"master-free")) {
                    assert(!rc && f.ui_nav_total==3 && !f.ui_master_attempts);
                    rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&probe);
                    unsigned retained=4+(pixel==3);
                    assert(rc==TWC_FAILURE && f.ui_master_attempts==1 && f.live==retained && f.settings_owned && !f.module_owned);
                    f.ui_master_fail=0;assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE && f.ui_master_attempts==1 && f.live==retained);
                    puts("PASS quarantined retained master and taken lease");return 0;
                }
                assert(!rc && info.pixel_type==(int16_t)pixel && info.x_dpi.whole==150 && f.ui_nav_total==3-i);pending_count(65535);
                if(!strcmp(mode,"reset-active")) {
                    assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&probe)==TWC_XFERDONE && f.ui_nav_total==2);
                    assert(!call(1,TWC_PENDING,TWC_RESET,&p) && !p.count && f.live==1+(pixel==3) && !f.ui_nav_total);pending_count(0);
                    assert(call(1,TWC_PENDING,TWC_ENDXFER,&p)==TWC_FAILURE && !p.count && !f.live && p.eoj==0xa5a5a5a5);break;
                }
                emit_transfer(method,&info);pending_count(i==2?0:65535);
                if(!strcmp(mode,"release-free") && !i) {
                    unsigned retained=3+(pixel==3);
                    f.ui_free_fail=1;assert(call(1,TWC_PENDING,TWC_ENDXFER,&p)==TWC_FAILURE && f.live==retained);
                    f.ui_free_fail=0;assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE && f.live==retained && f.settings_owned);
                    return 0;
                }
                assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==2-i && p.eoj==0xa5a5a5a5);
                pending_count(i==2?0:65535);
            }
        }
    }
    assert(f.starts==1 && !f.worker_active && !f.live && !f.module_owned);
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !f.settings_owned && !f.window_owned);
    assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));return 0;
}
