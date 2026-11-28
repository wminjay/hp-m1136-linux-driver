/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_core.h"
uint16_t DS_Entry(const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
static uint16_t observed_entry(const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
#define main included_capture_main
#define DS_Entry observed_entry
#include "test_capture_win32.c"
#undef DS_Entry
#undef main
#include "test_capture_size_ratio_vectors.h"
static unsigned observed;
static uint16_t observed_entry(const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    uint16_t result=DS_Entry(origin,dg,dat,msg,data);
    if(!result && dg==1 && dat==TWC_UI && msg==TWC_ENABLEDS && !observed) {
        observed=1;assert(f.settings_alive && f.ui_keep_ratio && !f.starts && !f.worker_active);
        ui_text(2,"1.001");ui_text(3,"2.009");ui_button(1115);ui_dispatch();ui_assert_roi(1000,2000,2001,4009);
        f.ui_scale=0;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();
        ui_size_input(0,"2");ui_size_input(1,"2.01");ui_size_focus(0);
        ui_assert_roi(size_ratio_expected[0][0],size_ratio_expected[0][1],size_ratio_expected[0][2],size_ratio_expected[0][3]);
        ui_button(1123);ui_button(1123);ui_size_input(0,"1.5");ui_size_focus(0);
        ui_assert_roi(size_ratio_expected[1][0],size_ratio_expected[1][1],size_ratio_expected[1][2],size_ratio_expected[1][3]);
        assert(!f.starts && !f.opens && !f.worker_active && !f.ui_action);
        f.ui_scale=1;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();
        ui_text(0,"1");ui_text(1,"2");ui_text(2,"2");ui_text(3,"3");ui_button(1115);ui_dispatch();ui_assert_roi(1000,2000,3000,5000);
    }
    return result;
}
int main(void) {
    run_ui("ui-idle-cancel-gray");assert(observed==1 && !f.starts && !f.opens && !f.settings_owned);
    puts("connected Size ratio retains scale-only state and refreshes on constraint enable; synthetic only");return 0;
}
