/* SPDX-License-Identifier: GPL-2.0-or-later. Actual guarded UI configuration. */
#include "twain_settings_transition.h"
#include "scan_image_edits.h"
#define PREVIEW_TRANSFER_TEST_ENTRY transfer_fixture_main
#include "test_twain_preview_transfer.c"
static const struct te_record initial_edits[]={{0,1},{2,17},{4,-31},{3,37},{7,41},{8,-43},{9,47},{10,53},{6,150}};
static void words(const uint32_t *p,size_t n) {assert(fwrite(p,4,n,stdout)==n);}
static int policy_main(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<2000);
    for(uint32_t i=0;i<count;i++) {
        uint32_t p[8];assert(fread(p,4,8,stdin)==8);assert(p[0]<2 && p[1]<4 && p[4]<2 && p[5]<2);
        unsigned prompt=p[0]?tst_dpi_prompt(p[4],p[5],p[3],p[2]):tst_format_prompt(p[4],p[5],p[3],(uint16_t)p[2]);
        unsigned accepted=!prompt || p[6]!=2,remaining=prompt && accepted?0:p[7];
        struct te_list records;te_reset(&records);
        if(!p[0])for(unsigned j=0;j<sizeof(initial_edits)/sizeof(initial_edits[0]);j++)assert(!te_add(&records,initial_edits[j].kind,initial_edits[j].value));
        if(!p[0] && accepted) {
            uint32_t mask=tst_reset_kinds((uint16_t)p[1],(uint16_t)p[2]);
            for(unsigned kind=2;kind<TE_KINDS;kind++)if(mask&(1u<<kind))assert(!sie_set(&records,NULL,kind,0));
        }
        uint32_t out[]={accepted,prompt,remaining,p[0]?0:tst_panels((uint16_t)(accepted?p[2]:p[1])),records.count};words(out,5);
        assert(fwrite(records.records,sizeof(records.records[0]),records.count,stdout)==records.count);
    }
    assert(fgetc(stdin)==EOF);return 0;
}
static uint32_t capability_item(uint16_t id) {return current(id);}
static unsigned radio_index(unsigned pixel) {return pixel==2?0:pixel==1?1:pixel==0?2:3;}
static void modal_probe(void) {
    unsigned live=f.live;
    assert(call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE);
    assert(twain_capture_set_settings_mode(0,0)==TWC_CC_SEQERROR);
    assert(!f.settings_dialog(opaque(151),0x111,1101,(intptr_t)opaque(159)));
    assert(f.live==live && f.settings_owned && !f.worker_active);
}
static void modal_destroy(void) {modal_probe();assert(!f.settings_dialog(opaque(151),0x82,0,0));}
static void setup_transition(unsigned pixel,unsigned shared,unsigned paper,unsigned present,unsigned method,int master) {
    f.ui_mode=master?"ui-list-setting-transitions":"ui-setting-transitions";
    f.selected_dpi=shared && paper?300:150;f.selected_pixel=pixel<=1?1:2;f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;
    f.bottom=1169;f.right=850;provider.count=3;provider.stream=1;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,method);
    set(0x1118,7,f.selected_dpi);
    if(pixel==3)assert(!twain_capture_set_palette_selector(1002));
    if(method==1) {struct tw_setup_file setup={"C:\\DriverLab\\setting.bmp",2,0};assert(!call(1,TWC_SETUP_FILE,TWC_SET,&setup));}
    assert(twain_capture_set_settings_mode(2,paper)==TWC_CC_BADVALUE);
    assert(!twain_capture_set_settings_mode((uint16_t)shared,(uint16_t)paper));
    for(unsigned i=0;i<sizeof(initial_edits)/sizeof(initial_edits[0]);i++)assert(!twain_capture_set_edit(initial_edits[i].kind,initial_edits[i].value));
    struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));
    f.ui_message_hook=modal_probe;
    if(present) {ui_button(1018);ui_dispatch();run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(f.live==4 && f.ui_nav_total==3);}
    assert(default_brightness()==17 && f.ui_contrast_enabled==(pixel!=0) && f.ui_sharpen_enabled==(pixel!=0));
}
static void finish_transition(unsigned starts) {
    assert(f.starts==starts && !f.worker_active && !f.module_owned);
    struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui));
    assert(!f.live && !f.module_owned && !f.settings_owned && !f.window_owned);
    assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
}
static void dpi_click(unsigned index) {f.ui_dpi=index;assert(f.settings_dialog(opaque(151),0x111,1016u|1u<<16,0)==1);}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--policy"))return policy_main();
    if(argc>=3 && !strcmp(argv[1],"bridge"))return transfer_fixture_main(argc-1,argv+1);
    assert(argc==8);const char *mode=argv[1];unsigned old=(unsigned)atoi(argv[2]),target=(unsigned)atoi(argv[3]),
        shared=(unsigned)atoi(argv[4]),paper=(unsigned)atoi(argv[5]),reply=(unsigned)atoi(argv[6]),present=(unsigned)atoi(argv[7]);
    int changing=!strcmp(mode,"change-accept") || !strcmp(mode,"change-inverted");
    unsigned changed_method=shared;if(changing)shared=1;
    assert(old<4 && shared<2 && paper<2 && reply<3 && present<2);
    int accepting=!strcmp(mode,"accept") || !strcmp(mode,"accept-edited");
    setup_transition(old,shared,paper,present,changing?changed_method:accepting?target:2,!strcmp(mode,"master-free"));f.ui_message_reply=(int)reply;
    if(!strcmp(mode,"reopen")) {
        assert(shared && paper && present);ui_button(1003);ui_dispatch();assert(!f.worker_active && f.dsm_ready==1);
        struct tw_pending p={42,0xa5a5a5a5};assert(!call(1,TWC_PENDING,TWC_RESET,&p) && !p.count);finish_transition(1);
        f.selected_dpi=150;f.selected_pixel=2;f.scenario=DEFAULT_RGB;f.right=850;f.bottom=1169;
        assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x103,4,2);
        struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));ui_button(1018);ui_dispatch();run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
        assert(f.starts==2 && !f.module_owned);f.right=3;f.bottom=2;
        ui_button(1003);ui_dispatch();assert(f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
        assert(!call(1,TWC_PENDING,TWC_RESET,&p) && !p.count);finish_transition(3);return 0;
    }
    if(changing) {
        assert(present && paper && target<4 && changed_method<3);unsigned starts=1;
        if(!strcmp(mode,"change-inverted")) {f.ui_invert=1;ui_button(1130);ui_dispatch();}
        ui_button(1101+radio_index(target));if(f.ui_action)ui_dispatch();
        if(!f.ui_nav_total) {
            f.selected_pixel=target<=1?1:2;f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;
            ui_button(1018);ui_dispatch();assert(f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);starts++;
        }
        ui_button(1003);ui_dispatch();assert(!f.worker_active && f.dsm_ready==1 && f.starts==starts);
        for(unsigned i=0;i<3;i++) {
            struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info));emit_transfer(changed_method,&info);
            struct tw_pending p={42,0xa5a5a5a5};assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==2-i && p.eoj==0xa5a5a5a5);
        }
        assert(f.ui_message_calls==(old<=1 && target>=2));finish_transition(starts);return 0;
    }
    if(accepting) {
        if(!strcmp(mode,"accept-edited")) {edit_variant(0);edit_variant(2);select_image(1);}
        unsigned starts=f.starts;if(!(shared && paper) && present) {f.right=3;f.bottom=2;}ui_button(1003);ui_dispatch();
        if(shared && paper) {
            assert(!f.worker_active && f.starts==starts);
            if(!present) {assert(!f.dsm_ready);finish_transition(starts);return 0;}
            assert(f.dsm_ready==1 && !f.settings_show);
            for(unsigned i=0;i<3;i++) {
                struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info));emit_transfer(target,&info);
                struct tw_pending p={42,0xa5a5a5a5};assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==2-i && p.eoj==0xa5a5a5a5);
            }
        } else {
            assert(f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
            assert(f.starts==starts+1 && f.dsm_ready);struct tw_pending p={42,0xa5a5a5a5};assert(!call(1,TWC_PENDING,TWC_RESET,&p) && !p.count);starts++;
        }
        finish_transition(starts);return 0;
    }
    if(!strcmp(mode,"sequence")) {
        assert(old==1 && shared && paper && present);unsigned posts=f.ui_posts;
        f.ui_message_reply=2;ui_button(1101);dpi_click(6);assert(f.ui_message_calls==2 && f.ui_pixel==1 && f.ui_dpi==4 && f.ui_nav_total==3 && f.ui_posts==posts);
        f.ui_message_reply=1;dpi_click(6);assert(f.ui_nav_total==0 && !f.live && f.ui_message_calls==3);
        ui_button(1101);assert(f.ui_message_calls==3 && f.ui_posts==posts+1);ui_dispatch();
        assert(capability_item(0x101)==2 && capability_item(0x1118)==1200u && default_brightness()==17);pending_count(0);
        finish_transition(1);return 0;
    }
    unsigned master_dpi=shared && paper?300:150;
    unsigned is_dpi=!strcmp(mode,"dpi"),prompt=is_dpi?tst_dpi_prompt(shared,paper,present?master_dpi:19200,(uint32_t[]){75,100,150,200,300,600,1200,2400,4800,9600,19200}[target]):
        tst_format_prompt(shared,paper,present?tst_output_id((uint16_t)(old<=1?1:2)):0x8016,(uint16_t)target);
    if(!strcmp(mode,"master-free")) {assert(prompt);f.ui_master_fail=1;}
    if(!strcmp(mode,"modal-destroy")) {assert(prompt);f.ui_message_hook=modal_destroy;}
    unsigned before=present?dib_hash():0;
    if(is_dpi)dpi_click(target);else ui_button(1101+radio_index(target));
    if(!strcmp(mode,"master-free") || !strcmp(mode,"modal-destroy")) {
        assert(f.settings_owned && f.starts==1 && f.ui_message_calls==1);
        if(!strcmp(mode,"master-free"))assert(f.ui_master_attempts==1 && f.live==3);
        else assert(f.live==4);
        f.ui_master_fail=0;struct tw_ui ui={1,1,opaque(50)};assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE);
        if(!strcmp(mode,"master-free"))assert(f.ui_master_attempts==1);
        return 0;
    }
    unsigned accepted=!prompt || reply!=2,actual_pixel=is_dpi?old:accepted?target:old;
    assert(f.ui_message_calls==prompt && capability_item(0x101)==actual_pixel);
    if(is_dpi) {
        unsigned dpis[]={75,100,150,200,300,600,1200,2400,4800,9600,19200};assert(capability_item(0x1118)==(accepted?dpis[target]:master_dpi));
    }
    unsigned expected=prompt && accepted?0:present?3:0;
    assert(f.ui_nav_total==expected && f.live==(expected?4u:0u));
    if(prompt && !accepted)assert(dib_hash()==before);
    if(f.ui_action)ui_dispatch();
    assert(f.ui_nav_total==expected && default_brightness()==(!is_dpi && accepted && (tst_reset_kinds((uint16_t)old,(uint16_t)target)&(1u<<2))?0:17));
    assert(f.ui_contrast_enabled==(actual_pixel!=0) && f.ui_sharpen_enabled==(actual_pixel!=0));
    for(unsigned i=0;i<4;i++)assert(f.ui_channels_enabled[i]==(actual_pixel>=2));
    pending_count(expected?65535:0);finish_transition(present);return 0;
}
