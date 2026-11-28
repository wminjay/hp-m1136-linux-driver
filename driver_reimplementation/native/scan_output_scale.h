/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_OUTPUT_SCALE_H
#define M1136_SCAN_OUTPUT_SCALE_H
#include "twain_core.h"
/* Original final-only ApplyScaling dimension decision. Percent and requested
 * DPI form one factor, with binary64 stores and the original strict .001
 * tolerance. Source DPI is the observed bitmap resolution. The caller applies
 * Size(...,4) once, before the ordered spatial/color loop. Preview skips it.
 * Positive percent is not restricted to the seven original UI presets.
 * Bounded driver dimensions are 1..65535; invalid/oversized output is atomic.
 * No allocation, pixel access, I/O, CRT or floating-control-word changes.
 * Internal inline implementation also serves the pre-I/O memory estimate.
 */
struct os_extent {uint32_t width,height,resize;};
static inline double os_stored(double v) {volatile double out=v;return out;}
static inline uint32_t os_truncate(double value) {
    uint64_t bits=0;unsigned char *out=(unsigned char *)&bits;
    const unsigned char *in=(const unsigned char *)&value;
    for(unsigned i=0;i<8;i++)out[i]=in[i];
    uint32_t high=(uint32_t)(bits>>32);int exponent=(int)((high>>20)&2047)-1023;
    if(exponent<0)return 0;
    return ((high&0xfffff)|0x100000)>>(20-exponent);
}
static inline uint16_t os_plan(uint32_t sw,uint32_t sh,uint32_t source_dpi,
    uint32_t output_dpi,int32_t percent,struct os_extent *out) {
    if(!out || (uintptr_t)out>UINTPTR_MAX-sizeof(*out) || !sw || sw>65535 ||
       !sh || sh>65535 || !source_dpi || source_dpi>32767 || !output_dpi ||
       output_dpi>32767 || percent<=0)return TWC_CC_BADVALUE;
    double factor=os_stored(os_stored(os_stored((double)percent/100.0)*output_dpi)/source_dpi);
    double distance=os_stored(factor-1.0);if(distance<0)distance=-distance;
    struct os_extent result={sw,sh,0};
    if(distance>=0.001) {
        double width=os_stored(sw*factor),height=os_stored(sh*factor);
        if(width>=65535.5 || height>=65535.5)return TWC_CC_LOWMEMORY;
        result.width=os_truncate(width);result.height=os_truncate(height);
        if(os_stored(width-result.width)>=0.5)result.width++;
        if(os_stored(height-result.height)>=0.5)result.height++;
        if(!result.width || !result.height)return TWC_CC_BADVALUE;
        result.resize=1;
    }
    *out=result;return 0;
}
#endif
