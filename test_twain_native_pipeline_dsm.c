/* SPDX-License-Identifier: GPL-2.0-or-later. Test DSM notification sink only.
 * No enumeration, registration, device access or system DSM replacement.
 */
#include "test_twain_native_pipeline.h"
static lab_notify_fn callback;
static unsigned calls;
uint32_t SW_CALL LabDsmConfigure(lab_notify_fn fn) {if(!fn || callback)return 1;callback=fn;return 0;}
uint32_t SW_CALL LabDsmObserve(void) {return calls;}
uint16_t SW_CALL DSM_Entry(const struct tw_identity *s,const struct tw_identity *a,
    uint32_t dg,uint16_t dat,uint16_t message,void *data) {
    if(!callback || dg!=TWC_CONTROL || dat || data)return TWC_FAILURE;
    calls++;return callback(s,a,message);
}
