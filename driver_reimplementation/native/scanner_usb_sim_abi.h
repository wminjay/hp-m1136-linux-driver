#ifndef SCANNER_USB_SIM_ABI_H
#define SCANNER_USB_SIM_ABI_H
#include <stdint.h>
/* Device-free ABI only. No libusb handles, pthread layouts or callback pointers
   cross this boundary. READ=1, WRITE=0; all data are explicit synthetic bytes. */
#define SB_ABI UINT32_C(0x53420001)
#define SB_WORDS 24u
uint32_t sb_abi(void);
int32_t sb_create(uint64_t *id,uint32_t read_direction,uint32_t logical,uint32_t packet,
                  const void *bytes,uint32_t length,int32_t status,int32_t actual,
                  int32_t submit_rc,int32_t cancel_rc,int32_t event_rc,uint32_t hold,uint32_t wait_ms);
int32_t sb_submit(uint64_t id,uint32_t timeout_ms);
int32_t sb_pump(uint64_t id,uint32_t timeout_ms);
int32_t sb_cancel(uint64_t id,uint32_t timeout_ms);
int32_t sb_ready_for_test(uint64_t id);
int32_t sb_snapshot(uint64_t id,int64_t *words,uint32_t count);
int32_t sb_copy(uint64_t id,void *bytes,uint32_t capacity,uint32_t *copied);
int32_t sb_close(uint64_t id); /* Idempotent; closed metadata retained. */
int32_t sb_forget(uint64_t id); /* Refuses live entries; idempotent after forget. */
uint32_t sb_registry_count(void);
#endif
