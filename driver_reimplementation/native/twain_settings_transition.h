/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SETTINGS_TRANSITION_H
#define M1136_TWAIN_SETTINGS_TRANSITION_H
#include <stdint.h>
/* Original output command ordering; an absent master behaves as RGB. */
static inline uint32_t tst_output_id(uint16_t pixel) {
    return pixel==2?0x8016:pixel==3?0x8017:pixel==1?0x801a:pixel==0?0x801b:0;
}
static inline unsigned tst_panels(uint16_t pixel) {
    return (pixel>=2?1u:0u)|(pixel!=0?6u:8u);
}
static inline uint32_t tst_reset_kinds(uint16_t old,uint16_t target) {
    unsigned changed=tst_panels(old)^tst_panels(target);uint32_t kinds=0;
    if(changed&1)kinds|=(1u<<7)|(1u<<8)|(1u<<9)|(1u<<10);
    if(changed&2)kinds|=(1u<<2)|(1u<<4);
    if(changed&4)kinds|=1u<<3;
    if(changed&8)kinds|=1u<<2;
    return kinds;
}
static inline int tst_format_prompt(unsigned shared,unsigned paper,uint32_t master_id,uint16_t target) {
    return shared && paper && tst_output_id(target)<master_id;
}
static inline int tst_dpi_prompt(unsigned shared,unsigned paper,uint32_t master_dpi,uint32_t target) {
    return shared && paper && master_dpi<1200 && target>2*master_dpi;
}
#endif
