/* SPDX-License-Identifier: GPL-2.0-or-later. Test-only Windows GUI source ABI. */
#ifndef M1136_NATIVE_UI_LAB_H
#define M1136_NATIVE_UI_LAB_H
#include "twain_core.h"
#include "scanner_win32_api.h"
typedef uint16_t (SW_CALL *lab_notify_fn)(const struct tw_identity *,const struct tw_identity *,uint16_t);
struct lab_observation {
    uint32_t bytes,version,state,condition,uncertain,starts,releases,live;
    uint32_t collects,finishes,forbidden,settings_active,held,pending,reset_held,can_unload;
};
_Static_assert(sizeof(struct lab_observation)==64,"test observation ABI");
/* Expected synthetic image, RGB order. No document/device input. */
static inline unsigned char lab_component(unsigned page,unsigned x,unsigned y,unsigned component,unsigned color) {
    if(!color)return page==0?(((x/17+y/23)&1)?255:0):page==1?255:0;
    if(page==0)return ((x/17+y/23)&1)?(component==1?255:0):(component==0?255:0);
    if(page==1)return 255;
    return component==2?255:0;
}
#endif
