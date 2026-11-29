/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic COM/services/streams. */
#include "image_filter_com.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define FAIL ((int32_t)0x80004005u)
struct object {struct ifc_unknown iface;unsigned refs;};
struct memory {struct imf_stream iface;unsigned refs,id;uint64_t position,size;unsigned char data[4096];};
static struct {
    unsigned allocations,frees,allocate_fail,free_fail,streams,nexts,messages,filters,reads,finds;
    unsigned read_fail,read_block,find_fail,find_dirty,new_fail,new_dirty,next_dirty,filter_block,reentrant;
    int32_t next_hr,message_hr,filter_hr,category_hr;unsigned bypass,root_category,raw;
    unsigned proxy[14];uint32_t ids[32];unsigned id_count;unsigned strings,free_strings,applies;
    uint64_t notified,process_bytes;struct imf_request request;struct ifc_guid format;unsigned integration;
    struct ifc_filter *filter;struct ifc_callback *callback;struct memory app,cache;
    void *allocations_list[8];
} f;
static struct object root,item;
static struct {struct ifc_callback iface;unsigned refs;} app_callback;
static uint32_t obj_add(void *self) {return ++((struct object *)self)->refs;}
static uint32_t obj_release(void *self) {struct object *o=self;assert(o->refs);return --o->refs;}
static int32_t obj_query(void *self,const struct ifc_guid *iid,void **out) {(void)self;(void)iid;*out=NULL;return IFC_NOINTERFACE;}
static const struct ifc_unknown_vtable object_vt={obj_query,obj_add,obj_release};
static uint32_t mem_add(struct imf_stream *self) {return ++((struct memory *)self)->refs;}
static uint32_t mem_release(struct imf_stream *self) {struct memory *m=(void *)self;assert(m->refs);return --m->refs;}
static int32_t mem_query(struct imf_stream *self,const void *iid,void **out) {(void)iid;*out=self;mem_add(self);return 0;}
static int32_t mem_read(struct imf_stream *self,void *data,uint32_t n,uint32_t *done) {
    struct memory *m=(void *)self;f.proxy[3]++;assert(m->refs);uint64_t available=m->position<m->size?m->size-m->position:0;
    if(n>available)n=(uint32_t)available;
    memcpy(data,m->data+m->position,n);m->position+=n;if(done)*done=n;return n?0:1;
}
static int32_t mem_write(struct imf_stream *self,const void *data,uint32_t n,uint32_t *done) {
    struct memory *m=(void *)self;assert(m->refs && m->position+n<=sizeof(m->data));f.proxy[4]++;
    memcpy(m->data+m->position,data,n);m->position+=n;if(m->size<m->position)m->size=m->position;if(done)*done=n;return 0;
}
static int32_t mem_seek(struct imf_stream *self,int64_t move,uint32_t origin,uint64_t *out) {
    struct memory *m=(void *)self;assert(m->refs && origin<=2);f.proxy[5]++;
    int64_t base=origin==0?0:origin==1?(int64_t)m->position:(int64_t)m->size;if(move< -base)return FAIL;
    m->position=(uint64_t)(base+move);if(out)*out=m->position;return 0;
}
static int32_t mem_size(struct imf_stream *self,uint64_t n) {struct memory *m=(void *)self;f.proxy[6]++;assert(n<=4096);m->size=n;return 0;}
static int32_t mem_copy(struct imf_stream *self,struct imf_stream *to,uint64_t n,uint64_t *read,uint64_t *written) {
    (void)self;assert(to==&f.app.iface && n==123);f.proxy[7]++;*read=12;*written=11;return 7;
}
static int32_t mem_commit(struct imf_stream *self,uint32_t flags) {(void)self;assert(flags==17);f.proxy[8]++;return 8;}
static int32_t mem_revert(struct imf_stream *self) {(void)self;f.proxy[9]++;return 9;}
static int32_t mem_lock(struct imf_stream *self,uint64_t a,uint64_t b,uint32_t c) {(void)self;assert(a==1 && b==2 && c==3);f.proxy[10]++;return 10;}
static int32_t mem_unlock(struct imf_stream *self,uint64_t a,uint64_t b,uint32_t c) {(void)self;assert(a==4 && b==5 && c==6);f.proxy[11]++;return 11;}
static int32_t mem_stat(struct imf_stream *self,void *out,uint32_t flags) {(void)self;assert(flags==1);*(uint32_t *)out=123;f.proxy[12]++;return 12;}
static int32_t mem_clone(struct imf_stream *self,struct imf_stream **out) {f.proxy[13]++;*out=self;mem_add(self);return 0;}
static const struct imf_stream_vtable mem_vt={mem_query,mem_add,mem_release,mem_read,mem_write,mem_seek,mem_size,mem_copy,mem_commit,mem_revert,mem_lock,mem_unlock,mem_stat,mem_clone};
static void *allocate(void *context,uint32_t n) {
    assert(context==&f);f.allocations++;if(f.allocations==f.allocate_fail)return NULL;
    void *p=calloc(1,n);assert(p && f.allocations<=8);f.allocations_list[f.allocations-1]=p;return p;
}
static int deallocate(void *context,void *p) {
    assert(context==&f && p);f.frees++;if(f.free_fail)return 1;
    for(unsigned i=0;i<8;i++)if(f.allocations_list[i]==p)f.allocations_list[i]=NULL;
    free(p);return 0;
}
static int32_t new_stream(void *context,struct imf_stream **out) {
    assert(context==&f && !*out);f.streams++;
    if(!f.new_fail || f.new_dirty) {assert(!f.cache.refs);f.cache=(struct memory){{&mem_vt},1,1,0,0,{0}};*out=&f.cache.iface;}
    return f.new_fail?FAIL:0;
}
static int32_t category(void *context,void *o,struct ifc_guid *out) {
    assert(context==&f && o==&root);*out=f.root_category==1?ifc_category_file:f.root_category==2?ifc_category_folder:f.root_category==3?ifc_category_root:(struct ifc_guid){123,0,0,{0}};
    return f.category_hr;
}
static const uint16_t text[]={97,0};
static int32_t find(void *context,void *o,const uint16_t *full,void **out) {
    assert(context==&f && o==&root && full==text && !*out);f.finds++;
    if(!f.find_fail || f.find_dirty) {obj_add(&item);*out=&item;}
    return f.find_fail?FAIL:0;
}
static int32_t read_begin(struct ifc_hold *hold,void *o,uint32_t id) {
    assert(o==&item);f.reads++;assert(f.id_count<32);f.ids[f.id_count++]=id;
    if(f.reads==f.read_block)hold->blocked=1;
    return f.reads==f.read_fail?FAIL:0;
}
static int32_t read_long(void *context,struct ifc_hold *hold,void *o,uint32_t id,int32_t *out) {
    assert(context==&f);int32_t hr=read_begin(hold,o,id);if(hr<0)return hr;
    switch(id) {
    case 0x1817:case 0x1818:*out=1;break;
    case 0x1815:case 0x1816:*out=100;break;
    case 0x1805:*out=12;break;case 0x1806:*out=24;break;
    case 0x1807:*out=5;break;case 0x1808:*out=6;break;case 0x1008:*out=24;break;
    case 0x180a:*out=-321;break;case 0x180b:*out=654;break;case 0x180d:*out=f.integration?0:2;break;
    case 0x1812:*out=f.integration?0:3;break;case 0x1813:*out=f.integration?0:4;break;default:assert(0);
    }
    return 0;
}
static int32_t read_guid(void *context,struct ifc_hold *hold,void *o,uint32_t id,struct ifc_guid *out) {
    assert(context==&f && (id==0x101d || id==0x100a));int32_t hr=read_begin(hold,o,id);if(hr<0)return hr;
    *out=id==0x101d?(f.bypass==1?ifc_category_file:f.bypass==2?ifc_category_folder:f.bypass==3?ifc_category_root:(struct ifc_guid){123,0,0,{0}}):(f.raw?ifc_format_raw:(struct ifc_guid){456,0,0,{0}});return 0;
}
static int32_t read_string(void *context,struct ifc_hold *hold,void *o,uint32_t id,uint16_t **out) {
    assert(context==&f && !*out && (id==0x1002 || id==0x1003));int32_t hr=read_begin(hold,o,id);if(hr<0)return hr;
    *out=malloc(sizeof(text));assert(*out);memcpy(*out,text,sizeof(text));f.strings++;return 0;
}
static void free_string(void *context,uint16_t *s) {assert(context==&f && s);f.free_strings++;free(s);}
static int32_t apply(void *context,void *storage) {assert(context==&f && storage==&item);f.applies++;return 19;}
static int32_t process(void *context,struct ifc_job *job,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *input,struct imf_stream *output) {
    assert(context==&f && input==&f.cache.iface && output==&f.app.iface && !job->written);
    f.filters++;f.request=*r;f.format=*format;
#if defined(IMF_COM_REAL_ENGINE)
    if(f.integration) {int32_t hr=integration_process(job,r,input,output);f.process_bytes=job->written;return hr;}
#endif
    job->written=f.process_bytes=37;
    if(f.reentrant) {struct ifc_params p={1,0,0,0};assert(f.callback->vt->message(f.callback,0,&p)==IMF_UNEXPECTED);assert(f.filter->vt->set_callback(f.filter,NULL)==IMF_UNEXPECTED);}
    if(f.filter_block) {job->blocked=1;input->vt->add_ref(input);output->vt->add_ref(output);job->engine.input=input;job->engine.output=output;}
    return f.filter_hr;
}
static int32_t app_message(void *self,int32_t flags,struct ifc_params *p) {
    assert(self==&app_callback && flags==17 && p);f.messages++;f.notified=p->transferred;return f.message_hr;
}
static int32_t app_next(void *self,int32_t flags,const uint16_t *name,const uint16_t *full,struct imf_stream **out) {
    assert(self==&app_callback && (flags==0 || flags==23) && name && full && !*out);f.nexts++;
    if(!f.next_hr || f.next_dirty) {mem_add(&f.app.iface);*out=&f.app.iface;}return f.next_hr;
}
static const struct ifc_callback_vtable app_vt={{obj_query,obj_add,obj_release},app_message,app_next};
static struct ifc_services services;
static struct ifc_factory factory;
static void setup(void) {
    root=(struct object){{&object_vt},1};item=root;app_callback.iface.vt=&app_vt;app_callback.refs=1;
    f.app=(struct memory){{&mem_vt},1,0,0,0,{0}};
    services=(struct ifc_services){&f,4096,allocate,deallocate,new_stream,category,find,read_long,read_guid,read_string,free_string,apply,process,NULL,0};
    ifc_factory_initialize(&factory,&services);assert(ifc_can_unload()==0);
    struct ifc_factory *owned=NULL;assert(ifc_get_class_object(&factory,&ifc_clsid,&ifc_iid_factory,(void **)&owned)==0 && owned==&factory && ifc_can_unload()==1);
    assert(owned->vt->create(owned,NULL,&ifc_iid_filter,(void **)&f.filter)==0);
    assert(owned->vt->unknown.release(owned)==1);
    assert(f.filter->vt->unknown.query(f.filter,&ifc_iid_callback,(void **)&f.callback)==0 && (void *)f.callback!=(void *)f.filter);
}
static void initialize_filter(void) {assert(f.filter->vt->initialize(f.filter,&root,&app_callback.iface)==0);assert(root.refs==2 && app_callback.refs==2);}
static struct imf_stream *get_stream(void) {
    struct imf_stream *stream=NULL;assert(f.callback->vt->next(f.callback,23,text,text,&stream)==0 && stream);return stream;
}
static int32_t notify(int32_t msg) {struct ifc_params p={msg,50,999,0};int32_t hr=f.callback->vt->message(f.callback,17,&p);assert(p.transferred==f.notified);return hr;}
static void finish(int blocked) {
    assert(f.callback->vt->unknown.release(f.callback)==1);assert(f.filter->vt->unknown.release(f.filter)==0);
    if(blocked)assert(ifc_can_unload()==1);
    else {assert(ifc_can_unload()==0 && root.refs==1 && item.refs==1 && app_callback.refs==1 && f.app.refs==1 && !f.cache.refs && f.strings==f.free_strings);for(unsigned i=0;i<8;i++)assert(!f.allocations_list[i]);}
}
int main(int argc,char **argv) {
    assert(argc==2);const char *name=argv[1];setup();int blocked=0;f.integration=!strcmp(name,"engine");
    if(!strcmp(name,"factory")) {
        void *p=(void *)1;assert(ifc_get_class_object(&factory,&ifc_iid_unknown,&ifc_iid_factory,&p)==IFC_NOCLASS && !p);
        assert(factory.vt->create(&factory,&root,&ifc_iid_filter,&p)==IFC_NOAGGREGATION && !p);
        assert(factory.vt->create(&factory,NULL,&ifc_iid_stream,&p)==IFC_NOINTERFACE && !p);
        assert(factory.vt->lock(&factory,1)==0 && factory.vt->lock(&factory,0)==0);
        assert(factory.vt->unknown.add_ref(&factory)==2 && factory.vt->unknown.release(&factory)==1);
        assert(f.callback->vt->unknown.query(f.callback,&ifc_iid_unknown,&p)==0 && p==f.filter);assert(f.filter->vt->unknown.release(p)==2);
    } else if(!strncmp(name,"init-category-",14)) {
        initialize_filter();f.root_category=(unsigned)(name[14]-'0');assert(f.filter->vt->initialize(f.filter,&root,&app_callback.iface)==IFC_NOTIMPL && root.refs==2 && app_callback.refs==2);
    } else if(!strcmp(name,"callback")) {
        assert(f.callback->vt->message(f.callback,0,NULL)==IMF_UNEXPECTED);
        assert(f.filter->vt->set_callback(f.filter,&app_callback.iface)==0 && app_callback.refs==2);
        assert(f.callback->vt->message(f.callback,0,NULL)==IMF_INVALIDARG);
        assert(f.filter->vt->set_callback(f.filter,NULL)==0 && app_callback.refs==1);
    } else if(!strcmp(name,"apply")) {
        assert(f.filter->vt->apply(f.filter,NULL)==IMF_INVALIDARG && !f.applies);
        assert(f.filter->vt->apply(f.filter,&item)==19 && f.applies==1);
    } else if(!strncmp(name,"preview",7)) {
        initialize_filter();f.cache=(struct memory){{&mem_vt},1,1,0,0,{0}};
        struct ifc_rect extent={10,20,30,40};
        if(!strncmp(name,"preview-read-fail-",18)) {f.read_fail=(unsigned)strtoul(name+18,NULL,10);assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==FAIL && f.reads==f.read_fail && !f.filters);}
        else if(!strcmp(name,"preview-invalid")) {extent.right=0;assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==IMF_INVALIDARG && !f.reads);}
        else if(!strcmp(name,"preview-category")) {f.bypass=3;assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==IMF_INVALIDARG && f.reads==1);}
        else if(!strcmp(name,"preview-limits")) {extent.right=200;assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==IMF_INVALIDARG && f.reads==5);}
        else if(!strcmp(name,"preview-cancel") || !strcmp(name,"preview-skip")) {
            f.next_hr=!strcmp(name,"preview-cancel")?1:IFC_SKIP_ITEM;
            assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==f.next_hr);
            assert(f.nexts==1 && !f.filters && !f.app.size && f.app.refs==1 && f.strings==f.free_strings);
        }
        else {
            f.raw=!strcmp(name,"preview-raw");f.reentrant=1;
            assert(f.filter->vt->preview(f.filter,9,&item,extent,&f.cache.iface)==0 && f.filters==1 && f.nexts==1);
            assert(f.request.left==2 && f.request.top==4 && f.request.width==5 && f.request.height==6 && f.request.max_output_bytes==4096 && f.strings==2 && f.free_strings==2);
            assert(!memcmp(&f.format,f.raw?&ifc_format_raw:&(struct ifc_guid){456,0,0,{0}},16));
        }
        mem_release(&f.cache.iface);
    } else if(!strcmp(name,"terminal-resume")) {
        initialize_filter();
        struct imf_stream *stream=get_stream();uint32_t done=0;
        assert(stream->vt->write(stream,"incomplete",10,&done)==0 && done==10);
        f.message_hr=1;assert(notify(1)==1);f.message_hr=0;
        assert(notify(3)==0 && !f.filters && !f.notified && !f.cache.refs && f.app.refs==1);
        assert(stream->vt->write(stream,"x",1,&done)==IMF_UNEXPECTED);stream->vt->release(stream);
        stream=get_stream();assert(stream->vt->write(stream,"abc",3,&done)==0 && done==3);
        assert(notify(2)==0 && f.filters==1 && f.notified==37);
        assert(notify(3)==0 && f.filters==1);stream->vt->release(stream);
    } else {
        initialize_filter();
        if(!strncmp(name,"read-fail-",10))f.read_fail=(unsigned)strtoul(name+10,NULL,10);
        if(!strcmp(name,"read-block"))f.read_block=1;
        if(!strcmp(name,"find-fail") || !strcmp(name,"find-dirty")) {f.find_fail=1;f.find_dirty=!strcmp(name,"find-dirty");}
        if(!strcmp(name,"cache-fail") || !strcmp(name,"cache-dirty")) {f.new_fail=1;f.new_dirty=!strcmp(name,"cache-dirty");}
        if(!strcmp(name,"allocate-fail"))f.allocate_fail=f.allocations+1;
        if(!strncmp(name,"bypass-",7))f.bypass=(unsigned)(name[7]-'0');
        if(!strcmp(name,"stop-false") || !strcmp(name,"stop-more") || !strcmp(name,"next-dirty")) {f.next_hr=!strcmp(name,"stop-more")?0x210009:1;f.next_dirty=!strcmp(name,"next-dirty");}
        if(f.read_fail||f.read_block||f.find_fail||f.new_fail||f.allocate_fail||f.next_hr) {
            struct imf_stream *stream=(void *)1;int32_t hr=f.callback->vt->next(f.callback,23,text,text,&stream);
            blocked=f.read_block||f.find_dirty||f.new_dirty||f.next_dirty;assert(!stream);
            if(blocked)assert(hr==IMF_UNEXPECTED);else if(f.next_hr)assert(hr==f.next_hr);else assert(hr<0);
            if(f.read_fail)assert(f.reads==f.read_fail);
        } else {
            struct imf_stream *stream=get_stream();
            if(f.bypass==1 || f.bypass==2) {assert(stream==&f.app.iface && f.reads==2 && !f.streams);assert(notify(2)==0 && !f.filters);}
            else {
                assert(stream!=&f.app.iface && f.reads==10 && f.cache.refs==1 && f.app.refs==2);
                uint32_t done=0;assert(stream->vt->write(stream,"abc",3,&done)==0 && done==3 && !f.app.size && f.cache.size==3);
                assert(notify(1)==0 && !f.notified && !f.filters);
                if(!strcmp(name,"replace")) {stream->vt->release(stream);stream=get_stream();assert(!f.filters && f.nexts==2);}
                if(!strcmp(name,"replace-invalid")) {struct imf_stream *absent=(void *)1;assert(f.callback->vt->next(f.callback,23,NULL,text,&absent)==IMF_INVALIDARG && !absent);assert(notify(2)==0 && !f.filters);stream->vt->release(stream);finish(0);goto end;}
                if(!strcmp(name,"proxy")) {
                    void *p=NULL;assert(stream->vt->query(stream,&ifc_iid_unknown,&p)==0 && p==stream);assert(stream->vt->release(p)==2);
                    assert(stream->vt->query(stream,&ifc_iid_filter,&p)==IFC_NOINTERFACE && !p);
                    uint64_t pos,a,b;unsigned char buf[4]={0};uint32_t stat=0;struct imf_stream *clone=NULL;
                    assert(stream->vt->seek(stream,0,0,&pos)==0 && !pos);
                    assert(stream->vt->read(stream,buf,3,&done)==0 && done==3 && !memcmp(buf,"abc",3));
                    assert(stream->vt->set_size(stream,12)==0 && stream->vt->set_size(stream,4097)==IMF_NOMEM);
                    assert(stream->vt->seek(stream,4096,0,NULL)==0 && stream->vt->write(stream,"x",1,&done)==IMF_NOMEM && !done);
                    assert(stream->vt->copy_to(stream,&f.app.iface,123,&a,&b)==7 && a==12 && b==11);
                    assert(stream->vt->commit(stream,17)==8 && stream->vt->revert(stream)==9);
                    assert(stream->vt->lock_region(stream,1,2,3)==10 && stream->vt->unlock_region(stream,4,5,6)==11);
                    assert(stream->vt->stat(stream,&stat,1)==12 && stat==123);
                    assert(stream->vt->clone(stream,&clone)==0 && clone==&f.cache.iface && clone!=stream);clone->vt->release(clone);
                }
                if(!strcmp(name,"cancel") || !strcmp(name,"reset-cancel")) {f.message_hr=1;assert(notify(1)==1);f.message_hr=0;}
                if(!strcmp(name,"reset-cancel"))assert(f.filter->vt->initialize(f.filter,NULL,NULL)==IMF_INVALIDARG);
                if(!strcmp(name,"processing-fail")) {f.filter_hr=FAIL;f.message_hr=(int32_t)0x80070005u;}
                if(!strcmp(name,"callback-fail"))f.message_hr=FAIL;
                if(!strcmp(name,"processing-block")) {f.filter_block=1;blocked=1;}
                f.reentrant=1;
                if(!strcmp(name,"unfinished")) {
                    assert(f.callback->vt->unknown.release(f.callback)==1 && f.filter->vt->unknown.release(f.filter)==0);
                    assert(ifc_can_unload()==1 && !f.filters && f.cache.refs==1 && f.app.refs==2);
                    stream->vt->release(stream);assert(ifc_can_unload()==0 && f.app.refs==1 && !f.cache.refs);goto end;
                }
                int32_t hr=notify(2);
                if(!strcmp(name,"processing-fail") || !strcmp(name,"callback-fail"))assert(hr==FAIL);
                else assert(hr==(blocked?IMF_UNEXPECTED:0));
                assert(f.filters==(!strcmp(name,"cancel")?0u:1u));
                assert(f.notified==(f.filters?f.process_bytes:0u));
                assert(notify(2)==f.message_hr && f.filters==(!strcmp(name,"cancel")?0u:1u));
                assert(stream->vt->write(stream,"x",1,&done)==IMF_UNEXPECTED);
                if(!blocked)assert(!f.cache.refs && f.app.refs==1);
                if(f.integration) {
                    static const unsigned char pixels[]={3,8,12,4,8,13,5,8,14,0xe7,0xe7,0xe7,3,7,11,4,7,12,5,7,13,0xe7,0xe7,0xe7};
                    assert(f.process_bytes==78 && f.app.size==78 && f.app.data[0]=='B' && f.app.data[1]=='M' && !memcmp(f.app.data+54,pixels,sizeof(pixels)));
                }
            }
            stream->vt->release(stream);
        }
    }
    if(!strcmp(name,"deallocate-fail")) {f.free_fail=1;blocked=1;}
    finish(blocked);
end:
    printf("%s image filter COM passed; synthetic services only\n",name);return 0;
}
