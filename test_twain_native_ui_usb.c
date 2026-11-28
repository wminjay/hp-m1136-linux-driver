/* SPDX-License-Identifier: GPL-2.0-or-later. Fail-closed test transport only.
 * No SetupAPI, device open, IOCTL, USB, network or service implementation.
 */
#include "scanner_usb_win32.h"
#include <stddef.h>
void lab_forbidden_transport(void);
static int denied(struct sw_result *r) {
    lab_forbidden_transport();if(r) {*r=(struct sw_result){0};r->code=SW_NOT_FOUND;}return SW_NOT_FOUND;
}
int sw_find_path(uint32_t i,struct sw_path *p,struct sw_result *r) {(void)i;(void)p;return denied(r);}
int sw_open(const struct sw_path *p,struct sw_context **o,struct sw_result *r) {(void)p;(void)o;return denied(r);}
int sw_borrow(void *f,void *e,struct sw_context **o,struct sw_result *r) {(void)f;(void)e;(void)o;return denied(r);}
int sw_start(struct sw_context *c,uint32_t k,const void *p,uint32_t n,struct sw_result *r) {(void)c;(void)k;(void)p;(void)n;return denied(r);}
int sw_set_timeouts(struct sw_context *c,uint32_t a,uint32_t b,uint32_t d,struct sw_result *r) {(void)c;(void)a;(void)b;(void)d;return denied(r);}
int sw_poll(struct sw_context *c,uint32_t ms,struct sw_result *r) {(void)c;(void)ms;return denied(r);}
int sw_cancel(struct sw_context *c,struct sw_result *r) {(void)c;return denied(r);}
int sw_copy_read(struct sw_context *c,void *p,uint32_t n,uint32_t *out) {(void)c;(void)p;(void)n;(void)out;lab_forbidden_transport();return SW_NOT_FOUND;}
int sw_acknowledge(struct sw_context *c) {(void)c;lab_forbidden_transport();return SW_NOT_FOUND;}
int sw_close(struct sw_context **c,struct sw_result *r) {(void)c;return denied(r);}
