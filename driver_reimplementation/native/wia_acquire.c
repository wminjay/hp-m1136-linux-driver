/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_acquire.h"
#define WQ_NOTIMPL ((int32_t)0x80004001u)
#define WQ_IO ((int32_t)0x80210001u)
#define WQ_BUSY ((int32_t)0x80210006u)
#define WQ_WRITE ((int32_t)0x8003001du)
#define WQ_SKIP_ITEM ((int32_t)0x00210009u)
struct wq_axis {uint32_t position,dpi,captured_origin;};
struct wq_work {
    void *callback,*stream;uint16_t *name,*full;struct wa_variant variants[9];unsigned cleared,callback_owned,stream_owned;
    struct cp_state *capture;struct cp_page page;struct cp_result result;struct cp_request request;
    struct wq_axis horizontal,vertical;
    int32_t callback_hr;uint32_t tick,rows,sent,active_reported,datatype,bits,threshold,rotation,raw,color,width,height,total,written;
    /* Source rows are at most 16384 bytes; a rotated RGB row can contain
       all 10000 source lines. Keep that row on the owned heap workspace. */
    unsigned char header[1078],row[30000];
};
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int same(const struct wa_guid *a,const struct wa_guid *b) {const unsigned char *x=(const void *)a,*y=(const void *)b;for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;return 1;}
static int valid(const struct wq_state *s) {
    const struct wq_services *v=s?&s->services:NULL;
    return v && v->allocate && v->release && v->category && v->read_multiple && v->clear && v->read_long && v->write_long && v->read_string && v->free_string && v->query_callback && v->next_stream && v->message && v->write && v->release_interface && v->capture && v->release_capture;
}
static int block(struct wq_state *s) {s->blocked=1;if(s->hardware)s->hardware->blocked=1;return 1;}
static int clear_values(struct wq_state *s) {
    struct wq_work *w=s->work;
    while(w->cleared<9) {if(s->services.clear(s->services.context,&w->variants[w->cleared])<0)return block(s);w->cleared++;}
    return 0;
}
static int close_interfaces(struct wq_state *s) {
    struct wq_work *w=s->work;void *c=s->services.context;
    if(w->name) {s->services.free_string(c,w->name);w->name=NULL;}
    if(w->full) {s->services.free_string(c,w->full);w->full=NULL;}
    if(w->stream && w->stream_owned) {if(s->services.release_interface(c,w->stream))return block(s);w->stream=NULL;}
    if(w->callback && w->callback_owned) {if(s->services.release_interface(c,w->callback))return block(s);w->callback=NULL;}
    return w->stream || w->callback?block(s):0;
}
int wq_close(struct wq_state *s) {
    if(!valid(s) || s->blocked)return 1;
    struct wq_work *w=s->work;if(!w)return 0;void *c=s->services.context;
    if(close_interfaces(s))return 1;
    if(w->capture && s->services.release_capture(&w->capture)!=CP_OK)return block(s);
    if(s->hardware)s->hardware->acquiring=0;
    if(clear_values(s) || s->services.release(c,w))return block(s);
    s->work=NULL;return 0;
}
static int32_t status(struct wq_state *s,uint32_t percent) {
    struct wq_work *w=s->work;const struct wq_params p={1,(int32_t)percent,w->written,0};
    int32_t hr=s->services.message(s->services.context,w->callback,&p);
    if(hr>1)hr=WA_UNEXPECTED;
    if(hr)w->callback_hr=hr;
    return hr;
}
static int progress(void *context,const struct cp_progress *p) {
    struct wq_state *s=context;struct wq_work *w=s->work;
    if(w->callback_hr)return w->callback_hr==1?1:-1;
    if(!w->sent || (p->scan_active && !w->active_reported) || p->elapsed_ms-w->tick>=100 || p->rows!=w->rows) {
        w->tick=p->elapsed_ms;w->rows=p->rows;w->sent=1;int32_t hr=status(s,0);if(hr)return hr==1?1:-1;
        if(p->scan_active)w->active_reported=1;
    }
    return 0;
}
static int supported_dpi(int32_t dpi) {
    static const int32_t resolutions[]={75,100,150,200,300,600,1200};
    for(unsigned i=0;i<sizeof(resolutions)/sizeof(resolutions[0]);i++)if(dpi==resolutions[i])return 1;
    return 0;
}
static uint32_t sample(const struct wq_axis *axis,uint32_t offset,uint32_t captured_dpi) {
    uint32_t position=axis->position+offset;
    /* Select the acquired pixel under the output pixel's physical centre. */
    if(axis->dpi!=captured_dpi)position=((2*position+1)*captured_dpi)/(2*axis->dpi);
    return position-axis->captured_origin;
}
static int32_t prepare(struct wq_state *s,void *item,struct wq_transfer *t) {
    struct wq_work *w=s->work;void *c=s->services.context;const uint32_t ids[]={0x1803,0x1804,0x1805,0x1806,0x1807,0x1808,0x1007,0x180a,0x180b};struct wa_propspec specs[9];
    for(unsigned i=0;i<9;i++) {specs[i]=(struct wa_propspec){1,{.id=ids[i]}};w->variants[i].type=3;}
    int32_t hr=s->services.read_multiple(c,item,9,specs,w->variants);if(hr)return hr;
    int32_t values[9];for(unsigned i=0;i<9;i++) {if(w->variants[i].type!=3)return WA_INVALIDARG;values[i]=w->variants[i].value.integer;}
    if(clear_values(s))return WA_UNEXPECTED;
    int32_t xdpi=values[0],ydpi=values[1],x=values[2],y=values[3],width=values[4],height=values[5],type=values[6];
    if(!supported_dpi(xdpi) || !supported_dpi(ydpi))return WQ_NOTIMPL;
    /* The original reads nine properties but copies only the first seven
       into its acquisition configuration. Brightness/contrast do not alter
       this layer's request or pixels; their nonzero values must not reject
       acquisition. This does not implement an image adjustment filter. */
    if(x<0 || y<0 || width<=0 || height<=0 || x>20000-width || y>20000-height)return WA_INVALIDARG;
    if(w->raw?(type!=2 && type!=6 && type!=7):(type!=0 && type!=2 && type!=3))return WQ_NOTIMPL;
    int32_t rotation=0;hr=s->services.read_long(c,item,0x180d,&rotation);if(hr<0)return hr;if(rotation<0 || rotation>3)return WA_INVALIDARG;
    w->datatype=(uint32_t)type;w->color=type==3 || type==6 || type==7;w->threshold=128;w->rotation=(uint32_t)rotation;
    int raw_gray=w->raw && type==2;
    int32_t depth=w->color?24:type==0?1:8;
    if(raw_gray) {
        /* WIA_DATA_GRAYSCALE covers both RAW depths. The current item
           property describes the selection, independently of the stream context. */
        hr=s->services.read_long(c,item,0x1008,&depth);
        if(hr<0)return hr;
        if(hr!=0 || (depth!=1 && depth!=8))return WA_INVALIDARG;
    }
    w->bits=(uint32_t)depth;
    if(w->bits==1) {int32_t threshold=0;hr=s->services.read_long(c,item,0x180f,&threshold);if(hr<0)return hr;if(threshold<0 || threshold>255)return WA_INVALIDARG;w->threshold=(uint32_t)threshold;}
    uint32_t d=(uint32_t)(xdpi>ydpi?xdpi:ydpi);
    uint32_t left=(uint32_t)x*100/(uint32_t)xdpi,top=(uint32_t)y*100/(uint32_t)ydpi;
    /* The transport rectangle uses hundredths of an inch. Start on a
       whole-pixel boundary so truncating the span cannot drop an edge pixel. */
    uint32_t origin_grid=d==75?4:d==150?2:1;
    left-=left%origin_grid;top-=top%origin_grid;
    uint32_t right=((uint32_t)(x+width)*100+(uint32_t)xdpi-1)/(uint32_t)xdpi;
    uint32_t bottom=((uint32_t)(y+height)*100+(uint32_t)ydpi-1)/(uint32_t)ydpi;
    if(left>=right || top>=bottom || right>850 || bottom>1169)return WA_INVALIDARG;
    uint32_t cover_width=((right-left)*d+99)/100,cover_rows=((bottom-top)*d+99)/100,components=w->color?3:1;
    if(cover_width>16384/components || cover_rows>10000 || cover_rows>(64u*1024*1024-1024*1024)/(((cover_width+3)&~3u)*components))return WA_OUTOFMEMORY;
    uint32_t bytes=cover_rows*((cover_width+3)&~3u)*components+1024*1024;
    uint32_t capacity=((bytes+1024*1024-1)/(1024*1024))*(1024*1024);
    w->request=(struct cp_request){s->hardware->file,s->hardware->events[0],{d,w->color?AC_BRG8:AC_GRAY8,top,left,bottom,right,0,0,30000,30000,180000},capacity<16u*1024*1024?capacity:16u*1024*1024,capacity,capacity};
    w->horizontal=(struct wq_axis){(uint32_t)x,(uint32_t)xdpi,left*d/100};
    w->vertical=(struct wq_axis){(uint32_t)y,(uint32_t)ydpi,top*d/100};
    w->width=(uint32_t)width;w->height=(uint32_t)height;
    if(!raw_gray && t->depth!=depth) {hr=s->services.write_long(c,item,0x1008,depth);if(hr<0)return hr;}
    return 0;
}
static void put32(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static int32_t write_bytes(struct wq_state *s,const void *data,uint32_t n) {
    struct wq_work *w=s->work;uint32_t actual=0;int32_t hr=s->services.write(s->services.context,w->stream,data,n,&actual);
    if(hr<0)return hr;
    if(actual!=n)return WQ_WRITE;
    w->written+=actual;uint32_t percent=0,remainder=0;
    for(unsigned i=0;i<100;i++) {remainder+=w->written;if(remainder>=w->total) {remainder-=w->total;percent++;}}
    return status(s,percent);
}
static int32_t image(struct wq_state *s,struct wq_transfer *t) {
    struct wq_work *w=s->work;const struct cp_page *p=&w->page;uint32_t components=w->color?3:1;
    if(!p->data || !p->width || !p->height || p->layout!=w->request.config.layout || p->dpi!=w->request.config.dpi ||
       p->width>16384/components || p->stride<p->width*components || p->height>UINT32_MAX/p->stride || p->bytes!=p->height*p->stride ||
       sample(&w->horizontal,w->width-1,p->dpi)>=p->width || sample(&w->vertical,w->height-1,p->dpi)>=p->height)return WQ_IO;
    uint32_t bits=w->bits,palette=bits==1?8:bits==8?1024:0;
    uint32_t width=w->rotation&1?w->height:w->width,height=w->rotation&1?w->width:w->height;
    uint32_t xdpi=w->rotation&1?w->vertical.dpi:w->horizontal.dpi;
    uint32_t ydpi=w->rotation&1?w->horizontal.dpi:w->vertical.dpi;
    uint32_t row=wa_pixel_stride(width,bits),header=w->raw?80:54+palette;
    if(row>sizeof(w->row) || height>(UINT32_MAX-header)/row)return WA_OUTOFMEMORY;
    w->total=header+row*height;if(w->total>INT32_MAX)return WA_OUTOFMEMORY;
    unsigned char *h=w->header;
    if(w->raw) {
        h[0]='W';h[1]='R';h[2]='A';h[3]='W';put32(h+4,0x10000);put32(h+8,80);
        put32(h+12,xdpi);put32(h+16,ydpi);put32(h+20,width);put32(h+24,height);put32(h+28,row);
        put32(h+32,bits);put32(h+36,components);put32(h+40,w->datatype);
        for(unsigned i=0;i<components;i++)h[44+i]=(unsigned char)(bits/components);
        /* No compression/palette; WHITE_1 (0); packed, top-to-bottom. */
        put32(h+60,1);put32(h+64,80);put32(h+68,row*height);
    } else {
        h[0]='B';h[1]='M';put32(h+2,w->total);put32(h+10,header);put32(h+14,40);
        put32(h+18,width);put32(h+22,height);h[26]=1;h[28]=(unsigned char)bits;put32(h+34,row*height);
        put32(h+38,(xdpi*10000+127)/254);put32(h+42,(ydpi*10000+127)/254);
        if(bits==8) {put32(h+46,256);for(unsigned i=0;i<256;i++)h[54+4*i]=h[55+4*i]=h[56+4*i]=(unsigned char)i;}
        if(bits==1) {put32(h+46,2);h[58]=h[59]=h[60]=255;}
    }
    t->width=(int32_t)width;t->lines=(int32_t)height;t->depth=(int32_t)bits;t->xres=(int32_t)xdpi;t->yres=(int32_t)ydpi;t->compression=0;
    t->image_size=(int32_t)(row*height);t->header_size=(int32_t)header;t->item_size=(int32_t)w->total;t->row_bytes=(int32_t)row;
    int32_t hr=write_bytes(s,h,header);if(hr)return hr;
    for(uint32_t line=0;line<height;line++) {
        uint32_t y=w->raw?line:height-1-line;zero(w->row,row);
        for(uint32_t x=0;x<width;x++) {
            uint32_t sx=x,sy=y;
            if(w->rotation==1) {sx=w->width-1-y;sy=x;}
            else if(w->rotation==2) {sx=w->width-1-x;sy=w->height-1-y;}
            else if(w->rotation==3) {sx=y;sy=w->height-1-x;}
            const unsigned char *src=p->data+sample(&w->vertical,sy,p->dpi)*p->stride+
                                     sample(&w->horizontal,sx,p->dpi)*components;
            if(bits==24) {unsigned swap=!w->raw || w->datatype==7;w->row[3*x]=src[swap?2:0];w->row[3*x+1]=src[1];w->row[3*x+2]=src[swap?0:2];}
            else if(bits==8)w->row[x]=src[0];
            else if(src[0]>=w->threshold)w->row[x/8]|=(unsigned char)(0x80u>>(x%8));
        }
        hr=write_bytes(s,w->row,row);if(hr)return hr;
    }
    return 0;
}
int32_t wq_acquire(struct wq_state *s,struct wh_state *hardware,void *item,int32_t flags,struct wq_transfer *t,int32_t *error) {
    if(!valid(s) || !item || !t || !error)return WA_INVALIDARG;
    if(s->blocked || s->work || !hardware || !hardware->ready || hardware->blocked || hardware->acquiring)return WA_UNEXPECTED;
    if(!(flags&2) || (flags&4))return WQ_NOTIMPL;
    if(t->size<(int32_t)sizeof(*t) || !t->callback)return WA_INVALIDARG;
    if((!same(&t->format,&wa_format_bmp) && !same(&t->format,&wa_format_raw)) || t->tymed!=2 || t->compression)return WQ_NOTIMPL;
    struct wa_guid category={0};int32_t hr=s->services.category(s->services.context,item,&category);if(hr<0)return hr;
    if(!same(&category,&wa_category_flatbed))return WQ_NOTIMPL;
    struct wq_work *w=s->services.allocate(s->services.context,sizeof(*w));if(!w)return WA_OUTOFMEMORY;
    zero(w,sizeof(*w));w->raw=(uint32_t)same(&t->format,&wa_format_raw);s->work=w;s->hardware=hardware;
    hr=s->services.query_callback(s->services.context,t->callback,&w->callback);
    if(hr && w->callback) {block(s);return WA_UNEXPECTED;}
    if(hr) {if(hr>0)hr=WA_UNEXPECTED;goto done;}
    if(!w->callback) {hr=WA_UNEXPECTED;goto done;}
    w->callback_owned=1;
    *error=0;hr=prepare(s,item,t);if(hr)goto done;
    hr=s->services.read_string(s->services.context,item,0x1002,&w->name);if(hr<0)goto done;
    hr=s->services.read_string(s->services.context,item,0x1003,&w->full);if(hr<0)goto done;
    if(!w->name || !w->full) {hr=WA_UNEXPECTED;goto done;}
    hr=s->services.next_stream(s->services.context,w->callback,w->name,w->full,&w->stream);
    if(hr && w->stream) {(void)close_interfaces(s);block(s);return WA_UNEXPECTED;}
    if(hr) {
        /* A flatbed request has just one item and no scan has begun. */
        if(hr==WQ_SKIP_ITEM)hr=0;
        else if(hr>1)hr=WA_UNEXPECTED;
        goto done;
    }
    if(!w->stream) {hr=WA_UNEXPECTED;goto done;}
    w->stream_owned=1;
    hardware->acquiring=1;int result=s->services.capture(&w->capture,&w->request,&w->page,&w->result,progress,s);
    if(result==CP_UNKNOWN) {(void)close_interfaces(s);block(s);return WA_UNEXPECTED;}
    if(result==CP_CANCELLED)hr=1;
    else if(result==CP_OK)hr=w->callback_hr?w->callback_hr:image(s,t);
    /* A failed callback can itself be the reason for a settled cancellation.
       A device abort or transport failure is a separate acquisition result. */
    else if(result==CP_FAILED && w->callback_hr && w->callback_hr!=1 &&
            (w->result.engine_action==AC_CANCELLED || w->result.engine_action==AC_DONE))hr=w->callback_hr;
    else if(result==CP_BUSY)hr=WQ_BUSY;
    else if(result==CP_NOMEM)hr=WA_OUTOFMEMORY;
    else hr=result==CP_ARGUMENT?WA_INVALIDARG:WQ_IO;
done:
    if(s->blocked) {(void)close_interfaces(s);return WA_UNEXPECTED;}
    if(wq_close(s))return WA_UNEXPECTED;
    return hr;
}
