/* SPDX-License-Identifier: GPL-2.0-or-later. No filesystem or device effects. */
#include "test_wia_item_actions_fixture.c"
#include <stdio.h>
int main(int argc,char **argv) {
    assert(argc==2);const char *name=argv[1];mx_fresh();struct wm_state s=mx_state();mx.state=&s;int32_t error=99,hr;
    int writing=!strncmp(name,"write-",6);const char *mode=name+(writing?6:7);assert(writing || !strncmp(name,"delete-",7));
    if(!strcmp(mode,"get-fail"))mx.get_hr=MX_BAD;
    else if(!strcmp(mode,"context-fail"))mx.context_hr=MX_BAD;
    else if(!strcmp(mode,"false"))mx.context_hr=1;
    else if(!strcmp(mode,"dirty")) {mx.get_hr=MX_BAD;mx.dirty_get=1;}
    else if(!strcmp(mode,"null-item"))mx.null_item=1;
    else if(!strcmp(mode,"null-context"))mx.null_context=1;
    else if(!strcmp(mode,"release-fail"))mx.release_fail=1;
    else if(!strcmp(mode,"reentry"))mx.reentry=1;
    else if(!strcmp(mode,"guid-fail"))mx.guid_hr=MX_BAD;
    else if(!strcmp(mode,"nonfile"))mx.category=wa_category_flatbed;
    else if(!strcmp(mode,"file-fail"))mx.delete_result=0;
    else if(!strcmp(mode,"notify-fail"))mx.notify_hr=MX_BAD;
    else if(!strcmp(mode,"null-name"))mx.private.filename=NULL;
    else assert(!strcmp(mode,"ok") || !strcmp(mode,"invalid"));
    if(!strcmp(mode,"invalid")) {
        assert(wm_write(NULL,(void *)10,0,(void *)20,&error)==WA_INVALIDARG && wm_delete(NULL,(void *)10,0,&error)==WA_INVALIDARG);
        assert(wm_write(&s,NULL,0,(void *)20,&error)==WA_INVALIDARG && wm_write(&s,(void *)10,0,NULL,&error)==WA_INVALIDARG && wm_write(&s,(void *)10,0,(void *)20,NULL)==WA_INVALIDARG);
        assert(wm_delete(&s,NULL,0,&error)==WA_INVALIDARG && wm_delete(&s,(void *)10,0,NULL)==WA_INVALIDARG && !mx.used && error==99);
    } else {
        hr=writing?wm_write(&s,(void *)10,-1,(void *)20,&error):wm_delete(&s,(void *)10,-1,&error);assert(error==99);
        if(s.blocked) {
            assert(hr==WA_UNEXPECTED && mx.refs==1 && s.held);unsigned calls=mx.used;
            assert(wm_close(&s)==1 && wm_write(&s,(void *)10,0,(void *)20,&error)==WA_UNEXPECTED && wm_delete(&s,(void *)10,0,&error)==WA_UNEXPECTED && mx.used==calls);
            assert(mx.releases==(!strcmp(mode,"release-fail")?1u:0u));
        } else {
            assert(!mx.refs && !s.held && !s.busy && wm_close(&s)==0);
            if(writing) {
                int bad=!strcmp(mode,"get-fail") || !strcmp(mode,"context-fail"),null=!strcmp(mode,"null-item") || !strcmp(mode,"null-context");
                assert(hr==(bad?MX_BAD:null?WA_UNEXPECTED:!strcmp(mode,"false")?1:0));assert(mx.private.initialized==(bad || null?123:0));assert(!mx.deletes && !mx.notices);
                if(!bad && !null)assert(!strcmp(mx.trace,"ICR"));
            } else {
                assert(hr==(!strcmp(mode,"guid-fail")?MX_BAD:!strcmp(mode,"false")?1:0));
                unsigned deleted=strcmp(mode,"get-fail") && strcmp(mode,"context-fail") && strcmp(mode,"null-item") && strcmp(mode,"null-context") && strcmp(mode,"guid-fail") && strcmp(mode,"nonfile");
                assert(mx.deletes==deleted && mx.notices==(!strcmp(mode,"guid-fail")?0u:1u) && mx.private.initialized==123);
                if(!strcmp(mode,"nonfile"))assert(!strcmp(mx.trace,"GN"));
                if(!strcmp(mode,"ok"))assert(!strcmp(mx.trace,"GICDRN"));
            }
            assert(mx.private.reserved==0xaabbccdd && !memcmp(&mx.private.category,&wa_category_file,16));
        }
    }
    printf("%s WIA item action passed; synthetic services only\n",name);return 0;
}
