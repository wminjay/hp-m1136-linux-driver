/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#define PD_MAGIC UINT32_C(0x50445250)
struct pd_device {
    uint32_t magic,closing,surface_failed;
    struct pd_services services;
    struct pd_config config;
    void *printer,*hdev,*palette,*surface,*patterns[6];
    unsigned char *devmode;
    uint16_t *address;
    uint32_t address_bytes;
    unsigned char hatch[6][32];
    struct pd_document *document;
};
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static uint32_t le16(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8;}
static uint32_t le32(const unsigned char *p) {return le16(p)|le16(p+2)<<16;}
static uint32_t minimum(uint32_t a,uint32_t b) {return a<b?a:b;}
static int readable(const void *p,uint32_t n) {return !n||(p&&(uintptr_t)p<=UINTPTR_MAX-n);}
static int overlaps(const void *a,uint32_t an,const void *b,uint32_t bn) {return an&&bn&&(uintptr_t)a<(uintptr_t)b+bn&&(uintptr_t)b<(uintptr_t)a+an;}
static struct pd_device *device(void *p) {struct pd_device *d=p;return d&&d->magic==PD_MAGIC?d:NULL;}
uint32_t pd_parse_devmode(const unsigned char *p,uint32_t bytes,uint32_t extra_flags,struct pd_config *out) {
    if(!readable(p,bytes)||bytes<72||!readable(out,sizeof(*out))||overlaps(p,bytes,out,sizeof(*out)))return 0;
    uint32_t size=le16(p+68),extra=le16(p+70);
    if(size<88||size>bytes||extra>bytes-size||extra<0x178)return 0;
    const unsigned char *priv=p+size;uint32_t offset=le32(priv+0x174);
    if(offset<0x178||offset>extra||extra-offset<0x130)return 0;
    const unsigned char *ext=priv+offset;uint32_t marker=le32(ext);
    if(marker<0x400||marker>=0x799)return 0;
    struct pd_config c;zero(&c,sizeof(c));struct pd_gdiinfo *g=&c.caps;
    c.flags=le32(priv+0xa0)|extra_flags;c.marker=marker;c.kind=le32(ext+0xb0);
    c.width=le32(ext+0x104);c.height=le32(ext+0x108);c.dpi_x=le32(ext+0x11c);c.dpi_y=le32(ext+0x120);
    uint32_t copies=le16(p+86);c.copies=copies<32768?(int32_t)copies:(int32_t)copies-65536;
    c.dm_bytes=size+extra;c.private_offset=offset;
    uint64_t row=((uint64_t)c.width*3+3)&~UINT64_C(3);
    if(!c.width||!c.height||c.height>INT32_MAX||row>INT32_MAX||row*c.height>UINT32_MAX||
       !c.dpi_x||c.dpi_x>65535||!c.dpi_y||c.dpi_y>65535)return 0;
    g->ulVersion=0x400;g->ulTechnology=2;
    g->ulHorzSize=le32(ext+0xfc);g->ulVertSize=le32(ext+0x100);
    g->ulHorzRes=c.width;g->ulVertRes=c.height;g->cPlanes=1;
    g->cBitsPixel=c.flags&1?1:8;g->ulNumColors=c.flags&1?2:256;
    if(!(c.flags&1)&&(le32(ext+0x44)>1||le32(ext+0x48)||le32(ext+0x68))) {g->cBitsPixel=24;g->ulNumColors=2048;}
    g->ulLogPixelsX=c.dpi_x;g->ulLogPixelsY=c.dpi_y;g->flTextCaps=0x39f7;
    g->ulAspectX=le32(ext+0x124);g->ulAspectY=le32(ext+0x128);g->ulAspectXY=le32(ext+0x12c);
    g->xStyleStep=g->yStyleStep=1;g->denStyleStep=(int32_t)(c.dpi_x/25);
    g->ptlPhysOffset=(struct pd_point){(int32_t)le32(ext+0x114),(int32_t)le32(ext+0x118)};
    g->szlPhysSize=(struct pd_size){(int32_t)le32(ext+0x10c),(int32_t)le32(ext+0x110)};
    copy(out,&c,sizeof(c));return 1;
}
static void font(struct pd_logfont *f,const char *name,uint32_t dpi,uint8_t family) {
    zero(f,sizeof(*f));f->lfHeight=-(int32_t)((dpi*10+36)/72);f->lfWeight=400;f->lfPitchAndFamily=family;
    for(uint32_t i=0;name[i]&&i<31;i++)f->lfFaceName[i]=(unsigned char)name[i];
}
static void devinfo(struct pd_devinfo *i,const struct pd_config *c,void *palette) {
    zero(i,sizeof(*i));i->flGraphicsCaps=c->flags&0x8000?0x201e:0x201c;
    font(&i->lfDefaultFont,"Courier",c->dpi_y,0x31);
    i->lfAnsiVarFont=i->lfDefaultFont;i->lfAnsiFixFont=i->lfDefaultFont;
    static const uint16_t arial[]={'A','r','i','a','l',0};copy(i->lfAnsiVarFont.lfFaceName,arial,sizeof(arial));
    i->lfAnsiVarFont.lfPitchAndFamily=0x22;i->iDitherFormat=5;i->hpalDefault=palette;
    /* Compressed-image source hooks are not advertised until implemented. */
}
static void release(struct pd_device *d,void *p) {if(p)d->services.release(d->services.context,p);}
uint32_t pd_dispose(void *handle) {
    struct pd_device *d=device(handle);if(!d)return 0;d->closing=1;
    if(d->document) {pd_doc_delete(d->document);d->document=NULL;}
    if(d->surface) {if(!d->services.delete_surface(d->services.context,d->surface))return 0;d->surface=NULL;}
    for(uint32_t i=0;i<6;i++)if(d->patterns[i]) {if(!d->services.delete_surface(d->services.context,d->patterns[i]))return 0;d->patterns[i]=NULL;}
    if(d->palette) {if(!d->services.delete_palette(d->services.context,d->palette))return 0;d->palette=NULL;}
    struct pd_services s=d->services;release(d,d->devmode);release(d,d->address);d->magic=0;s.release(s.context,d);return 1;
}
static uint32_t address_size(const uint16_t *text) {
    if(!text)return 2;
    for(uint32_t i=0;i<32767;i++)if(!text[i])return (i+1)*2;
    return 0;
}
void *PD_CALL DrvEnablePDEV(const unsigned char *dm,const uint16_t *address,uint32_t count,void **patterns,
    uint32_t cap_bytes,struct pd_gdiinfo *caps,uint32_t info_bytes,struct pd_devinfo *info,
    void *initial_hdev,const uint16_t *name,void *printer) {
    (void)initial_hdev;(void)name;
    if(!readable(dm,72)||count>UINT32_MAX/sizeof(void *))return NULL;
    uint32_t dm_bytes=le16(dm+68)+le16(dm+70),cb=minimum(cap_bytes,sizeof(*caps)),ib=minimum(info_bytes,sizeof(*info));
    uint32_t pb=count*sizeof(void *),ab=address_size(address);
    if(!ab||!readable(dm,dm_bytes)||!readable(caps,cb)||!readable(info,ib)||!readable(patterns,pb)||
       overlaps(caps,cb,info,ib)||overlaps(caps,cb,patterns,pb)||overlaps(info,ib,patterns,pb)||
       overlaps(dm,dm_bytes,caps,cb)||overlaps(dm,dm_bytes,info,ib)||overlaps(dm,dm_bytes,patterns,pb)||
       overlaps(address,address?ab:0,caps,cb)||overlaps(address,address?ab:0,info,ib)||overlaps(address,address?ab:0,patterns,pb))return NULL;
    const struct pd_services *s=pd_default_services();struct pd_config config;
    if(!s||!s->allocate||!s->release||!s->create_palette||!s->delete_palette||!s->create_bitmap||!s->associate_surface||!s->delete_surface)return NULL;
    if(!pd_parse_devmode(dm,dm_bytes,0,&config))return NULL;
    if(s->query_flags&&!pd_parse_devmode(dm,dm_bytes,s->query_flags(s->context,printer),&config))return NULL;
    struct pd_device *d=s->allocate(s->context,sizeof(*d));if(!d)return NULL;zero(d,sizeof(*d));d->magic=PD_MAGIC;d->services=*s;d->config=config;d->printer=printer;
    d->devmode=s->allocate(s->context,dm_bytes);d->address=s->allocate(s->context,ab);d->address_bytes=ab;
    if(!d->devmode||!d->address) {pd_dispose(d);return NULL;}
    copy(d->devmode,dm,dm_bytes);if(address)copy(d->address,address,ab);else zero(d->address,ab);
    d->palette=s->create_palette(s->context);if(!d->palette) {pd_dispose(d);return NULL;}
    for(uint32_t i=0;i<minimum(count,6);i++) {
        for(uint32_t y=0;y<8;y++)d->hatch[i][y*4]=255;
        for(uint32_t y=0;y<8;y++)for(uint32_t x=0;x<8;x++) {
            uint32_t on=i==0?y==0:i==1?x==0:i==2?x+y==7:i==3?x==y:i==4?x==0||y==0:x==y||x+y==7;
            if(on)d->hatch[i][y*4]&=(unsigned char)~(128u>>x);
        }
        d->patterns[i]=s->create_bitmap(s->context,(struct pd_size){8,8},4,1,1,d->hatch[i]);
        if(!d->patterns[i]) {pd_dispose(d);return NULL;}
    }
    struct pd_devinfo di;devinfo(&di,&config,d->palette);
    copy(caps,&config.caps,cb);copy(info,&di,ib);zero(patterns,pb);
    for(uint32_t i=0;i<minimum(count,6);i++)patterns[i]=d->patterns[i];
    return d;
}
void PD_CALL DrvCompletePDEV(void *handle,void *hdev) {
    struct pd_device *d=device(handle);if(d&&!d->closing&&!d->surface)d->hdev=hdev;
}
void *PD_CALL DrvEnableSurface(void *handle) {
    struct pd_device *d=device(handle);if(!d||d->closing||d->surface_failed||!d->hdev)return NULL;
    if(d->surface)return d->surface;
    struct pd_services *s=&d->services;int32_t stride=(int32_t)(((uint64_t)d->config.width*3+3)&~UINT64_C(3));
    void *h=s->create_bitmap(s->context,(struct pd_size){(int32_t)d->config.width,(int32_t)d->config.height},stride,5,1,NULL);
    if(!h)return NULL;
    if(!s->associate_surface(s->context,h,d->hdev,0)) {
        if(!s->delete_surface(s->context,h)) {d->surface=h;d->surface_failed=1;}
        return NULL;
    }
    d->surface=h;return h;
}
void PD_CALL DrvDisableSurface(void *handle) {
    struct pd_device *d=device(handle);if(d&&d->surface&&d->services.delete_surface(d->services.context,d->surface)) {d->surface=NULL;d->surface_failed=0;}
}
void PD_CALL DrvDisablePDEV(void *handle) {(void)pd_dispose(handle);}
uint32_t PD_CALL DrvResetPDEV(void *old_handle,void *new_handle) {
    struct pd_device *old=device(old_handle),*next=device(new_handle);
    if(!old||!next||old->closing||next->closing)return 0;
    if(old==next)return 1;
    if(next->document)return 0;
    uint16_t *inherited_address=NULL;
    if(!next->address[0]&&old->address[0]) {
        inherited_address=next->services.allocate(next->services.context,old->address_bytes);
        if(!inherited_address)return 0;
        copy(inherited_address,old->address,old->address_bytes);
    }
    if(old->document) {
        uint32_t prefix=le16(next->devmode+68)+next->config.private_offset;
        if(!pd_doc_reset(old->document,next->devmode,prefix)) {
            release(next,inherited_address);
            return 0;
        }
        next->document=old->document;old->document=NULL;
    }
    if(inherited_address) {
        release(next,next->address);
        next->address=inherited_address;
        next->address_bytes=old->address_bytes;
    }
    return 1;
}
static struct pd_device *surface_device(struct pd_surface *s) {
    struct pd_device *d=s?device(s->dhpdev):NULL;
    return d&&!d->closing?d:NULL;
}
static uint32_t ddi_error(struct pd_device *d,uint32_t error) {
    const struct pd_services *services=d?&d->services:pd_default_services();
    if(services&&services->set_error)services->set_error(services->context,error);
    return 0;
}
uint32_t PD_CALL DrvStartDoc(struct pd_surface *s,const uint16_t *title,uint32_t job_id) {
    (void)job_id;struct pd_device *d=surface_device(s);if(!d)return ddi_error(NULL,87);
    if(d->document)return pd_doc_ready(d->document)?1:ddi_error(d,29);
    if(!d->services.write)return ddi_error(d,50);
    if(d->address[0]=='\\'&&d->address[1]=='\\')return ddi_error(d,50);
    if(d->services.begin_document&&!d->services.begin_document(d->services.context,d->printer))return 0;
    d->document=pd_doc_start(&d->services,d->printer,d->devmode,le16(d->devmode+68)+d->config.private_offset,d->address,title,s);
    return pd_doc_ready(d->document);
}
uint32_t PD_CALL DrvStartPage(struct pd_surface *s) {
    struct pd_device *d=surface_device(s);
    if(!d||!d->document||!d->surface||d->surface_failed||s->hsurf!=d->surface||
       s->sizlBitmap.cx!=(int32_t)d->config.width||s->sizlBitmap.cy!=(int32_t)d->config.height)return ddi_error(d,87);
    return pd_doc_page_start(d->document,s);
}
uint32_t PD_CALL DrvSendPage(struct pd_surface *s) {
    struct pd_device *d=surface_device(s);
    if(!d||!d->document||!d->surface||d->surface_failed||s->hsurf!=d->surface||
       s->sizlBitmap.cx!=(int32_t)d->config.width||s->sizlBitmap.cy!=(int32_t)d->config.height)return ddi_error(d,87);
    return pd_doc_send(d->document,s);
}
uint32_t PD_CALL DrvEndDoc(struct pd_surface *s,uint32_t flags) {
    struct pd_device *d=surface_device(s);if(!d||!d->document||flags>1)return ddi_error(d,87);
    uint32_t result=pd_doc_finish(d->document,flags&1,s);pd_doc_delete(d->document);d->document=NULL;return result;
}
uint32_t pd_read_config(void *handle,struct pd_config *out) {
    struct pd_device *d=device(handle);if(!d||d->closing||!out)return 0;copy(out,&d->config,sizeof(*out));return 1;
}
static const struct pd_drvfn functions[]={
    {0,{.enable_pdev=DrvEnablePDEV}},{2,{.disable_pdev=DrvDisablePDEV}},{1,{.complete_pdev=DrvCompletePDEV}},
    {7,{.reset_pdev=DrvResetPDEV}},{3,{.enable_surface=DrvEnableSurface}},{4,{.disable_surface=DrvDisableSurface}},
    {35,{.start_doc=DrvStartDoc}},{34,{.end_doc=DrvEndDoc}},{33,{.start_page=DrvStartPage}},{32,{.send_page=DrvSendPage}}
};
uint32_t PD_CALL DrvEnableDriver(uint32_t version,uint32_t size,struct pd_enable_data *data) {
    (void)version;if(!data||size<sizeof(*data))return 0;
    data->iDriverVersion=0x30000;data->c=sizeof(functions)/sizeof(functions[0]);data->pdrvfn=functions;return 1;
}
void PD_CALL DrvDisableDriver(void) {}
uint32_t PD_CALL DrvQueryDriverInfo(uint32_t mode,void *data,uint32_t size,uint32_t *needed) {
    if(mode!=1)return 0;
    uint32_t result=data&&size>=4;
    if(result) {const uint32_t usermode=1;copy(data,&usermode,4);}
    if(needed)*needed=4;
    return result;
}
