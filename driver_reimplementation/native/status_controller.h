/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_CONTROLLER_H
#define M1136_STATUS_CONTROLLER_H
#include "status_message.h"
enum { NSC_MAGIC=0x4e534331,NSC_DIALOGS=33,NSC_HISTORY_BYTES=280,NSC_CURRENT=1,NSC_HISTORY=2 };
enum { NSC_ALERT_MASK=0,NSC_STATUS_ENABLED=1 };
struct nsc_cart {uint32_t id,reserved;int64_t first,due0;uint32_t flags[4];int64_t due1,due2;};
struct nsc_dialog {uint32_t active,type,status,subcode,autoclose,media_code;uint64_t generation;};
struct nsc_state;
struct nsc_services {
  void *context;
  int (*text)(void *,struct nsm_text,uint16_t *,uint32_t);
  /* read: 1 valid DWORD, 2 missing value, 0 printer could not be opened,
   * -1 query/type/size error. AlertMask query errors select 0, open errors
   * keep the previous mask. Status defaults enabled except valid zero. */
  int (*read)(void *,const uint16_t *,uint32_t,uint32_t *);
  int (*write)(void *,const uint16_t *,uint32_t,uint32_t);
  /* load: 1 valid v4 data; 0 missing/wrong version resets five records;
   * negative is an operational error. save masks CURRENT/HISTORY. */
  int (*load)(void *,uint32_t *,struct nsc_cart *);
  int (*save)(void *,uint32_t,const struct nsc_cart *,uint32_t);
  int64_t (*now)(void *);
  int (*show)(void *,const struct nsc_dialog *,const uint16_t *,const uint16_t *);
  int (*hide)(void *,const struct nsc_dialog *);
  /* Query returns a signed-32 decimal cartridge identifier as uint32 bits.
   * Zero has no history effect, matching the original initial EWS query. */
  int (*serial_query)(void *,const uint16_t *,uint32_t *);
  int (*device_cancel)(void *,const uint16_t *);
};
/* UI-thread serialized and non-reentrant. The service context and dialog
 * objects remain resident through Finish. Show/hide failures block automatic
 * replay and retain active state for explicit, confirmed cleanup. Names and
 * media text are copied; no borrowed transport frame is retained. */
struct nsc_state {
  uint32_t magic,busy,blocked,error,printer_id,mask,status,subcode,ending,done;
  uint32_t current_cart,missing_effects;
  uint64_t generation,messages,suppressed;
  uint16_t printer[260],port[260],media[81];
  struct nsc_cart carts[5];
  struct nsc_dialog dialogs[NSC_DIALOGS];
  struct nsc_services services;
};
int LM_CALL nsc_route(uint32_t,uint32_t,struct nsc_dialog *);
int LM_CALL nsc_cart_decode(struct nsc_cart *,const void *,uint32_t,uint32_t);
int LM_CALL nsc_cart_encode(void *,uint32_t,const struct nsc_cart *);
int LM_CALL nsc_initialize(struct nsc_state *,uint32_t,const struct nsc_services *);
int LM_CALL nsc_message(struct nsc_state *,const struct nsm_message *);
int LM_CALL nsc_dismiss(struct nsc_state *,uint32_t,uint64_t);
int LM_CALL nsc_settings(struct nsc_state *,uint32_t,uint32_t);
int LM_CALL nsc_finish(struct nsc_state *);
_Static_assert(sizeof(struct nsc_cart)==56,"v4 cartridge record");
#endif
