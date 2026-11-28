/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_HARDWARE_WIN32_H
#define M1136_WIA_HARDWARE_WIN32_H
#include "wia_hardware.h"
#include "wia_services_win32.h"
/* IStiDeviceControl, not IStiDevice. Only slot10 is called. */
struct wh_control_vtable {
    void (WA_CALL *unused[10])(void);
    int32_t (WA_CALL *port)(void *,uint16_t *,uint32_t);
};
struct wh_control {const struct wh_control_vtable *vt;};
void wh_win32_configure(struct wh_state *);
#endif
