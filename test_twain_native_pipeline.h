/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic native Windows lab only. */
#ifndef M1136_NATIVE_PIPELINE_LAB_H
#define M1136_NATIVE_PIPELINE_LAB_H
#include "test_twain_native_ui_lab.h"
struct pipeline_wire_stats {
    uint32_t owner_thread,worker_thread,opens,closes,writes,reads,frames,pages;
    uint32_t cancels,pending_polls,violations,live;
};
struct pipeline_observation {
    uint32_t bytes,version,state,condition,uncertain,async_pending,settings_active,can_unload;
    struct pipeline_wire_stats wire;
};
_Static_assert(sizeof(struct pipeline_observation)==80,"pipeline observation ABI");
uint32_t pipeline_wire_prepare(uint32_t pages,uint32_t delay);
void pipeline_wire_observe(struct pipeline_wire_stats *);
uint32_t pipeline_wire_retire(void);
#endif
