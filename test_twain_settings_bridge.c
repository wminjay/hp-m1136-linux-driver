/* SPDX-License-Identifier: GPL-2.0-or-later. Host-only reference bridge. */
#include "twain_scan_settings.h"
#include <string.h>
uint16_t settings_default_frame(uint16_t dpi,uint32_t out[4]) {
    struct tw_source s;const struct tw_profile p={2,150,150};tw_source_initialize(&s,NULL,p);
    if(!tw_source_enable_scan_settings(&s))return 1;
    s.state=4;uint16_t cc=tw_scan_cap_set(&s,0x1118,7,dpi);if(cc)return cc;
    struct tw_image_layout layout;cc=tw_scan_layout(&s,TWC_GETDEFAULT,&layout);memcpy(out,&layout.frame,16);return cc;
}
uint16_t settings_decode_top(int16_t whole,uint16_t fraction,uint32_t *top) {
    struct tw_source s;const struct tw_profile p={2,150,150};tw_source_initialize(&s,NULL,p);
    if(!tw_source_enable_scan_settings(&s))return 1;
    s.state=4;struct tw_image_layout layout={0};layout.frame.top.whole=whole;layout.frame.top.fraction=fraction;
    layout.frame.right.whole=8;layout.frame.right.fraction=32768;layout.frame.bottom.whole=11;layout.frame.bottom.fraction=45220;
    uint16_t cc=tw_scan_layout(&s,TWC_SET,&layout);*top=s.scan_roi.top;return cc;
}
