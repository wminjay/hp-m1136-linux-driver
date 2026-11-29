/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_raw.h"
#define IFR_FAIL ((int32_t)0x80004005u)
static int equal(const void *a,const void *b) {const unsigned char *x=a,*y=b;for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;return 1;}
static int32_t stream_new(const struct ifc_services *s,struct ifc_job *j,struct imf_stream **out,uint32_t *owned) {
    int32_t hr=s->new_stream(s->context,out);
    if(hr<0) {if(*out)j->blocked=1;return hr;}
    if(!*out) {j->blocked=1;return IMF_UNEXPECTED;}*owned=1;return 0;
}
static int32_t read_exact(struct imf_stream *in,void *p,uint32_t n) {
    uint32_t done=0;int32_t hr=in->vt->read(in,p,n,&done);
    return hr<0?hr:done==n?0:done>n?IMF_UNEXPECTED:IFR_FAIL;
}
static int32_t write_bytes(struct ifc_job *j,struct imf_stream *out,const void *p,uint32_t n,uint64_t *total,uint32_t limit,int app) {
    if(*total>limit || n>limit-*total)return IMF_NOMEM;
    uint32_t done=0;int32_t hr=out->vt->write(out,p,n,&done);
    if(hr<0 || done>n) {if(app)j->output_uncertain=1;return hr<0?hr:IMF_UNEXPECTED;}
    *total+=done;return done==n?0:IFR_FAIL;
}
static int32_t copy_tail(struct ifc_job *j,struct imf_stream *in,struct imf_stream *out,uint64_t *total,uint32_t limit,int app) {
    for(;;) {
        uint32_t done=0;int32_t hr=in->vt->read(in,j->buffer,100000,&done);if(hr<0)return hr;if(done>100000)return IMF_UNEXPECTED;
        hr=write_bytes(j,out,j->buffer,done,total,limit,app);if(hr<0 || done<100000)return hr;
    }
}
static int32_t copy_scan_rows(struct ifc_job *j,struct imf_stream *in,struct imf_stream *out,
    const struct ifr_scan_layout *layout,uint64_t *total,uint32_t limit,int app) {
    unsigned char *row=j->buffer;
    uint32_t pixels=layout->width*3;
    for(uint32_t y=0;y<layout->height;y++) {
        if(app && layout->line_order==1) {
            uint32_t source=54+(layout->height-1-y)*layout->stride;
            int32_t hr=in->vt->seek(in,source,0,NULL);if(hr<0)return hr;
        }
        int32_t hr=read_exact(in,row,layout->stride);if(hr<0)return hr;
        if(layout->datatype==6)for(uint32_t x=0;x<pixels;x+=3) {
            unsigned char first=row[x];row[x]=row[x+2];row[x+2]=first;
        }
        for(uint32_t x=pixels;x<layout->stride;x++)row[x]=0;
        hr=write_bytes(j,out,row,layout->stride,total,limit,app);if(hr<0)return hr;
    }
    return 0;
}
static void release(struct imf_stream **p) {struct imf_stream *old=*p;*p=NULL;if(old)old->vt->release(old);}
static int32_t finish(const struct ifc_services *s,struct ifc_job *j,int32_t hr) {
    if(j->engine.blocked)j->blocked=1;
    if(!j->blocked && j->buffer) {if(s->deallocate(s->context,j->buffer))j->blocked=1;else j->buffer=NULL;}
    if(!j->blocked) {
        if(j->input_temporary_owned) {release(&j->temporary_input);j->input_temporary_owned=0;}
        if(j->output_temporary_owned) {release(&j->temporary_output);j->output_temporary_owned=0;}
        release(&j->input);release(&j->output);
    }
    j->busy=0;return j->blocked?IMF_UNEXPECTED:hr;
}
static int32_t validate(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,uint32_t *limit) {
    if(!s||!j||!r||!format||!in||!in->vt||!s->allocate||!s->deallocate||!s->new_stream||!in->vt->add_ref||!in->vt->release)return IMF_INVALIDARG;
    if(j->blocked||j->busy||j->output_uncertain||j->input||j->output||j->temporary_input||j->temporary_output||j->buffer)return IMF_UNEXPECTED;
    *limit=s->max_bytes<r->max_output_bytes?s->max_bytes:r->max_output_bytes;return *limit<54?IMF_INVALIDARG:0;
}
static void begin_job(struct ifc_job *j,struct imf_stream *in) {j->busy=1;j->written=0;j->input=in;in->vt->add_ref(in);}
static int32_t prepare_raw(const struct ifc_services *s,struct ifc_job *j,uint32_t limit,struct ifr_scan_layout *scan) {
    struct imf_stream *in=j->input;unsigned char raw[80],bmp[54];uint64_t count=0;
    if(limit<80 || !in->vt->read || !in->vt->seek)return IMF_INVALIDARG;
    int32_t hr=in->vt->seek(in,0,0,NULL);if(hr<0)return hr;
    hr=read_exact(in,raw,80);if(hr<0)return hr;
    if(scan) {
        hr=ifr_scan_to_bmp(raw,bmp,scan);if(hr<0)return hr;
        if(scan->size>limit-80)return IMF_NOMEM;
        uint64_t size=0;hr=in->vt->seek(in,0,2,&size);if(hr<0)return hr;
        if(size!=80u+scan->size)return IMF_INVALIDARG;
        hr=in->vt->seek(in,80,0,NULL);
    } else hr=ifr_header(sizeof(void *)==4?IMF_X86:IMF_X64,IFR_RAW_TO_BMP,raw,bmp);
    if(hr<0)return hr;
    hr=stream_new(s,j,&j->temporary_input,&j->input_temporary_owned);if(hr<0)return hr;
    j->buffer=s->allocate(s->context,IFR_SCAN_MAX_ROW);if(!j->buffer)return IMF_NOMEM;
    hr=write_bytes(j,j->temporary_input,bmp,14,&count,limit,0);if(hr<0)return hr;
    hr=write_bytes(j,j->temporary_input,bmp+14,40,&count,limit,0);if(hr<0)return hr;
    hr=scan?copy_scan_rows(j,in,j->temporary_input,scan,&count,limit,0):
        copy_tail(j,in,j->temporary_input,&count,limit,0);
    if(hr<0)return hr;
    return j->temporary_input->vt->seek(j->temporary_input,0,0,NULL);
}
static int32_t render(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,uint32_t limit,int raw_format,
    const struct ifr_scan_layout *scan) {
    struct imf_request request=*r;request.max_output_bytes=limit;
    if(!raw_format) {
        int32_t hr=imf_process(&j->engine,&request,j->input,j->output,&j->written);j->output_uncertain=j->engine.output_uncertain;return hr;
    }
    if(!j->output->vt->write)return IMF_INVALIDARG;
    int32_t hr=stream_new(s,j,&j->temporary_output,&j->output_temporary_owned);if(hr<0)return hr;
    request.max_output_bytes=limit-26;uint64_t engine_written=0;
    hr=imf_process(&j->engine,&request,j->temporary_input,j->temporary_output,&engine_written);if(hr<0 || j->engine.blocked)return hr;
    hr=j->temporary_output->vt->seek(j->temporary_output,0,0,NULL);if(hr<0)return hr;
    unsigned char raw[80],bmp[54];hr=read_exact(j->temporary_output,bmp,14);if(hr<0)return hr;
    hr=read_exact(j->temporary_output,bmp+14,40);if(hr<0)return hr;
    struct ifr_scan_layout output;
    if(scan) {
        hr=ifr_scan_from_bmp(bmp,scan,r->rotation,raw,&output);if(hr<0)return hr;
        if(engine_written!=54u+output.size || output.size>limit-80)return IMF_UNEXPECTED;
    } else {
        hr=ifr_header(sizeof(void *)==4?IMF_X86:IMF_X64,IFR_BMP_TO_RAW,bmp,raw);if(hr<0)return hr;
    }
    hr=write_bytes(j,j->output,raw,80,&j->written,limit,1);if(hr<0)return hr;
    return scan?copy_scan_rows(j,j->temporary_output,j->output,&output,&j->written,limit,1):
        copy_tail(j,j->temporary_output,j->output,&j->written,limit,1);
}
int32_t ifc_process_job(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct imf_stream *out) {
    uint32_t limit=0;int32_t hr=validate(s,j,r,format,in,&limit);if(hr<0)return hr;
    if(!out||!out->vt||!out->vt->add_ref||!out->vt->release)return IMF_INVALIDARG;
    begin_job(j,in);j->output=out;out->vt->add_ref(out);int raw_format=equal(format,&ifc_format_raw);
    struct ifr_scan_layout layout,*scan=raw_format && s->scan_raw?&layout:NULL;
    if(raw_format) {hr=prepare_raw(s,j,limit,scan);if(hr<0)return finish(s,j,hr);}
    return finish(s,j,render(s,j,r,limit,raw_format,scan));
}
int32_t ifc_process_preview(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct ifc_callback *app,const uint16_t *name,const uint16_t *full) {
    uint32_t limit=0;int32_t hr=validate(s,j,r,format,in,&limit);if(hr<0)return hr;
    if(!app||!app->vt||!app->vt->next||!name||!full)return IMF_INVALIDARG;
    begin_job(j,in);int raw_format=equal(format,&ifc_format_raw);
    struct ifr_scan_layout layout,*scan=raw_format && s->scan_raw?&layout:NULL;
    if(raw_format) {hr=prepare_raw(s,j,limit,scan);if(hr<0)return finish(s,j,hr);}
    hr=app->vt->next(app,0,name,full,&j->output);
    if(hr<0) {if(j->output)j->blocked=1;return finish(s,j,hr);}
    if(!j->output)return finish(s,j,IMF_UNEXPECTED);
    if(!j->output->vt||!j->output->vt->release) {j->blocked=1;return finish(s,j,IMF_UNEXPECTED);}
    return finish(s,j,render(s,j,r,limit,raw_format,scan));
}
