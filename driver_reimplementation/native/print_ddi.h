/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent, partial printer graphics DDI. Public structures have the SDK
 * layout; no HP or Windows implementation code is linked into this module.
 */
#ifndef M1136_PRINT_DDI_H
#define M1136_PRINT_DDI_H
#include <stdint.h>
#include <stddef.h>
#if defined(_WIN32)
#define PD_CALL __stdcall
#else
#define PD_CALL
#endif
struct pd_point {int32_t x,y;};
struct pd_size {int32_t cx,cy;};
struct pd_logfont {
    int32_t lfHeight,lfWidth,lfEscapement,lfOrientation,lfWeight;
    uint8_t lfItalic,lfUnderline,lfStrikeOut,lfCharSet,lfOutPrecision,
        lfClipPrecision,lfQuality,lfPitchAndFamily;
    uint16_t lfFaceName[32];
};
struct pd_devinfo {
    uint32_t flGraphicsCaps;
    struct pd_logfont lfDefaultFont,lfAnsiVarFont,lfAnsiFixFont;
    uint32_t cFonts,iDitherFormat;
    uint16_t cxDither,cyDither;
    void *hpalDefault;
    uint32_t flGraphicsCaps2;
};
struct pd_gdiinfo {
    uint32_t ulVersion,ulTechnology,ulHorzSize,ulVertSize,ulHorzRes,ulVertRes,
        cBitsPixel,cPlanes,ulNumColors,flRaster,ulLogPixelsX,ulLogPixelsY,flTextCaps,
        ulDACRed,ulDACGreen,ulDACBlue,ulAspectX,ulAspectY,ulAspectXY;
    int32_t xStyleStep,yStyleStep,denStyleStep;
    struct pd_point ptlPhysOffset;
    struct pd_size szlPhysSize;
    uint32_t ulNumPalReg;
    int32_t ciDevice[30];
    uint32_t ulDevicePelsDPI,ulPrimaryOrder,ulHTPatternSize,ulHTOutputFormat,
        flHTFlags,ulVRefresh,ulBltAlignment,ulPanningHorzRes,ulPanningVertRes,
        xPanningAlignment,yPanningAlignment,cxHTPat,cyHTPat;
    unsigned char *pHTPatA,*pHTPatB,*pHTPatC;
    uint32_t flShadeBlend,ulPhysicalPixelCharacteristics,ulPhysicalPixelGamma;
};
struct pd_surface {
    void *dhsurf,*hsurf,*dhpdev,*hdev;
    struct pd_size sizlBitmap;
    uint32_t cjBits;
    void *pvBits,*pvScan0;
    int32_t lDelta;
    uint32_t iUniq,iBitmapFormat;
    uint16_t iType,fjBitmap;
};
typedef intptr_t (PD_CALL *pd_proc)(void);
union pd_function {
    pd_proc generic;
    void *(PD_CALL *enable_pdev)(const unsigned char *,const uint16_t *,uint32_t,void **,
        uint32_t,struct pd_gdiinfo *,uint32_t,struct pd_devinfo *,void *,const uint16_t *,void *);
    void (PD_CALL *disable_pdev)(void *);
    void (PD_CALL *complete_pdev)(void *,void *);
    uint32_t (PD_CALL *reset_pdev)(void *,void *);
    void *(PD_CALL *enable_surface)(void *);
    void (PD_CALL *disable_surface)(void *);
    uint32_t (PD_CALL *start_doc)(struct pd_surface *,const uint16_t *,uint32_t);
    uint32_t (PD_CALL *end_doc)(struct pd_surface *,uint32_t);
    uint32_t (PD_CALL *start_page)(struct pd_surface *);
    uint32_t (PD_CALL *send_page)(struct pd_surface *);
};
struct pd_drvfn {uint32_t iFunc;union pd_function pfn;};
struct pd_enable_data {uint32_t iDriverVersion,c;const struct pd_drvfn *pdrvfn;};
/* Ten device/surface/document entries. GDI-managed 24bpp pages are serialized
 * into the original ZIMF raster record profile. The downstream GC interpreter,
 * drawing hooks and DEVMODE provider exports remain incomplete; not installable.
 * Callers provide accessible buffers and valid live handles, serialize each
 * PDEV, and release its associated surface before disabling it.
 */
uint32_t PD_CALL DrvEnableDriver(uint32_t,uint32_t,struct pd_enable_data *);
void PD_CALL DrvDisableDriver(void);
uint32_t PD_CALL DrvQueryDriverInfo(uint32_t,void *,uint32_t,uint32_t *);
void *PD_CALL DrvEnablePDEV(const unsigned char *,const uint16_t *,uint32_t,void **,
    uint32_t,struct pd_gdiinfo *,uint32_t,struct pd_devinfo *,void *,const uint16_t *,void *);
void PD_CALL DrvCompletePDEV(void *,void *);
void PD_CALL DrvDisablePDEV(void *);
uint32_t PD_CALL DrvResetPDEV(void *,void *);
void *PD_CALL DrvEnableSurface(void *);
void PD_CALL DrvDisableSurface(void *);
uint32_t PD_CALL DrvStartDoc(struct pd_surface *,const uint16_t *,uint32_t);
uint32_t PD_CALL DrvEndDoc(struct pd_surface *,uint32_t);
uint32_t PD_CALL DrvStartPage(struct pd_surface *);
uint32_t PD_CALL DrvSendPage(struct pd_surface *);
#endif
