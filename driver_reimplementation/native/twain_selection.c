/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_selection.h"
static double stored(double value) {volatile double result=value;return result;}
static int bounded(int32_t n) {return n>=-1000000 && n<=1000000;}
static int rectangle(const struct ts_rect *r) {return r && bounded(r->left) && bounded(r->top) && bounded(r->right) && bounded(r->bottom) && r->left<r->right && r->top<r->bottom;}
static uint32_t integral(double value) {
    uint64_t bits=0;unsigned char *d=(unsigned char *)&bits;const unsigned char *s=(const unsigned char *)&value;for(unsigned i=0;i<8;i++)d[i]=s[i];
    uint32_t high=(uint32_t)(bits>>32),low=(uint32_t)bits;int exponent=(int)((high>>20)&2047)-1023;
    if(exponent<0)return 0;
    uint32_t mantissa=(high&0xfffff)|0x100000;
    return exponent<=20?mantissa>>(20-exponent):(mantissa<<(exponent-20))|(low>>(52-exponent));
}
static uint16_t rounded(double value,int32_t *out) {
    if(value< -2147483648.0 || value>2147483647.0)return TWC_CC_BADVALUE;
    if(value<0) {uint32_t magnitude=integral(-value);*out=magnitude==0x80000000u?INT32_MIN:-(int32_t)magnitude;}
    else {uint32_t n=integral(value);if(stored(value-n)>=0.5)n++;if(n>INT32_MAX)return TWC_CC_BADVALUE;*out=(int32_t)n;}
    return 0;
}
uint16_t ts_map(int32_t maximum,int32_t minimum,int32_t value,int32_t low,int32_t high,int32_t *out) {
    if(!out || !bounded(maximum) || !bounded(minimum) || !bounded(value) || !bounded(low) || !bounded(high) || maximum==minimum)return TWC_CC_BADVALUE;
    double fraction=stored((double)(value-minimum)/(maximum-minimum));double result=stored(stored(fraction*(high-low))+low);int32_t answer;uint16_t cc=rounded(result,&answer);if(cc)return cc;*out=answer;return 0;
}
uint16_t ts_extent(uint32_t width,uint32_t height,uint32_t dpi,uint32_t *w,uint32_t *h) {
    if(!w || !h || w==h || !width || width>65535 || !height || height>65535 || !dpi || dpi>32767)return TWC_CC_BADVALUE;
    uint32_t a=width*1000/dpi,b=height*1000/dpi;if(!a || !b)return TWC_CC_BADVALUE;
    *w=a>8500?8500:a;*h=b>11690?11690:b;return 0;
}
static int geometry(const struct ts_rect *bounds,uint32_t w,uint32_t h) {return rectangle(bounds) && bounds->right-bounds->left>2 && bounds->bottom-bounds->top>2 && w && w<=15000 && h && h<=15000;}
uint16_t ts_to_tracker(const struct ts_rect *b,uint32_t w,uint32_t h,const struct tw_rect_mils *roi,struct ts_rect *out) {
    if(!out || !roi || !geometry(b,w,h) || roi->left>=roi->right || roi->top>=roi->bottom || roi->right>w || roi->bottom>h)return TWC_CC_BADVALUE;
    struct ts_rect r;uint16_t cc=ts_map((int32_t)w,0,(int32_t)roi->left,0,b->right-b->left,&r.left);if(cc)return cc;
    cc=ts_map((int32_t)h,0,(int32_t)roi->top,0,b->bottom-b->top,&r.top);if(cc)return cc;
    cc=ts_map((int32_t)w,0,(int32_t)roi->right,0,b->right-b->left,&r.right);if(cc)return cc;
    cc=ts_map((int32_t)h,0,(int32_t)roi->bottom,0,b->bottom-b->top,&r.bottom);if(cc)return cc;
    r.left+=b->left+1;r.top+=b->top+1;r.right+=b->left-1;r.bottom+=b->top-1;*out=r;return 0;
}
static uint32_t clamp(int32_t n,uint32_t maximum) {return n<0?0:(uint32_t)n>maximum?maximum:(uint32_t)n;}
static int32_t extent_sum(int32_t n,uint32_t span,uint32_t maximum) {return n>(int32_t)maximum-(int32_t)span?(int32_t)maximum:n+(int32_t)span;}
uint16_t ts_from_tracker(const struct ts_rect *b,uint32_t w,uint32_t h,const struct ts_rect *r,const struct ts_rect *prior,const struct tw_rect_mils *roi,struct tw_rect_mils *out) {
    if(!out || !geometry(b,w,h) || !rectangle(r) || (!!prior!=!!roi) || (prior && (!rectangle(prior) || roi->left>=roi->right || roi->top>=roi->bottom || roi->right>w || roi->bottom>h)))return TWC_CC_BADVALUE;
    int32_t l=r->left>b->left?r->left-1:r->left,t=r->top>b->top?r->top-1:r->top;struct ts_rect mapped;uint16_t cc=ts_map(b->right,b->left,l,0,(int32_t)w,&mapped.left);if(cc)return cc;
    cc=ts_map(b->bottom,b->top,t,0,(int32_t)h,&mapped.top);if(cc)return cc;
    if(prior && prior->right-prior->left==r->right-r->left)mapped.right=extent_sum(mapped.left,roi->right-roi->left,w);
    else {cc=ts_map(b->right,b->left,r->right+1,0,(int32_t)w,&mapped.right);if(cc)return cc;}
    if(prior && prior->bottom-prior->top==r->bottom-r->top)mapped.bottom=extent_sum(mapped.top,roi->bottom-roi->top,h);
    else {cc=ts_map(b->bottom,b->top,r->bottom+1,0,(int32_t)h,&mapped.bottom);if(cc)return cc;}
    struct tw_rect_mils result={clamp(mapped.left,w),clamp(mapped.top,h),clamp(mapped.right,w),clamp(mapped.bottom,h)};
    if(result.left>=result.right || result.top>=result.bottom)return TWC_CC_BADVALUE;
    *out=result;return 0;
}
uint16_t ts_to_oriented(const struct ts_rect *b,uint32_t w,uint32_t h,const struct tw_rect_mils *roi,uint16_t orientation,struct ts_rect *out) {
    if(!orientation)return ts_to_tracker(b,w,h,roi,out);
    if(orientation>7 || !out || !roi || !geometry(b,w,h) || roi->left>=roi->right || roi->top>=roi->bottom || roi->right>w || roi->bottom>h)return TWC_CC_BADVALUE;
    uint32_t l=orientation&4?w-roi->right:roi->left,r=orientation&4?w-roi->left:roi->right;unsigned q=orientation&3;int32_t sw=b->right-b->left,sh=b->bottom-b->top;struct ts_rect mapped,result;
    int32_t xw=q&1?sh:sw,yh=q&1?sw:sh;
    uint16_t cc=ts_map((int32_t)w,0,(int32_t)l,0,xw,&mapped.left);if(cc)return cc;
    cc=ts_map((int32_t)w,0,(int32_t)r,0,xw,&mapped.right);if(cc)return cc;
    cc=ts_map((int32_t)h,0,(int32_t)roi->top,0,yh,&mapped.top);if(cc)return cc;
    cc=ts_map((int32_t)h,0,(int32_t)roi->bottom,0,yh,&mapped.bottom);if(cc)return cc;
    if(q==0)result=mapped;
    else if(q==1)result=(struct ts_rect){sw-mapped.bottom,mapped.left,sw-mapped.top,mapped.right};
    else if(q==2)result=(struct ts_rect){sw-mapped.right,sh-mapped.bottom,sw-mapped.left,sh-mapped.top};
    else result=(struct ts_rect){mapped.top,sh-mapped.right,mapped.bottom,sh-mapped.left};
    result.left+=b->left+1;result.right+=b->left-1;result.top+=b->top+1;result.bottom+=b->top-1;*out=result;return 0;
}
uint16_t ts_from_oriented(const struct ts_rect *b,uint32_t w,uint32_t h,const struct ts_rect *r,const struct ts_rect *prior,const struct tw_rect_mils *roi,uint16_t orientation,struct tw_rect_mils *out) {
    if(!orientation)return ts_from_tracker(b,w,h,r,prior,roi,out);
    if(orientation>7 || !out || !geometry(b,w,h) || !rectangle(r) || (!!prior!=!!roi) || (prior && (!rectangle(prior) || roi->left>=roi->right || roi->top>=roi->bottom || roi->right>w || roi->bottom>h)))return TWC_CC_BADVALUE;
    int32_t sw=b->right-b->left,sh=b->bottom-b->top;
    struct ts_rect a={r->left-(r->left>b->left)-b->left,r->top-(r->top>b->top)-b->top,r->right+1-b->left,r->bottom+1-b->top},v,mapped;unsigned q=orientation&3;
    if(orientation&4) {if(q&1) {int32_t t=a.top;a.top=sh-a.bottom;a.bottom=sh-t;}else {int32_t l=a.left;a.left=sw-a.right;a.right=sw-l;}}
    if(q==0)v=a;
    else if(q==1)v=(struct ts_rect){a.top,sw-a.right,a.bottom,sw-a.left};
    else if(q==2)v=(struct ts_rect){sw-a.right,sh-a.bottom,sw-a.left,sh-a.top};
    else v=(struct ts_rect){sh-a.bottom,a.left,sh-a.top,a.right};
    int32_t xw=q&1?sh:sw,yh=q&1?sw:sh;
    uint16_t cc=ts_map(xw,0,v.left,0,(int32_t)w,&mapped.left);if(cc)return cc;
    cc=ts_map(yh,0,v.top,0,(int32_t)h,&mapped.top);if(cc)return cc;
    if(q==0 && prior && prior->right-prior->left==r->right-r->left)mapped.right=extent_sum(mapped.left,roi->right-roi->left,w);
    else {cc=ts_map(xw,0,v.right,0,(int32_t)w,&mapped.right);if(cc)return cc;}
    if(q==0 && prior && prior->bottom-prior->top==r->bottom-r->top)mapped.bottom=extent_sum(mapped.top,roi->bottom-roi->top,h);
    else {cc=ts_map(yh,0,v.bottom,0,(int32_t)h,&mapped.bottom);if(cc)return cc;}
    struct tw_rect_mils result={clamp(mapped.left,w),clamp(mapped.top,h),clamp(mapped.right,w),clamp(mapped.bottom,h)};
    if(result.left>=result.right || result.top>=result.bottom)return TWC_CC_BADVALUE;
    *out=result;return 0;
}
uint16_t ts_minimum(const struct ts_rect *b,uint32_t *w,uint32_t *h) {
    if(!rectangle(b) || !w || !h || w==h)return TWC_CC_BADVALUE;
    int32_t a,c;uint16_t cc=rounded(stored((b->right-b->left)/8.5),&a);if(cc)return cc;cc=rounded(stored((b->bottom-b->top)/11.69),&c);if(cc)return cc;*w=(uint32_t)a;*h=(uint32_t)c;return 0;
}
static int32_t min(int32_t a,int32_t b) {return a<b?a:b;}
static int32_t max(int32_t a,int32_t b) {return a>b?a:b;}
uint16_t ts_adjust(const struct ts_rect *clip,uint32_t w,uint32_t h,unsigned handle,struct ts_rect *r) {
    if(!rectangle(clip) || !r || handle>8 || w>65535 || h>65535 || !bounded(r->left) || !bounded(r->top) || !bounded(r->right) || !bounded(r->bottom))return TWC_CC_BADVALUE;
    if(handle==8) {
        int32_t dy=r->top<clip->top?clip->top-r->top:r->bottom>clip->bottom?clip->bottom-r->bottom:0;r->top+=dy;r->bottom+=dy;
        int32_t dx=r->left<clip->left?clip->left-r->left:r->right>clip->right?clip->right-r->right:0;r->left+=dx;r->right+=dx;return 0;
    }
    if(handle==0 || handle==1 || handle==4)r->top=min(max(r->top,clip->top),r->bottom-(int32_t)h);
    if(handle==2 || handle==3 || handle==6)r->bottom=max(min(r->bottom,clip->bottom),r->top+(int32_t)h);
    if(handle==0 || handle==3 || handle==7)r->left=min(max(r->left,clip->left),r->right-(int32_t)w);
    if(handle==1 || handle==2 || handle==5)r->right=max(min(r->right,clip->right),r->left+(int32_t)w);
    return 0;
}
static uint16_t ratio_round(int32_t n,double ratio,int inverse,int half,int32_t *out) {
    double value=inverse?stored(n/ratio):stored(n*ratio);if(half)value=stored(value*0.5);return rounded(value,out);
}
static uint16_t signed_value(int64_t n,int32_t *out) {if(n<INT32_MIN || n>INT32_MAX)return TWC_CC_BADVALUE;*out=(int32_t)n;return 0;}
uint16_t ts_numeric_resize(const struct ts_rect *bounds,const struct ts_rect *current,const double *factors,struct ts_rect *out) {
    if(!rectangle(bounds) || !current || !factors || !out || !bounded(current->left) || !bounded(current->top) || !bounded(current->right) || !bounded(current->bottom) ||
       !(factors[0]>=-1000000 && factors[0]<=1000000) || !(factors[1]>=-1000000 && factors[1]<=1000000))return TWC_CC_BADVALUE;
    int32_t w,h;uint16_t cc=rounded(stored((bounds->right-bounds->left)*factors[0]),&w);if(cc)return cc;
    cc=rounded(stored((bounds->bottom-bounds->top)*factors[1]),&h);if(cc)return cc;
    struct ts_rect value=*current;cc=signed_value((int64_t)current->left-1+w,&value.right);if(cc)return cc;
    cc=signed_value((int64_t)current->top-1+h,&value.bottom);if(cc)return cc;*out=value;return 0;
}
static uint16_t center(int32_t low,int32_t high,int32_t half,int32_t *a,int32_t *b) {
    if(half<0 || half>INT32_MAX/2)return TWC_CC_BADVALUE;
    int64_t end=((int64_t)low+high+2*half)/2,start=end-2*half;
    if(start<INT32_MIN || start>INT32_MAX || end<INT32_MIN || end>INT32_MAX)return TWC_CC_BADVALUE;
    *a=(int32_t)start;*b=(int32_t)end;return 0;
}
uint16_t ts_adjust_constrained(const struct ts_rect *clip,uint32_t w,uint32_t h,unsigned handle,uint32_t rw,uint32_t rh,struct ts_rect *candidate) {
    if(!rectangle(clip) || !candidate || handle>8 || w>65535 || h>65535 || !rw || !rh || rw>65535 || rh>65535 || !bounded(candidate->left) || !bounded(candidate->top) || !bounded(candidate->right) || !bounded(candidate->bottom))return TWC_CC_BADVALUE;
    if(handle==8)return ts_adjust(clip,w,h,handle,candidate);
    struct ts_rect r=*candidate;double ratio=stored((double)rw/rh);uint16_t cc;int32_t n,half,old;
    if(handle<=4 || handle==6) {
        int top=handle==0 || handle==1 || handle==4;
        if(top)r.top=min(max(r.top,clip->top),r.bottom-(int32_t)h);
        else r.bottom=max(min(r.bottom,clip->bottom),r.top+(int32_t)h);
        if(handle<4) {
            cc=ratio_round(r.bottom-r.top,ratio,0,0,&n);if(cc)return cc;
            int left=handle==0 || handle==3,correct=0;
            if(left) {
                cc=signed_value((int64_t)r.right-n,&r.left);if(cc)return cc;
                if(r.left<clip->left) {r.left=clip->left;correct=1;}
                else if(r.right-r.left<(int32_t)w) {r.left=r.right-(int32_t)w;correct=1;}
            } else {
                cc=signed_value((int64_t)r.left+n,&r.right);if(cc)return cc;
                if(r.right>clip->right) {r.right=clip->right;correct=1;}
                else if(r.right-r.left<(int32_t)w) {r.right=r.left+(int32_t)w;correct=1;}
            }
            if(correct) {cc=ratio_round(r.right-r.left,ratio,1,0,&n);if(cc)return cc;cc=top?signed_value((int64_t)r.bottom-n,&r.top):signed_value((int64_t)r.top+n,&r.bottom);if(cc)return cc;}
        } else {
            old=r.left;cc=ratio_round(r.bottom-r.top,ratio,0,1,&half);if(cc)return cc;
            cc=center(r.left,r.right,half,&r.left,&r.right);if(cc)return cc;
            if(r.left<clip->left) {r.left=clip->left;int64_t right=(int64_t)r.left+2*half;r.right=right>clip->right?clip->right:(int32_t)right;cc=ratio_round(r.right-r.left,ratio,1,0,&n);if(cc)return cc;cc=top?signed_value((int64_t)r.bottom-n,&r.top):signed_value((int64_t)r.top+n,&r.bottom);if(cc)return cc;}
            if(r.right>clip->right) {r.right=clip->right;int64_t left=(int64_t)r.right-2*half;r.left=left<clip->left?clip->left:(int32_t)left;cc=ratio_round(r.right-r.left,ratio,1,0,&n);if(cc)return cc;cc=top?signed_value((int64_t)r.bottom-n,&r.top):signed_value((int64_t)r.top+n,&r.bottom);if(cc)return cc;}
            if(r.right-r.left<(int32_t)w) {r.left=old;r.right=old+(int32_t)w;cc=ratio_round((int32_t)w,ratio,1,0,&n);if(cc)return cc;cc=top?signed_value((int64_t)r.bottom-n,&r.top):signed_value((int64_t)r.top+n,&r.bottom);if(cc)return cc;}
        }
    } else {
        int left=handle==7;
        if(left)r.left=min(max(r.left,clip->left),r.right-(int32_t)w);
        else r.right=max(min(r.right,clip->right),r.left+(int32_t)w);
        old=r.top;cc=ratio_round(r.right-r.left,ratio,1,1,&half);if(cc)return cc;
        cc=center(r.top,r.bottom,half,&r.top,&r.bottom);if(cc)return cc;
        if(r.top<clip->top) {r.top=clip->top;int64_t bottom=(int64_t)r.top+2*half;r.bottom=bottom>clip->bottom?clip->bottom:(int32_t)bottom;cc=ratio_round(r.bottom-r.top,ratio,0,0,&n);if(cc)return cc;cc=left?signed_value((int64_t)r.right-n,&r.left):signed_value((int64_t)r.left+n,&r.right);if(cc)return cc;}
        if(r.bottom>clip->bottom) {r.bottom=clip->bottom;int64_t top=(int64_t)r.bottom-2*half;r.top=top<clip->top?clip->top:(int32_t)top;cc=ratio_round(r.bottom-r.top,ratio,0,0,&n);if(cc)return cc;cc=left?signed_value((int64_t)r.right-n,&r.left):signed_value((int64_t)r.left+n,&r.right);if(cc)return cc;}
        if(r.bottom-r.top<(int32_t)h) {r.top=old;r.bottom=old+(int32_t)h;cc=ratio_round((int32_t)h,ratio,0,0,&n);if(cc)return cc;cc=left?signed_value((int64_t)r.right-n,&r.left):signed_value((int64_t)r.left+n,&r.right);if(cc)return cc;}
    }
    *candidate=r;return 0;
}
uint16_t ts_handle(const struct ts_rect *r,unsigned handle,struct ts_rect *out) {
    if(!rectangle(r) || !out || handle>7)return TWC_CC_BADVALUE;
    int32_t x=(r->left+r->right-8)/2,y=(r->top+r->bottom-8)/2;
    if(handle==0 || handle==3 || handle==7)x=r->left;
    if(handle==1 || handle==2 || handle==5)x=r->right-8;
    if(handle==0 || handle==1 || handle==4)y=r->top;
    if(handle==2 || handle==3 || handle==6)y=r->bottom-8;
    *out=(struct ts_rect){x,y,x+8,y+8};return 0;
}
int ts_hit(const struct ts_rect *r,int32_t x,int32_t y) {
    if(!rectangle(r))return -1;
    for(unsigned i=0;i<8;i++) {struct ts_rect h;if(!ts_handle(r,i,&h) && x>=h.left && x<h.right && y>=h.top && y<h.bottom)return (int)i;}
    return x>=r->left && x<r->right && y>=r->top && y<r->bottom?8:-1;
}
uint16_t ts_parse_mils(const uint16_t *text,uint32_t count,uint32_t *out) {
    if(!text || !out || !count || count>30)return TWC_CC_BADVALUE;
    uint32_t i=0,whole=0,fraction=0,digits=0,places=0;while(i<count && text[i]==' ')i++;
    while(i<count && text[i]>='0' && text[i]<='9') {if(++digits>2)return TWC_CC_BADVALUE;whole=whole*10+text[i++]-'0';}
    if(i<count && text[i]=='.') {i++;while(i<count && text[i]>='0' && text[i]<='9') {if(++places>3)return TWC_CC_BADVALUE;fraction=fraction*10+text[i++]-'0';}}
    if(!digits && !places)return TWC_CC_BADVALUE;
    while(i<count && text[i]==' ')i++;
    if(i!=count)return TWC_CC_BADVALUE;
    while(places++<3)fraction*=10;
    uint32_t result=whole*1000+fraction;if(result>15000)return TWC_CC_BADVALUE;*out=result;return 0;
}
uint16_t ts_format_mils(uint32_t mils,uint16_t *out,uint32_t capacity) {
    uint32_t whole=mils/1000;unsigned n=whole>=10?6:5;
    if(mils>15000 || !out || capacity<=n)return TWC_CC_BADVALUE;
    unsigned i=0;if(whole>=10)out[i++]=(uint16_t)('0'+whole/10);out[i++]=(uint16_t)('0'+whole%10);out[i++]='.';out[i++]=(uint16_t)('0'+mils/100%10);out[i++]=(uint16_t)('0'+mils/10%10);out[i++]=(uint16_t)('0'+mils%10);out[i]=0;return 0;
}
