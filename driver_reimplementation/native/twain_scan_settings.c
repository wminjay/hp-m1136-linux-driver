/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_scan_settings.h"
#include "scan_output_scale.h"
#if defined(_WIN32)
/* Coalesce with the existing resampler marker in bound builds. */
__declspec(selectany) int _fltused=0;
#endif
#include <stddef.h>
#include "scan_edit_order.h"
static const uint16_t resolutions[]={75,100,150,200,300,600,1200,2400,4800,9600,19200};
static void copy(void *d,const void *s,size_t n) {unsigned char *a=d;const unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];}
static uint32_t fixed_item(uint16_t whole) {struct tw_fix value={(int16_t)whole,0};uint32_t raw;copy(&raw,&value,4);return raw;}
static struct tw_fix from_fraction(uint32_t product,uint32_t denominator) {
    uint32_t whole=product/denominator,fraction=(product%denominator)*65536;
    uint32_t raw=whole*65536+fraction/denominator+1;
    /* FloatToFix adds .5 before its rounding helper. That helper truncates
     * to 64 bits but reloads only the unsigned low 32 bits for its fraction
     * comparison. At 65536 whole units it therefore always increments the
     * already half-up truncated result. Preserve the extra LSB at wrap. */
    if(whole>=65536 && fraction%denominator>=denominator/2)raw++;
    struct tw_fix value={(int16_t)(raw>>16),(uint16_t)raw};return value;
}
static struct tw_fix from_scaled(uint32_t integral,uint32_t multiplier) {
    return from_fraction(integral*multiplier,1000);
}
uint32_t tw_scan_mils_item(uint32_t mils) {struct tw_fix value=from_scaled(mils,1);uint32_t raw;copy(&raw,&value,4);return raw;}
static int to_mils(struct tw_fix value,uint32_t *out) {
    if(value.whole<0) {
        /* Native conversion truncates negative sub-mil coordinates toward
         * zero. Preserve that accepted boundary before rectangle validation. */
        if(value.whole==-1 && (65536u-value.fraction)*1000u<65536u) {*out=0;return 1;}
        return 0;
    }
    if(value.whole>12)return 0;
    uint32_t raw=(uint32_t)value.whole*65536+value.fraction;
    *out=(raw*1000+32768)/65536;return 1;
}
static struct tw_fix from_ratio(uint32_t mils,uint32_t multiplier,uint32_t divisor) {
    /* All public callers bound mils <=11690, multiplier <=19200 and divisor
     * is 1 or 50. Split the product to avoid a 64-bit division dependency. */
    return from_fraction(mils*multiplier,1000*divisor);
}
static struct tw_fix raw_unit_value(uint32_t mils,uint16_t unit,uint16_t dpi) {
    /* ConvertPixelToCurrentUnits first interprets signed stored coordinates
     * as unsigned32. Execute its binary64 operations, then FloatToFix's
     * truncate-to64/reload-low32 rounding. Extract the low32 integer bits
     * explicitly, avoiding out-of-range casts and a freestanding CRT helper. */
    volatile double value=(double)mils;
    if(unit==1)value=value*2.54;
    else if(unit==2)value=value*72.0;
    else if(unit==3)value=value*(double)dpi;
    else if(unit!=0)return (struct tw_fix){0,0};
    value=value/1000.0;
    value=value*65536.0;
    value=value+0.5;
    double scaled=value;uint32_t bits[2];copy(bits,&scaled,8);
    int exponent=(int)((bits[1]>>20)&2047)-1023;
    uint32_t whole=0,high=(bits[1]&0xfffff)|0x100000;
    if(exponent>=52)whole=bits[0]<<(exponent-52);
    else if(exponent>20)whole=(bits[0]>>(52-exponent))|(high<<(exponent-20));
    else if(exponent>=0)whole=high>>(20-exponent);
    if(scaled-(double)whole>=0.5)whole++;
    return (struct tw_fix){(int16_t)(whole>>16),(uint16_t)whole};
}
static struct tw_fix unit_value(const struct tw_source *s,uint32_t mils,int physical) {
    if(!physical && mils>11690)return raw_unit_value(mils,s->units,s->profile.x_dpi);
    switch(s->units) {
    case 0:return from_ratio(mils,1,1);
    case 1:return from_ratio(mils,127,50);
    case 2:return from_ratio(mils,physical?6:72,1);
    case 3:return from_ratio(mils,physical?72:s->profile.x_dpi,1);
    case 4:if(physical)return from_ratio(mils,1440,1);break;
    case 5:if(physical)return from_ratio(mils,s->profile.x_dpi,1);break;
    }
    /* Acquired layout helpers return raw {0,0} for units 4/5. */
    return (struct tw_fix){0,0};
}
uint32_t tw_scan_physical_item(const struct tw_source *s,uint16_t cap) {
    return cap==0x1111?s->physical_width:s->physical_height;
}
void tw_scan_refresh_physical(struct tw_source *s) {
    struct tw_fix width=unit_value(s,8500,1),height=unit_value(s,11690,1);
    copy(&s->physical_width,&width,4);copy(&s->physical_height,&height,4);
}
static int unit_mils(const struct tw_source *s,struct tw_fix value,uint32_t *out) {
    uint32_t multiplier=1000,divisor=1;
    switch(s->units) {
    case 0:return to_mils(value,out);
    case 1:multiplier=50000;divisor=127;break;
    case 2:divisor=72;break;
    /* Original 0x100174e5 uses 100.0, whereas the GET helper uses 1000.0.
     * Preserve that tenfold asymmetry rather than silently normalizing it. */
    case 3:multiplier=100;divisor=s->profile.x_dpi;break;
    case 4:case 5:*out=0;return 1;
    default:return 0;
    }
    if(!divisor)return 0;
    int negative=value.whole<0;
    uint32_t whole,fraction=value.fraction;
    if(negative) {
        whole=(uint32_t)-(int32_t)value.whole;
        if(fraction) {whole--;fraction=65536-fraction;}
    } else whole=(uint16_t)value.whole;
    uint32_t numerator=whole*multiplier;
    uint32_t remainder=(numerator%divisor)*65536+fraction*multiplier;
    uint32_t denominator=divisor*65536;
    uint32_t result=numerator/divisor+remainder/denominator;
    /* Native negative conversion truncates towards zero. Only a result of
     * zero can be a valid nonnegative flatbed coordinate. */
    if(negative) {if(result)return 0;*out=0;return 1;}
    *out=result+(remainder%denominator>=denominator/2);return 1;
}
static void unit_frame(const struct tw_source *s,struct tw_frame *frame,struct tw_rect_mils roi) {
    frame->left=unit_value(s,roi.left,0);frame->top=unit_value(s,roi.top,0);
    frame->right=unit_value(s,roi.right,0);frame->bottom=unit_value(s,roi.bottom,0);
}
static int resolution_index(uint16_t dpi) {
    for(unsigned i=0;i<sizeof(resolutions)/sizeof(resolutions[0]);i++)if(resolutions[i]==dpi)return (int)i;
    return -1;
}
int tw_source_enable_scan_settings(struct tw_source *s) {
    if(!s || s->state!=3 || s->owner || s->configurable || s->held || s->uncertain ||
       s->profile.pixel_type>3 || s->profile.x_dpi!=s->profile.y_dpi ||
       resolution_index(s->profile.x_dpi)<0)return 0;
    s->configurable=1;s->defaults=s->profile;s->xfer_mech=0;s->units=0;s->brightness=0;s->units_default_container=5;
    s->bit_depth=s->profile.pixel_type==0?1:s->profile.pixel_type==2?24:8;
    s->xfer_count=-1;tw_scan_refresh_physical(s);
    const struct tw_rect_mils full={0,0,8500,11690};s->scan_roi=full;return 1;
}
int tw_scan_cap_enumeration(const struct tw_source *s,uint16_t cap,uint16_t *type,uint32_t *values,
    uint32_t *count,uint32_t *current,uint32_t *default_index) {
    if(!s->configurable)return 0;
    if(cap==0x102) {
        *type=1;for(uint32_t i=0;i<6;i++)values[i]=i;
        *count=6;*current=s->units;*default_index=0;return 1;
    }
    if(cap==0x101) {
        *type=1;values[0]=0;values[1]=1;values[2]=2;values[3]=3;*count=4;*current=s->profile.pixel_type;*default_index=2;return 1;
    }
    if(cap==0x112b) {
        *type=1;values[0]=1;values[1]=8;values[2]=24;*count=3;
        *current=s->bit_depth==1?0:s->bit_depth==8?1:2;
        *default_index=2;return 1;
    }
    if(cap==0x103) {
        *type=1;values[0]=0;values[1]=s->file_enabled?1:2;values[2]=2;*count=s->file_enabled?3:2;
        *current=s->file_enabled?s->xfer_mech:s->xfer_mech==2?1:0;*default_index=0;return 1;
    }
    if(cap==0x110c && s->file_enabled) {
        *type=1;values[0]=2;*count=1;*current=*default_index=0;return 1;
    }
    if(cap==0x100) {
        *type=1;values[0]=0;*count=1;*current=*default_index=0;return 1;
    }
    if(cap==0x1118 || cap==0x1119) {
        *type=7;*count=sizeof(resolutions)/sizeof(resolutions[0]);*current=(uint32_t)resolution_index(cap==0x1118?s->profile.x_dpi:s->profile.y_dpi);*default_index=2;
        for(unsigned i=0;i<*count;i++)values[i]=fixed_item(resolutions[i]);
        return 1;
    }
    return 0;
}
uint16_t tw_scan_cap_set(struct tw_source *s,uint16_t cap,uint16_t type,uint32_t item) {
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    if(cap==0x102) {
        /* The acquired ONEVALUE helper ignores ItemType and uses low 16 bits.
         * Callers of this typed helper supply 1 or 4; container decoding below
         * preserves the separate, original untyped ONEVALUE behavior. */
        if((type!=1 && type!=4) || (uint16_t)item>5)return TWC_CC_BADVALUE;
        s->units=(uint16_t)item;return 0;
    }
    if(cap==0x101) {
        if(type!=4 || (uint16_t)item>3)return TWC_CC_BADVALUE;
        /* TWAIN HandleSetPixelType calls the slot setter, not the UI helper
         * that also updates bit depth. These two slots can disagree. */
        s->profile.pixel_type=(uint16_t)item;return 0;
    }
    if(cap==0x112b) {
        if(type!=4 || (item!=1 && item!=8 && item!=24))return TWC_CC_BADVALUE;
        if(item==24)s->profile.pixel_type=2;
        else {s->bit_depth=(uint16_t)item;if(item==1)s->profile.pixel_type=0;}
        return 0;
    }
    if(cap==0x103) {
        if(type!=4 || ((uint16_t)item!=0 && (uint16_t)item!=2 && ((uint16_t)item!=1 || !s->file_enabled)))return TWC_CC_BADVALUE;
        s->xfer_mech=(uint16_t)item;return 0;
    }
    if(cap==0x100 || cap==0x110c || cap==0x111c) {
        uint16_t expected=cap==0x100?0:cap==0x110c?2:1;
        return type==4 && (uint16_t)item==expected?0:TWC_CC_BADVALUE;
    }
    if(cap==0x1118 || cap==0x1119) {
        struct tw_fix value;copy(&value,&item,4);
        if(type!=7 || value.fraction || value.whole<=0 || resolution_index((uint16_t)value.whole)<0)return TWC_CC_BADVALUE;
        s->profile.x_dpi=s->profile.y_dpi=(uint16_t)value.whole;return 0;
    }
    return TWC_CC_CAPUNSUPPORTED;
}
uint16_t tw_scan_cap_reset(struct tw_source *s,uint16_t cap) {
    if(cap==0x101)s->profile.pixel_type=2;
    else if(cap==0x112b)s->bit_depth=24;
    else if(cap==0x103)s->xfer_mech=0;
    else if(cap==0x1118)s->profile.x_dpi=150;
    else if(cap==0x1119)s->profile.y_dpi=150;
    else if(cap==0x100 || cap==0x110c) { /* the only implemented selections */ }
    else return TWC_CC_CAPUNSUPPORTED;
    return 0;
}
static uint16_t integer_container(struct tw_source *s,const struct tw_capability *c,int32_t *out) {
    if(!c || !c->handle || (c->container!=4 && c->container!=5) ||
       !s->backend.lock || !s->backend.unlock)return TWC_CC_BADVALUE;
    const unsigned char *p=s->backend.lock(s->backend.context,c->handle);
    if(!p)return TWC_CC_LOWMEMORY;
    int32_t item=0;int valid=1;
    if(c->container==5)copy(&item,p+2,4);
    else {
        uint16_t type;uint32_t count,current;copy(&type,p,2);copy(&count,p+2,4);copy(&current,p+6,4);
        uint32_t size=(type==1 || type==4)?2:(type==0 || type==3)?1:0;
        if(!size || !count || count>40/size || current>=count)valid=0;
        else if(size==2) {int16_t value;copy(&value,p+14+2*current,2);item=value;}
        else item=(int8_t)p[14+current];
    }
    s->backend.unlock(s->backend.context,c->handle);
    if(!valid)return TWC_CC_BADVALUE;
    *out=item;return 0;
}
uint16_t tw_scan_units_container(struct tw_source *s,const struct tw_capability *c) {
    int32_t item;uint16_t cc=integer_container(s,c,&item);
    return cc?cc:tw_scan_cap_set(s,0x102,1,(uint32_t)item);
}
uint16_t tw_scan_indicators_container(struct tw_source *s,const struct tw_capability *c) {
    /* The original uses only its ONEVALUE reader, ignores ItemType and
     * reports success without a condition or state change on decode failure. */
    if(!c || c->container!=5 || !c->handle || !s->backend.lock || !s->backend.unlock)return 0;
    const unsigned char *p=s->backend.lock(s->backend.context,c->handle);if(!p)return 0;
    uint32_t item;copy(&item,p+2,4);s->backend.unlock(s->backend.context,c->handle);
    s->indicators=item!=0;return 0;
}
uint16_t tw_scan_brightness_container(struct tw_source *s,const struct tw_capability *c) {
    if(!s->configurable)return TWC_CC_CAPUNSUPPORTED;
    int32_t item;uint16_t cc=integer_container(s,c,&item);if(cc)return cc;
    if(item < -1000 || item > 1000)return TWC_CC_BADVALUE;
    uint16_t result=te_set(&s->edits,2,item,0);if(result)return result;s->brightness=(int16_t)item;return 0;
}
uint16_t tw_scan_selection_container(struct tw_source *s,const struct tw_capability *c) {
    int32_t item;uint16_t cc=integer_container(s,c,&item);if(cc)return cc;
    /* Bit-depth validates the full 32-bit ONEVALUE. Other integer capability
     * setters consume the low signed word of the decoded value. */
    return tw_scan_cap_set(s,c->cap,4,(uint32_t)item);
}
uint16_t tw_scan_resolution_container(struct tw_source *s,const struct tw_capability *c) {
    if(!c || !c->handle || (c->container!=4 && c->container!=5) ||
       !s->backend.lock || !s->backend.unlock)return TWC_CC_BADVALUE;
    const unsigned char *p=s->backend.lock(s->backend.context,c->handle);
    if(!p)return TWC_CC_LOWMEMORY;
    uint32_t item=0;int valid=1;
    if(c->container==5)copy(&item,p+2,4); /* original ignores ItemType */
    else {
        uint16_t type;uint32_t count,current;copy(&type,p,2);copy(&count,p+2,4);copy(&current,p+6,4);
        if(type!=7 || !count || count>10 || current>=count)valid=0;
        /* Acquired code advances CurrentIndex by TWO bytes for FIX32. Keep
         * this observable quirk, with bounded counts and indices. */
        else copy(&item,p+14+2*current,4);
    }
    s->backend.unlock(s->backend.context,c->handle);
    return valid?tw_scan_cap_set(s,c->cap,7,item):TWC_CC_BADVALUE;
}
uint16_t tw_scan_count_container(struct tw_source *s,const struct tw_capability *c) {
    /* CtrlCapabilitySet ignores failure of its ONEVALUE reader for this cap,
     * returning success with the previous count even for another container. */
    if(!c || c->container!=5 || !c->handle || !s->backend.lock || !s->backend.unlock)return 0;
    const unsigned char *p=s->backend.lock(s->backend.context,c->handle);
    if(!p)return 0;
    int32_t item;copy(&item,p+2,4);s->backend.unlock(s->backend.context,c->handle);
    if(item>=-1 && item<=1)s->xfer_count=(int16_t)item;
    return 0; /* unsupported counts are ignored with success */
}
uint16_t tw_scan_units_application_container(const uint16_t *path,uint32_t length) {
    if(!path || !length || length>=260)return 5;
    uint32_t end=0,start=0;
    while(end<length && path[end])end++;
    uint32_t drive=(end>=2 && path[1]==':')?2:0;start=drive;
    for(uint32_t i=start;i<end;i++)if(path[i]=='/' || path[i]=='\\')start=i+1;
    uint32_t stem=end;
    for(uint32_t i=start;i<end;i++)if(path[i]=='.')stem=i;
    if(start-drive>=256 || stem-start>=256 || end-stem>=256)return 5;
    static const char *const prefixes[]={"winword","excel","infopath","msaccess","mspub","outlook","powerpnt"};
    for(unsigned i=0;i<sizeof(prefixes)/sizeof(*prefixes);i++) {
        uint32_t j=0;const char *prefix=prefixes[i];
        for(;prefix[j] && start+j<stem;j++) {
            uint16_t c=path[start+j];if(c>='A' && c<='Z')c=(uint16_t)(c+('a'-'A'));
            if(c!=(unsigned char)prefix[j])break;
        }
        if(!prefix[j])return 4;
    }
    return 5;
}
static void layout_frame(struct tw_frame *frame,struct tw_rect_mils roi,uint32_t multiplier) {
    frame->left=from_scaled(roi.left,multiplier);frame->top=from_scaled(roi.top,multiplier);
    frame->right=from_scaled(roi.right,multiplier);frame->bottom=from_scaled(roi.bottom,multiplier);
}
uint16_t tw_scan_layout(struct tw_source *s,uint16_t msg,struct tw_image_layout *layout) {
    if(!layout)return TWC_CC_BADVALUE;
    if(msg==TWC_SET || msg==TWC_RESET) {if(s->state!=4)return TWC_CC_SEQERROR;}
    else if(s->state<4 || s->state>6)return TWC_CC_SEQERROR;
    const struct tw_rect_mils full={0,0,8500,11690};
    if(msg==TWC_GET)unit_frame(s,&layout->frame,*tw_source_scan_region(s));
    else if(msg==TWC_GETDEFAULT || msg==TWC_RESET) {
        /* Recorded native GETDEFAULT scales by current DPI even for inches;
         * RESET calls it but does not store a new ROI. Preserve these quirks. */
        layout_frame(&layout->frame,full,s->profile.x_dpi);
    } else if(msg==TWC_SET) {
        struct tw_rect_mils roi;
        if(!unit_mils(s,layout->frame.left,&roi.left) || !unit_mils(s,layout->frame.top,&roi.top) ||
           !unit_mils(s,layout->frame.right,&roi.right) || !unit_mils(s,layout->frame.bottom,&roi.bottom) ||
           roi.left>=roi.right || roi.top>=roi.bottom || roi.right>8500 || roi.bottom>11690) {
            unit_frame(s,&layout->frame,full);return TWC_CC_BADVALUE;
        }
        struct tw_rect_mils *target=s->selected_present?&s->selected_roi:&s->scan_roi;*target=roi;return 0;
    } else return TWC_CC_BADPROTOCOL;
    layout->document=layout->page=layout->number=1;return 0;
}
uint16_t tw_scan_endpoints(const int32_t roi[4],int32_t maximum_right,uint16_t feeder,int32_t out[4]) {
    if(!roi || !out || maximum_right<0 || feeder>1)return TWC_CC_BADVALUE;
    int32_t result[4]={roi[1]/10,roi[0]/10,roi[3]/10,roi[2]/10};
    if(!feeder && result[2]>1169)result[2]=1169;
    if(result[3]>maximum_right)result[3]=maximum_right;
    copy(out,result,16);return 0;
}
uint16_t tw_source_scan_request(const struct tw_source *s,struct tw_scan_request *out) {
    if(!s || !out || !s->configurable || s->profile.x_dpi!=s->profile.y_dpi ||
       resolution_index(s->profile.x_dpi)<0 || s->profile.pixel_type>3 ||
       s->brightness < -1000 || s->brightness > 1000 || s->contrast< -1000 || s->contrast>1000 || s->xfer_mech>2 || s->orientation>7)return TWC_CC_BADVALUE;
    struct te_list edits;uint16_t edits_cc=tw_source_copy_scan_edits(s,&edits);if(edits_cc)return edits_cc;
    struct tw_scan_request request={0};request.output_dpi=s->profile.x_dpi;
    request.dpi=request.output_dpi>1200?1200:request.output_dpi;request.pixel_type=s->profile.pixel_type;
    request.brightness=s->brightness;request.xfer_mech=s->xfer_mech;request.contrast=s->contrast;
    /* Acquired ScanToLeadBitmap divides positive physical mils by10 using
     * signed integer truncation (1001fed6..1001ff89). Do not round endpoints. */
    int32_t raw[4],endpoints[4];copy(raw,tw_source_scan_region(s),16);
    /* Original flatbed clamps bottom to1169 and right to GET's maximum.
     * This model's adapter domain is850; the engine still checks the device's
     * returned settings. Negative endpoints that survive truncation cannot
     * be represented by this adapter's physical request. */
    if(tw_scan_endpoints(raw,850,0,endpoints))return TWC_CC_BADVALUE;
    for(unsigned i=0;i<4;i++)if(endpoints[i]<0)return TWC_CC_BADVALUE;
    request.top=(uint32_t)endpoints[0];request.left=(uint32_t)endpoints[1];
    request.bottom=(uint32_t)endpoints[2];request.right=(uint32_t)endpoints[3];
    if(request.top>=request.bottom || request.left>=request.right || request.bottom>1169 || request.right>850)return TWC_CC_BADVALUE;
    uint32_t width=((request.right-request.left)*request.dpi+99)/100;
    uint32_t rows=((request.bottom-request.top)*request.dpi+99)/100;
    /* BW is acquired as Gray8, then thresholded by the producing adapter.
     * Budget the complete Gray8 intermediate, not the smaller packed result. */
    uint32_t components=request.pixel_type<=1?1:3;
    if(!width || !rows || rows>10000 || width>16384/components)return TWC_CC_LOWMEMORY;
    uint32_t stride=width*components;
    if(rows>(64u*1024*1024-1024*1024)/stride)return TWC_CC_LOWMEMORY;
    uint32_t bytes=rows*stride+1024*1024,unit=8u*1024*1024;
    request.pixel_capacity=request.source_capacity=((bytes+unit-1)/unit)*unit;
    request.frame_capacity=request.pixel_capacity<16u*1024*1024?request.pixel_capacity:16u*1024*1024;
    struct os_extent output;uint16_t scale_cc=os_plan(width,rows,request.dpi,request.output_dpi,te_get(&edits,6,100),&output);
    if(scale_cc)return scale_cc;
    if(output.resize) {
        /* Estimates reserve memory only. The producer scales the observed
         * image dimensions, and validates them again after USB is closed.
         * Whole-row memory transfers currently require a <=16KiB stride. */
        uint32_t output_width=output.width,output_rows=output.height;
        uint32_t output_stride=request.pixel_type==0?(((output_width+7)/8+3)&~3u):output_width*(request.pixel_type==2?3u:1u);
        if(output_width>65535 || output_rows>65535 || output_stride>16384 ||
           output_rows>(64u*1024*1024-1024*1024)/output_stride)return TWC_CC_LOWMEMORY;
        uint32_t output_bytes=output_stride*output_rows+1024*1024;
        uint32_t capacity=((output_bytes+unit-1)/unit)*unit;
        if(capacity>request.source_capacity)request.source_capacity=capacity;
    }
    if(s->orientation&1) {
        uint32_t output_rows=output.height;
        uint32_t rotated_stride=request.pixel_type==0?(((output_rows+7)/8+3)&~3u):output_rows*(request.pixel_type==2?3u:1u);
        if(output_rows>65535 || rotated_stride>16384)return TWC_CC_LOWMEMORY;
    }
    *out=request;return 0;
}
