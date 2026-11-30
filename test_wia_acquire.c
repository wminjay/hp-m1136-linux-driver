/* SPDX-License-Identifier: GPL-2.0-or-later. Actual WQ/CP/SW/AC with fake APIs. */
#define main port_fixture_main
#include "test_scanner_capture_port.c"
#undef main
#include "test_wia_acquire_fixture.c"
#define QF_SKIP_ITEM ((int32_t)0x00210009u)
int32_t wiasReadPropGuid(void *item,uint32_t id,struct wa_guid *out,struct wa_property_context *old,int32_t required) {assert(!old && required==1);return qf_guid(item,id,out);}
int32_t wiasReadMultiple(void *item,uint32_t n,const struct wa_propspec *p,struct wa_variant *v,struct wa_variant *old) {assert(!old);return qf_multiple(item,n,p,v);}
int32_t PropVariantClear(struct wa_variant *v) {return qf_clear(v);}
int32_t wiasReadPropLong(void *item,uint32_t id,int32_t *out,struct wa_property_context *old,int32_t required) {assert(!old && required==1);return qf_long(item,id,out);}
int32_t wiasWritePropLong(void *item,uint32_t id,int32_t value) {return qf_write_long(item,id,value);}
int32_t wiasReadPropStr(void *item,uint32_t id,uint16_t **out,struct wa_property_context *old,int32_t required) {assert(!old && required==1);return qf_string(item,id,out);}
void SysFreeString(uint16_t *p) {qf_free_string(p);}
static void save_output(const char *path) {
    FILE *out=fopen(path,"wb");assert(out);assert(fwrite(qf.output,1,qf.bytes,out)==qf.bytes);assert(fclose(out)==0);
}
static int output_case(const char *name,struct wq_transfer *t) {
    char format[8],mode[8];unsigned rotation;int raw=0;
    if(sscanf(name,"%7[^-]-%7[^-]-r%u",format,mode,&rotation)==3) {
        assert(!strcmp(format,"bmp") || !strcmp(format,"raw"));raw=!strcmp(format,"raw");assert(rotation<=3);qf.rotation=(int32_t)rotation;
        if(!strcmp(mode,"color") || !strcmp(mode,"bgr")) {qf.values[6]=raw?(!strcmp(mode,"bgr")?7:6):3;f.selected_pixel=2;t->depth=24;}
        else if(!strcmp(mode,"mono")) {qf.values[6]=raw?2:0;qf.threshold=100;t->depth=qf.item_depth=1;}
        else assert(!strcmp(mode,"gray"));
    } else if(!strcmp(name,"bmp-crop-rotate") || !strcmp(name,"raw-crop-rotate")) {
        raw=name[0]=='r';qf.values[2]=qf.values[3]=1;qf.values[4]=2;qf.values[5]=1;qf.rotation=1;
    } else if(!strcmp(name,"bmp-edge-75")) {
        qf.values[0]=qf.values[1]=75;qf.values[2]=636;qf.values[3]=875;qf.values[4]=qf.values[5]=1;
        f.selected_dpi=75;f.left=848;f.top=1164;f.right=850;f.bottom=1168;f.image_width=1;f.image_height=3;
    } else if(!strcmp(name,"raw-edge-150")) {
        raw=1;qf.values[2]=1274;qf.values[3]=1752;qf.values[4]=qf.values[5]=1;
        f.left=848;f.top=1168;f.right=850;f.bottom=1169;f.image_height=1;
    } else if(!strcmp(name,"bmp-axis-75x150")) {
        qf.values[0]=75;qf.values[2]=qf.values[3]=1;qf.values[4]=qf.values[5]=2;
        f.right=4;f.image_width=6;f.image_height=3;
    } else if(!strcmp(name,"raw-axis-300x200-rotate")) {
        raw=1;qf.values[0]=300;qf.values[1]=200;qf.values[2]=qf.values[3]=2;
        qf.values[4]=3;qf.values[5]=2;qf.values[6]=6;qf.rotation=1;t->depth=24;
        f.selected_dpi=300;f.selected_pixel=2;f.top=1;f.image_width=6;f.image_height=3;
    } else if(!strcmp(name,"bmp-tall-rotate") || !strcmp(name,"raw-tall-rotate")) {
        raw=name[0]=='r';qf.values[0]=qf.values[1]=600;qf.values[4]=1;qf.values[5]=6000;qf.values[6]=raw?6:3;qf.rotation=1;t->depth=24;
        f.selected_dpi=600;f.selected_pixel=2;f.right=1;f.bottom=1000;f.image_width=1;f.image_height=6000;
    } else if(!strcmp(name,"bmp-mono9") || !strcmp(name,"raw-mono9")) {
        raw=name[0]=='r';qf.values[4]=9;qf.values[6]=raw?2:0;qf.threshold=105;t->depth=qf.item_depth=1;f.right=6;f.image_width=9;
    } else if(!strcmp(name,"raw-item-depth-one")) {
        raw=1;qf.item_depth=1;qf.threshold=100;t->depth=24;
    } else if(!strcmp(name,"raw-item-depth-eight")) {
        raw=1;t->depth=1;
    } else if(!strcmp(name,"brightness"))qf.values[7]=1;
    else if(!strcmp(name,"contrast"))qf.values[8]=-1;
    else if(!strcmp(name,"tone-limits")) {qf.values[7]=-1000;qf.values[8]=1000;}
    else if(!strcmp(name,"tone-limits-reverse")) {qf.values[7]=1000;qf.values[8]=-1000;}
    else if(!strcmp(name,"tone-int32")) {qf.values[7]=INT32_MIN;qf.values[8]=INT32_MAX;}
    else if(!strcmp(name,"tone-raw-color")) {
        raw=1;qf.values[7]=-321;qf.values[8]=654;qf.values[6]=6;qf.rotation=1;t->depth=24;f.selected_pixel=2;
    } else if(!strcmp(name,"tone-bmp-mono")) {
        qf.values[7]=900;qf.values[8]=-900;qf.values[4]=9;qf.values[6]=0;qf.threshold=105;t->depth=1;f.right=6;f.image_width=9;
    } else return 0;
    if(raw)t->format=wa_format_raw;
    return 1;
}
int main(int argc,char **argv) {
    assert(argc==2 || argc==3);const char *name=argv[1];qf_fresh();f.clock=0xfffffff0u;f.selected_dpi=150;f.selected_pixel=1;f.bottom=f.right=2;
    struct wh_state h={0};h.ready=1;h.file=(void *)20;h.events[0]=(void *)30;
    struct wq_state s={0};wq_win32_configure(&s);struct wq_transfer t=qf_transfer();int32_t error=123;int flags=2;
    if(!strcmp(name,"skip-item-rescan")) {
        qf.next_hr=QF_SKIP_ITEM;
        assert(wq_acquire(&s,&h,(void *)10,flags,&t,&error)==0 && !error);
        assert(!f.calls && !f.starts && !f.live && !qf.messages && !qf.writes);
        assert(!s.work && !h.acquiring && !h.blocked && !qf.callback_refs && !qf.stream_refs && !qf.string_count);
        qf_fresh();t=qf_transfer();error=123;
        assert(wq_acquire(&s,&h,(void *)10,flags,&t,&error)==0 && !error);
        assert(f.starts==1 && f.releases==1 && !s.work && !f.live && !f.opens && !f.closes);
        assert(qf.last_percent==100 && qf.bytes==(uint32_t)t.item_size && !h.acquiring && !h.blocked);
        if(argc==3)save_output(argv[2]);
        printf("%s WIA stream acquisition passed; synthetic API only\n",name);return 0;
    }
    if(!strcmp(name,"cancel-active-rescan")) {
        /* Hold elapsed time below the heartbeat interval. The second callback
           must be triggered by START settling, before any full image frame. */
        f.freeze_clock=1;qf.cancel_at=2;
        assert(wq_acquire(&s,&h,(void *)10,flags,&t,&error)==1 && !error);
        assert(f.starts==1 && f.protocol_cancels==1 && f.releases==1 && !f.cancels);
        assert(f.cancel_at_offset>=f.start_ack_end && f.cancel_at_offset<f.image_end);
        assert(qf.messages==2 && !qf.writes && !qf.bytes && !s.work && !h.acquiring && !h.blocked && !f.live);
        qf_fresh();t=qf_transfer();error=123;
        assert(wq_acquire(&s,&h,(void *)10,flags,&t,&error)==0 && !error);
        assert(f.starts==2 && f.protocol_cancels==1 && f.releases==2 && !s.work && !f.live && !f.opens && !f.closes);
        assert(qf.last_percent==100 && qf.bytes==(uint32_t)t.item_size && !h.acquiring && !h.blocked);
        if(argc==3)save_output(argv[2]);
        printf("%s WIA stream acquisition passed; synthetic API only\n",name);return 0;
    }
    int success=output_case(name,&t) || !strcmp(name,"gray") || !strcmp(name,"color") || !strcmp(name,"mono") || !strcmp(name,"crop") || !strcmp(name,"depth");
    if(!strcmp(name,"color")) {qf.values[6]=3;t.depth=24;f.selected_pixel=2;}
    else if(!strcmp(name,"mono")) {qf.values[6]=0;t.depth=1;qf.threshold=100;}
    else if(!strcmp(name,"crop")) {qf.values[2]=1;qf.values[4]=2;}
    else if(!strcmp(name,"rotation"))qf.rotation=4;
    else if(!strcmp(name,"negative-rotation"))qf.rotation=-1;
    else if(!strcmp(name,"compression"))t.compression=5;
    else if(!strcmp(name,"raw-color-type")) {t.format=wa_format_raw;qf.values[6]=3;}
    else if(!strcmp(name,"raw-item-depth-invalid")) {t.format=wa_format_raw;qf.item_depth=24;}
    else if(!strcmp(name,"raw-item-depth-error")) {t.format=wa_format_raw;qf.depth_hr=QF_FAIL;}
    else if(!strcmp(name,"raw-item-depth-unavailable")) {t.format=wa_format_raw;qf.depth_hr=1;}
    else if(!strcmp(name,"bmp-raw-type"))qf.values[6]=6;
    else if(!strcmp(name,"threshold")) {qf.values[6]=0;qf.threshold=256;}
    else if(!strcmp(name,"resolution"))qf.values[1]=123;
    else if(!strcmp(name,"invalid-roi"))qf.values[2]=-1;
    else if(!strcmp(name,"format"))t.format=wa_category_flatbed;
    else if(!strcmp(name,"feeder"))qf.category=wa_category_feeder;
    else if(!strcmp(name,"bad-variant"))qf.variant_type=8;
    else if(!strcmp(name,"brightness-variant")) {qf.variant_type=8;qf.variant_index=7;}
    else if(!strcmp(name,"contrast-variant")) {qf.variant_type=8;qf.variant_index=8;}
    else if(!strcmp(name,"read-false"))qf.read_hr=1;
    else if(!strcmp(name,"next-false"))qf.next_hr=1;
    else if(!strcmp(name,"next-fail"))qf.next_hr=QF_FAIL;
    else if(!strcmp(name,"next-unknown"))qf.next_hr=2;
    else if(!strcmp(name,"query-fail"))qf.query_hr=QF_FAIL;
    else if(!strcmp(name,"query-unknown"))qf.query_hr=2;
    else if(!strcmp(name,"clear-fail"))qf.clear_fail=3;
    else if(!strcmp(name,"dirty-query")) {qf.query_hr=QF_FAIL;qf.dirty_query=1;}
    else if(!strcmp(name,"dirty-query-unknown")) {qf.query_hr=2;qf.dirty_query=1;}
    else if(!strcmp(name,"dirty-stream")) {qf.next_hr=QF_FAIL;qf.dirty_stream=1;}
    else if(!strcmp(name,"dirty-skip")) {qf.next_hr=QF_SKIP_ITEM;qf.dirty_stream=1;}
    else if(!strcmp(name,"cancel"))qf.cancel_at=1;
    else if(!strcmp(name,"abort-racing-cancel") || !strcmp(name,"abort-racing-callback-failure")) {
        f.scenario=DEVICE_ABORT;f.freeze_clock=f.advance_clock_on_end=1;qf.cancel_at=3;
        if(!strcmp(name,"abort-racing-callback-failure"))qf.message_hr=QF_FAIL;
    }
    else if(!strcmp(name,"cancel-after-scan-end")) {f.freeze_clock=f.advance_clock_on_end=1;qf.cancel_at=4;}
    else if(!strcmp(name,"cancel-reply-pending")) {f.scenario=CANCEL_REPLY_PENDING;f.freeze_clock=1;qf.cancel_at=2;}
    else if(!strcmp(name,"callback-fail")) {qf.cancel_at=1;qf.message_hr=QF_FAIL;}
    else if(!strcmp(name,"callback-unknown")) {qf.cancel_at=1;qf.message_hr=2;}
    else if(!strcmp(name,"cancel-output"))qf.cancel_on_write=1;
    else if(!strcmp(name,"output-callback-fail")) {qf.cancel_on_write=1;qf.message_hr=QF_FAIL;}
    else if(!strcmp(name,"short-write"))qf.short_at=2;
    else if(!strcmp(name,"write-fail"))qf.write_fail_at=2;
    else if(!strcmp(name,"pending"))f.scenario=PENDING_FOREVER;
    else if(!strcmp(name,"missing-row"))f.scenario=MISSING_ROW;
    else if(!strcmp(name,"crop-short-cover")) {
        qf.values[0]=qf.values[1]=75;qf.values[2]=qf.values[3]=2;qf.values[4]=qf.values[5]=1;
        f.selected_dpi=75;f.right=f.bottom=4;f.image_width=2;
    }
    else if(!strcmp(name,"axis-short-cover")) {
        qf.values[0]=75;qf.values[2]=qf.values[3]=1;qf.values[4]=qf.values[5]=2;
        f.right=4;f.image_width=5;f.image_height=3;
    }
    else if(!strcmp(name,"depth"))t.depth=24;
    else if(!strcmp(name,"busy"))f.reservation_refs=1;
    else if(!strcmp(name,"upload"))flags=4;
    else if(!strcmp(name,"uninitialized"))h.ready=0;
    else if(!strncmp(name,"alloc-",6))f.fail_alloc=(unsigned)(name[6]-'0');
    else if(!strncmp(name,"free-",5))f.fail_free=(unsigned)(name[5]-'0');
    else if(!strncmp(name,"service-",8))qf.fail_at=(unsigned)(name[8]-'0');
    else assert(success || !strcmp(name,"invalid"));
    int32_t hr;
    if(!strcmp(name,"busy")) {
        assert(wq_acquire(&s,&h,(void *)10,2,&t,&error)==(int32_t)0x80210006u);
        assert(!s.blocked && !s.work && !h.acquiring && !qf.stream_refs && !qf.callback_refs && !qf.writes);
        assert(!f.calls && f.reservation_refs==1);
        f.reservation_refs=0;
        assert(wq_acquire(&s,&h,(void *)10,2,&t,&error)==0 && qf.bytes && f.starts==1 && f.releases==1);
        assert(!f.reservation_refs && !f.live);
    }
    else if(!strcmp(name,"invalid")) {hr=wq_acquire(&s,&h,NULL,2,&t,&error);assert(hr==WA_INVALIDARG && error==123 && !qf.calls && !f.alloc_attempts);}
    else {
        hr=wq_acquire(&s,&h,(void *)10,flags,&t,&error);
        int retained=s.blocked!=0;
        if(retained) {assert(hr==WA_UNEXPECTED && s.work && h.blocked);unsigned calls=f.calls,free_attempts=f.free_attempts;assert(wq_close(&s)==1 && wq_acquire(&s,&h,(void *)10,2,&t,&error)==WA_UNEXPECTED && calls==f.calls && free_attempts==f.free_attempts);}
        else {
            assert(!s.work && !h.acquiring && !qf.string_count && !qf.callback_refs && !qf.stream_refs && !f.live);
            if(success) {
                int raw=!memcmp(&t.format,&wa_format_raw,16),color=qf.values[6]==3 || qf.values[6]==6 || qf.values[6]==7;
                assert(hr==0 && !error && !memcmp(qf.output,raw?"WRAW":"BM",raw?4:2) && qf.last_percent==100 && t.width==qf.values[qf.rotation&1?5:4] && t.lines==qf.values[qf.rotation&1?4:5] && f.starts==1 && f.releases==1);
                assert(t.xres==qf.values[qf.rotation&1?1:0] && t.yres==qf.values[qf.rotation&1?0:1]);
                assert(t.depth==(color?24:raw?qf.item_depth:qf.values[6]==2?8:1) && qf.bytes==(uint32_t)t.item_size && t.image_size==t.row_bytes*t.lines && t.header_size+t.image_size==t.item_size && !t.compression);
                if(raw && !color)assert(!qf.depth_written);
                if(argc==3)save_output(argv[2]);
            } else assert(hr!=0);
        }
        if(!strcmp(name,"cancel") || !strcmp(name,"callback-fail"))assert(!f.starts && !f.calls && !qf.bytes && hr==(!strcmp(name,"cancel")?1:QF_FAIL));
        if(!strcmp(name,"next-false") || !strcmp(name,"next-fail"))
            assert(!retained && !f.calls && !qf.messages && !qf.writes && hr==qf.next_hr);
        if(!strcmp(name,"next-unknown") || !strcmp(name,"query-unknown") || !strcmp(name,"callback-unknown"))
            assert(!retained && !f.calls && !qf.writes && hr==WA_UNEXPECTED);
        if(!strcmp(name,"dirty-skip"))
            assert(retained && !f.calls && !qf.writes && !qf.callback_refs && qf.stream_refs==1);
        if(!strcmp(name,"dirty-query-unknown"))
            assert(retained && !f.calls && !qf.writes && qf.callback_refs==1 && !qf.stream_refs);
        if(f.advance_clock_on_end) {
            assert(qf.messages==qf.cancel_at && f.starts==1 && f.releases==1 && !f.protocol_cancels && !qf.writes && !retained);
            assert(hr==(f.scenario==DEVICE_ABORT?(int32_t)0x80210001u:1));
        }
        if(f.scenario==CANCEL_REPLY_PENDING)
            assert(retained && f.protocol_cancels==1 && f.cancels==1 && !f.releases && !qf.writes && !qf.stream_refs && !qf.callback_refs);
        if(qf.cancel_on_write)assert(hr==(qf.message_hr?qf.message_hr:1) && f.starts==1 && f.releases==1 && !f.protocol_cancels && qf.writes==1 && qf.bytes);
        if(!strcmp(name,"short-write"))assert(hr==(int32_t)0x8003001du && qf.writes==2);
        if(!strcmp(name,"write-fail"))assert(hr==QF_FAIL && qf.writes==2);
        if(!strcmp(name,"rotation") || !strcmp(name,"negative-rotation") || !strcmp(name,"threshold"))assert(hr==WA_INVALIDARG && !f.calls && !qf.writes);
        if(!strcmp(name,"compression") || !strcmp(name,"format"))assert(hr==(int32_t)0x80004001u && error==123 && !qf.calls && !f.alloc_attempts);
        if(!strcmp(name,"raw-color-type") || !strcmp(name,"bmp-raw-type"))assert(hr==(int32_t)0x80004001u && !f.calls && !qf.writes);
        if(!strncmp(name,"raw-item-depth-",15) && !success)
            assert(hr==(qf.depth_hr==QF_FAIL?QF_FAIL:WA_INVALIDARG) && !retained && !f.calls && !qf.writes && !qf.depth_written);
        if(!strcmp(name,"brightness-variant") || !strcmp(name,"contrast-variant"))assert(hr==WA_INVALIDARG && !f.calls && !qf.writes && qf.clears==9);
        if(!strcmp(name,"pending") || !strcmp(name,"missing-row"))assert(retained && h.acquiring && !qf.callback_refs && !qf.stream_refs && !qf.string_count);
        if(!strcmp(name,"crop-short-cover") || !strcmp(name,"axis-short-cover"))
            assert(hr==(int32_t)0x80210001u && f.releases==1 && !qf.writes && !retained);
    }
    assert(!f.opens && !f.closes);printf("%s WIA stream acquisition passed; synthetic API only\n",name);return 0;
}
