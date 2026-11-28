/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_NUMBER_FIXTURE_H
#define M1136_NUMBER_FIXTURE_H
#ifndef TN_FIXTURE_EXPORT
#define TN_FIXTURE_EXPORT static
#endif
/* Deliberate Unicode OS classification fixture, not a native Windows table. */
TN_FIXTURE_EXPORT uint32_t tn_test_space(void *context,uint16_t ch) {
    uint32_t *state=context;
    if(state[0]!=0x1136abcd)return 0;
    state[1]++;
    return ch==0x1680 || (ch>=0x2000 && ch<=0x200a) || ch==0x2028 || ch==0x2029 || ch==0x202f || ch==0x205f || ch==0x3000?8:0;
}
#endif
