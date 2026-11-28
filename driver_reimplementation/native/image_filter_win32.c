/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_api.h"
#if defined(_WIN32)
int _fltused=0;
#endif
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int32_t gd(uint32_t status) {int32_t hr=imf_status(status,status==7?GetLastError():0);return status && hr>=0?IMF_UNEXPECTED:hr;}
static int block(struct imf_state *s) {s->blocked=1;return 1;}
static int32_t created(struct imf_state *s,uint32_t status,void *p,uint32_t *owned) {
    if(status) {if(p)block(s);return gd(status);}
    if(!p) {block(s);return IMF_UNEXPECTED;}*owned=1;return 0;
}
int32_t IMF_CALL imf_close(struct imf_state *s) {
    if(!s || s->blocked || s->busy)return 1;
    if(s->locked) {if(GdipBitmapUnlockBits(s->target,&s->bitmap))return block(s);s->locked=0;}
    if(s->graphics) {if(!s->graphics_owned || GdipDeleteGraphics(s->graphics))return block(s);s->graphics=NULL;s->graphics_owned=0;}
    if(s->attributes) {if(!s->attributes_owned || GdipDisposeImageAttributes(s->attributes))return block(s);s->attributes=NULL;s->attributes_owned=0;}
    if(s->target) {if(!s->target_owned || GdipDisposeImage(s->target))return block(s);s->target=NULL;s->target_owned=0;}
    if(s->source) {if(!s->source_owned || GdipDisposeImage(s->source))return block(s);s->source=NULL;s->source_owned=0;}
    if(s->codecs) {if(!HeapFree(s->heap,0,s->codecs))return block(s);s->codecs=NULL;}
    if(s->started) {GdiplusShutdown(s->token);s->started=0;s->token=0;}
    if(s->input) {s->input->vt->release(s->input);s->input=NULL;}
    if(s->output) {s->output->vt->release(s->output);s->output=NULL;}
    return 0;
}
static int32_t codec(struct imf_state *s) {
    struct imf_guid format;uint32_t count=0,bytes=0;int32_t hr=gd(GdipGetImageRawFormat(s->source,&format));if(hr<0)return hr;
    hr=gd(GdipGetImageEncodersSize(&count,&bytes));if(hr<0)return hr;
    if(!count || !bytes)return (int32_t)0x80004005u;
    if(count>bytes/sizeof(struct imf_codec))return IMF_UNEXPECTED;
    s->heap=GetProcessHeap();if(!s->heap)return IMF_NOMEM;
    s->codecs=HeapAlloc(s->heap,0,bytes);if(!s->codecs)return IMF_NOMEM;
    hr=gd(GdipGetImageEncoders(count,bytes,s->codecs));if(hr<0)return hr;
    struct imf_codec *entries=s->codecs;int found=0;
    for(uint32_t i=0;i<count;i++) {
        const unsigned char *a=(const void *)&format,*b=(const void *)&entries[i].format;unsigned j=0;
        for(;j<16;j++)if(a[j]!=b[j])break;
        if(j==16) {found=1;break;}
    }
    return found?0:(int32_t)0x800707d0u;
}
static int32_t write_bytes(struct imf_state *s,const void *p,uint32_t n) {
    uint32_t actual=0;int32_t hr=s->output->vt->write(s->output,p,n,&actual);
    if(hr<0 || actual>n) {s->output_uncertain=1;return hr<0?hr:IMF_UNEXPECTED;}
    s->written+=actual;return actual==n?0:(int32_t)0x8003001du;
}
static void le32(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static int32_t bmp(struct imf_state *s,const struct imf_request *r) {
    uint32_t width=0,height=0;int32_t hr=gd(GdipGetImageWidth(s->target,&width));if(hr<0)return hr;
    hr=gd(GdipGetImageHeight(s->target,&height));if(hr<0)return hr;
    if(!width || !height || width>INT32_MAX || height>INT32_MAX || width>(UINT32_MAX-3)/3)return IMF_INVALIDARG;
    uint32_t row=(3*width+3)&~3u;if(row>131072 || height>(r->max_output_bytes-54)/row)return IMF_NOMEM;
    struct imf_rect rect={0,0,(int32_t)width,(int32_t)height};zero(&s->bitmap,sizeof(s->bitmap));
    uint32_t status=GdipBitmapLockBits(s->target,&rect,1,0x21808,&s->bitmap);
    if(status) {if(s->bitmap.scan0)block(s);return gd(status);}s->locked=1;
    const struct imf_bitmap_data *b=&s->bitmap;
    if(!b->scan0 || b->width!=width || b->height!=height || b->pixel_format!=0x21808)return IMF_UNEXPECTED;
    uint64_t stride=b->stride<0?(uint64_t)(-(int64_t)b->stride):(uint64_t)b->stride;
    uint64_t last=stride*(height-1);uintptr_t base=(uintptr_t)b->scan0;
    if(stride<row || last>UINTPTR_MAX || (b->stride<0?base<(uintptr_t)last:base>UINTPTR_MAX-(uintptr_t)last) ||
       (b->stride<0?base:base+(uintptr_t)last)>UINTPTR_MAX-row)return IMF_INVALIDARG;
    unsigned char header[54];zero(header,sizeof(header));header[0]='B';header[1]='M';le32(header+2,54+row*height);
    le32(header+10,54);le32(header+14,40);le32(header+18,width);le32(header+22,height);header[26]=1;header[28]=24;le32(header+34,row*height);
    hr=s->output->vt->seek(s->output,0,2,NULL);if(hr<0)return hr;
    hr=write_bytes(s,header,14);if(hr<0)return hr;hr=write_bytes(s,header+14,40);if(hr<0)return hr;
    for(uint32_t line=0;line<height;line++) {
        uintptr_t distance=(uintptr_t)(stride*(height-1-line));uintptr_t address=b->stride<0?base-distance:base+distance;
        hr=write_bytes(s,(const void *)address,row);if(hr<0)return hr;
    }
    return 0;
}
int32_t IMF_CALL imf_process(struct imf_state *s,const struct imf_request *r,struct imf_stream *input,struct imf_stream *output,uint64_t *written) {
    if(!s || !r || !input || !output || !written || !input->vt || !output->vt || !input->vt->add_ref || !input->vt->release ||
       !output->vt->add_ref || !output->vt->release || !output->vt->write || !output->vt->seek)return IMF_INVALIDARG;
    if(s->blocked || s->busy || s->token || s->source || s->target || s->graphics || s->attributes || s->codecs || s->input || s->output)return IMF_UNEXPECTED;
    struct imf_tone tone;int32_t hr=imf_tone(sizeof(void *)==4?IMF_X86:IMF_X64,r->brightness,r->contrast,&tone);if(hr<0)return hr;
    if(r->max_output_bytes<54 || r->width<0 || r->height<0 || r->deskew_x<0 || r->deskew_y<0 || r->rotation<0 || r->rotation>3)return IMF_INVALIDARG;
    s->busy=1;s->written=0;s->output_uncertain=0;*written=0;s->input=input;s->output=output;
    input->vt->add_ref(input);output->vt->add_ref(output);
    struct imf_startup startup={1,NULL,0,0};uint32_t status=GdiplusStartup(&s->token,&startup,NULL);
    if(status || !s->token) {if(s->token || !status)block(s);hr=status?gd(status):IMF_UNEXPECTED;goto done;}s->started=1;
    status=GdipCreateBitmapFromStreamICM(input,&s->source);hr=created(s,status,s->source,&s->source_owned);if(hr<0)goto done;
    hr=codec(s);if(hr<0)goto done;
    uint32_t width=0,height=0;int32_t pixel=0;
    hr=gd(GdipGetImageWidth(s->source,&width));if(hr<0)goto done;hr=gd(GdipGetImageHeight(s->source,&height));if(hr<0)goto done;
    struct imf_geometry geometry;hr=imf_geometry(r,width,height,&geometry);if(hr<0)goto done;
    hr=gd(GdipGetImagePixelFormat(s->source,&pixel));if(hr<0)goto done;
    status=GdipCreateBitmapFromScan0(geometry.width,geometry.height,0,pixel,NULL,&s->target);hr=created(s,status,s->target,&s->target_owned);if(hr<0)goto done;
    status=GdipGetImageGraphicsContext(s->target,&s->graphics);hr=created(s,status,s->graphics,&s->graphics_owned);if(hr<0)goto done;
    status=GdipCreateImageAttributes(&s->attributes);hr=created(s,status,s->attributes,&s->attributes_owned);if(hr<0)goto done;
    hr=gd(GdipTranslateWorldTransform(s->graphics,(float)geometry.translate_x,(float)geometry.translate_y,0));if(hr<0)goto done;
    if(geometry.degrees!=0) {hr=gd(GdipRotateWorldTransform(s->graphics,geometry.degrees,1));if(hr<0)goto done;}
    hr=gd(GdipSetImageAttributesColorMatrix(s->attributes,0,1,tone.matrix,NULL,0));if(hr<0)goto done;
    hr=gd(GdipDrawImageRectRectI(s->graphics,s->source,0,0,(int32_t)width,(int32_t)height,0,0,(int32_t)width,(int32_t)height,2,s->attributes,NULL,NULL));if(hr<0)goto done;
    /* GDI+ rotation follows disposal of the drawing context/attributes. */
    status=GdipDisposeImageAttributes(s->attributes);if(status) {block(s);hr=IMF_UNEXPECTED;goto done;}s->attributes=NULL;s->attributes_owned=0;
    status=GdipDeleteGraphics(s->graphics);if(status) {block(s);hr=IMF_UNEXPECTED;goto done;}s->graphics=NULL;s->graphics_owned=0;
    if(geometry.rotate_flip) {hr=gd(GdipImageRotateFlip(s->target,geometry.rotate_flip));if(hr<0)goto done;}
    hr=bmp(s,r);
done:
    s->busy=0;*written=s->written;
    if(s->blocked || imf_close(s))return IMF_UNEXPECTED;
    return hr;
}
