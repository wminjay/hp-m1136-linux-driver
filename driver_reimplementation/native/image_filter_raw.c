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
static void unpack_gray(unsigned char *row,const struct ifr_scan_layout *layout) {
    unsigned invert=layout->photo?255:0;
    /* Work backwards so expansion cannot overwrite an unread packed pixel. */
    for(uint32_t x=layout->width;x-- >0;) {
        unsigned value=layout->depth==8?row[x]:255u*((row[x/8]>>(7-x%8))&1u);
        row[x*3]=row[x*3+1]=row[x*3+2]=(unsigned char)(value^invert);
    }
}
static void pack_gray(unsigned char *row,const struct ifr_scan_layout *layout) {
    unsigned invert=layout->photo?255:0;
    if(layout->depth==8) {
        for(uint32_t x=0;x<layout->width;x++)row[x]=(unsigned char)(row[x*3]^invert);
        return;
    }
    /* Gather a whole output byte before overwriting any of its source samples. */
    for(uint32_t start=0;start<layout->width;start+=8) {
        unsigned byte=0;
        for(uint32_t x=start;x<layout->width && x<start+8;x++) {
            unsigned white=row[x*3]>=128;
            byte|=(white^(layout->photo!=0))<<(7-(x-start));
        }
        row[start/8]=(unsigned char)byte;
    }
}
static int32_t copy_scan_rows(struct ifc_job *j,struct imf_stream *in,struct imf_stream *out,
    const struct ifr_scan_layout *layout,uint64_t *total,uint32_t limit,int app) {
    unsigned char *row=j->buffer;
    uint32_t in_stride=app?layout->bmp_stride:layout->stride;
    uint32_t out_stride=app?layout->stride:layout->bmp_stride;
    uint32_t pixels=app?(layout->width*layout->depth+7)/8:layout->width*3;
    for(uint32_t y=0;y<layout->height;y++) {
        if(app && layout->line_order==1) {
            uint32_t source=54+(layout->height-1-y)*layout->bmp_stride;
            int32_t hr=in->vt->seek(in,source,0,NULL);if(hr<0)return hr;
        }
        int32_t hr=read_exact(in,row,in_stride);if(hr<0)return hr;
        if(layout->datatype==2) {
            if(app)pack_gray(row,layout);else unpack_gray(row,layout);
        }
        if(layout->datatype==6)for(uint32_t x=0;x<pixels;x+=3) {
            unsigned char first=row[x];row[x]=row[x+2];row[x+2]=first;
        }
        for(uint32_t x=pixels;x<out_stride;x++)row[x]=0;
        hr=write_bytes(j,out,row,out_stride,total,limit,app);if(hr<0)return hr;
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
static unsigned char gray_entry(uint32_t index,uint32_t bytes,unsigned invert) {
    return (unsigned char)((bytes==8?index*255:index)^(invert?255:0));
}
static void gray_palette(unsigned char *palette,uint32_t bytes,unsigned invert) {
    for(uint32_t offset=0;offset<bytes;offset+=4) {
        unsigned char value=gray_entry(offset/4,bytes,invert);
        palette[offset]=palette[offset+1]=palette[offset+2]=value;
        palette[offset+3]=0;
    }
}
static int32_t prepare_image(const struct ifc_services *s,struct ifc_job *j,uint32_t limit,int raw_format,
    struct ifr_scan_layout *scan) {
    struct imf_stream *in=j->input;unsigned char header[80],bmp[54];uint64_t count=0;
    uint32_t offset=raw_format?80:IFR_BMP_HEADER;
    if(limit<offset || !in->vt->read || !in->vt->seek)return IMF_INVALIDARG;
    int32_t hr=in->vt->seek(in,0,0,NULL);if(hr<0)return hr;
    hr=read_exact(in,header,offset);if(hr<0)return hr;
    if(scan) {
        hr=raw_format?ifr_scan_to_bmp(header,bmp,scan):ifr_scan_read_bmp(header,scan);if(hr<0)return hr;
        offset+=scan->palette_size;
        if(offset>limit || scan->size>limit-offset)return IMF_NOMEM;
        uint64_t size=0;hr=in->vt->seek(in,0,2,&size);if(hr<0)return hr;
        if(size!=offset+scan->size)return IMF_INVALIDARG;
        hr=in->vt->seek(in,offset-scan->palette_size,0,NULL);if(hr<0)return hr;
        if(scan->palette_size) {
            unsigned char palette[IFR_BMP_MAX_PALETTE];
            hr=read_exact(in,palette,scan->palette_size);if(hr<0)return hr;
            scan->photo=palette[0]==255;
            for(uint32_t i=0;i<scan->palette_size;i+=4) {
                unsigned char value=gray_entry(i/4,scan->palette_size,scan->photo);
                if(palette[i]!=value || palette[i+1]!=value || palette[i+2]!=value || palette[i+3])
                    return IMF_INVALIDARG;
            }
        }
        if(!raw_format)ifr_scan_encode_bmp(scan,bmp,1);
        limit=54+scan->bmp_size;
    } else hr=ifr_header(sizeof(void *)==4?IMF_X86:IMF_X64,IFR_RAW_TO_BMP,header,bmp);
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
    if(!raw_format && !scan) {
        int32_t hr=imf_process(&j->engine,&request,j->input,j->output,&j->written);j->output_uncertain=j->engine.output_uncertain;return hr;
    }
    if(!j->output->vt->write || (!raw_format && !j->output->vt->seek))return IMF_INVALIDARG;
    int32_t hr=stream_new(s,j,&j->temporary_output,&j->output_temporary_owned);if(hr<0)return hr;
    request.max_output_bytes=limit-26;
    uint32_t offset=raw_format?80:IFR_BMP_HEADER+scan->palette_size;
    if(scan) {
        uint64_t intermediate_limit=54u+(uint64_t)(limit-offset)*(24u/scan->depth);
        request.max_output_bytes=intermediate_limit>INT32_MAX?INT32_MAX:(uint32_t)intermediate_limit;
    }
    uint64_t engine_written=0;
    hr=imf_process(&j->engine,&request,j->temporary_input,j->temporary_output,&engine_written);if(hr<0 || j->engine.blocked)return hr;
    hr=j->temporary_output->vt->seek(j->temporary_output,0,0,NULL);if(hr<0)return hr;
    unsigned char header[80],bmp[54];hr=read_exact(j->temporary_output,bmp,14);if(hr<0)return hr;
    hr=read_exact(j->temporary_output,bmp+14,40);if(hr<0)return hr;
    struct ifr_scan_layout output;
    if(scan) {
        output=*scan;
        hr=ifr_scan_rendered(bmp,&output,r->rotation);if(hr<0)return hr;
        if(engine_written!=54u+output.bmp_size)return IMF_UNEXPECTED;
        if(output.size>limit-offset)return IMF_NOMEM;
        if(raw_format)ifr_scan_encode_raw(&output,header);
        else ifr_scan_encode_bmp(&output,header,0);
    } else {
        hr=ifr_header(sizeof(void *)==4?IMF_X86:IMF_X64,IFR_BMP_TO_RAW,bmp,header);if(hr<0)return hr;
    }
    if(!raw_format) {hr=j->output->vt->seek(j->output,0,2,NULL);if(hr<0)return hr;}
    hr=write_bytes(j,j->output,header,raw_format?80:IFR_BMP_HEADER,&j->written,limit,1);if(hr<0)return hr;
    if(!raw_format && output.palette_size) {
        gray_palette(j->buffer,output.palette_size,output.photo);
        hr=write_bytes(j,j->output,j->buffer,output.palette_size,&j->written,limit,1);if(hr<0)return hr;
    }
    return scan?copy_scan_rows(j,j->temporary_output,j->output,&output,&j->written,limit,1):
        copy_tail(j,j->temporary_output,j->output,&j->written,limit,1);
}
int32_t ifc_process_job(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct imf_stream *out) {
    uint32_t limit=0;int32_t hr=validate(s,j,r,format,in,&limit);if(hr<0)return hr;
    if(!out||!out->vt||!out->vt->add_ref||!out->vt->release)return IMF_INVALIDARG;
    begin_job(j,in);j->output=out;out->vt->add_ref(out);int raw_format=equal(format,&ifc_format_raw);
    struct ifr_scan_layout layout,*scan=s->scan_formats && (raw_format || equal(format,&ifc_format_bmp))?&layout:NULL;
    if(raw_format || scan) {hr=prepare_image(s,j,limit,raw_format,scan);if(hr<0)return finish(s,j,hr);}
    return finish(s,j,render(s,j,r,limit,raw_format,scan));
}
int32_t ifc_process_preview(const struct ifc_services *s,struct ifc_job *j,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct ifc_callback *app,const uint16_t *name,const uint16_t *full) {
    uint32_t limit=0;int32_t hr=validate(s,j,r,format,in,&limit);if(hr<0)return hr;
    if(!app||!app->vt||!app->vt->next||!name||!full)return IMF_INVALIDARG;
    begin_job(j,in);int raw_format=equal(format,&ifc_format_raw);
    struct ifr_scan_layout layout,*scan=s->scan_formats && (raw_format || equal(format,&ifc_format_bmp))?&layout:NULL;
    if(raw_format || scan) {hr=prepare_image(s,j,limit,raw_format,scan);if(hr<0)return finish(s,j,hr);}
    hr=app->vt->next(app,0,name,full,&j->output);
    if(hr<0 || hr==1 || hr==IFC_SKIP_ITEM) {
        if(j->output)j->blocked=1;
        return finish(s,j,hr);
    }
    if(!j->output)return finish(s,j,IMF_UNEXPECTED);
    if(!j->output->vt||!j->output->vt->release) {j->blocked=1;return finish(s,j,IMF_UNEXPECTED);}
    return finish(s,j,render(s,j,r,limit,raw_format,scan));
}
