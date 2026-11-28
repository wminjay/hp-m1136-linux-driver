/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_API_H
#define M1136_IMAGE_FILTER_API_H
#include "image_filter_win32.h"
struct imf_startup {uint32_t version;void *debug_callback;int32_t suppress_thread,suppress_codecs;};
struct imf_rect {int32_t x,y,width,height;};
struct imf_guid {uint32_t a;uint16_t b,c;unsigned char d[8];};
struct imf_codec {
    struct imf_guid clsid,format;const uint16_t *name,*dll,*description,*extensions,*mime;
    uint32_t flags,version,signature_count,signature_size;const unsigned char *patterns,*masks;
};
IMF_IMPORT uint32_t IMF_CALL GetLastError(void);
IMF_IMPORT void *IMF_CALL GetProcessHeap(void);
IMF_IMPORT void *IMF_CALL HeapAlloc(void *,uint32_t,size_t);
IMF_IMPORT int IMF_CALL HeapFree(void *,uint32_t,void *);
IMF_IMPORT uint32_t IMF_CALL GdiplusStartup(uintptr_t *,const struct imf_startup *,void *);
IMF_IMPORT void IMF_CALL GdiplusShutdown(uintptr_t);
IMF_IMPORT uint32_t IMF_CALL GdipCreateBitmapFromStreamICM(struct imf_stream *,void **);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageRawFormat(void *,struct imf_guid *);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageEncodersSize(uint32_t *,uint32_t *);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageEncoders(uint32_t,uint32_t,struct imf_codec *);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageWidth(void *,uint32_t *);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageHeight(void *,uint32_t *);
IMF_IMPORT uint32_t IMF_CALL GdipGetImagePixelFormat(void *,int32_t *);
IMF_IMPORT uint32_t IMF_CALL GdipCreateBitmapFromScan0(int32_t,int32_t,int32_t,int32_t,void *,void **);
IMF_IMPORT uint32_t IMF_CALL GdipGetImageGraphicsContext(void *,void **);
IMF_IMPORT uint32_t IMF_CALL GdipCreateImageAttributes(void **);
IMF_IMPORT uint32_t IMF_CALL GdipTranslateWorldTransform(void *,float,float,uint32_t);
IMF_IMPORT uint32_t IMF_CALL GdipRotateWorldTransform(void *,float,uint32_t);
IMF_IMPORT uint32_t IMF_CALL GdipSetImageAttributesColorMatrix(void *,uint32_t,int32_t,const float *,const float *,uint32_t);
IMF_IMPORT uint32_t IMF_CALL GdipDrawImageRectRectI(void *,void *,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t,int32_t,uint32_t,void *,void *,void *);
IMF_IMPORT uint32_t IMF_CALL GdipImageRotateFlip(void *,uint32_t);
IMF_IMPORT uint32_t IMF_CALL GdipBitmapLockBits(void *,const struct imf_rect *,uint32_t,int32_t,struct imf_bitmap_data *);
IMF_IMPORT uint32_t IMF_CALL GdipBitmapUnlockBits(void *,struct imf_bitmap_data *);
IMF_IMPORT uint32_t IMF_CALL GdipDeleteGraphics(void *);
IMF_IMPORT uint32_t IMF_CALL GdipDisposeImageAttributes(void *);
IMF_IMPORT uint32_t IMF_CALL GdipDisposeImage(void *);
_Static_assert(sizeof(struct imf_startup)==(sizeof(void *)==4?16:24),"GDI+ startup ABI");
_Static_assert(sizeof(struct imf_bitmap_data)==16+2*sizeof(void *) && offsetof(struct imf_bitmap_data,scan0)==16,"GDI+ bitmap ABI");
_Static_assert(sizeof(struct imf_codec)==(sizeof(void *)==4?76:104) && offsetof(struct imf_codec,format)==16,"GDI+ codec ABI");
_Static_assert(sizeof(struct imf_stream_vtable)==14*sizeof(void *) && offsetof(struct imf_stream_vtable,write)==4*sizeof(void *) && offsetof(struct imf_stream_vtable,seek)==5*sizeof(void *),"IStream ABI");
#endif
