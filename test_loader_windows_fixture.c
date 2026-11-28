/* SPDX-License-Identifier: GPL-2.0-or-later
 * SYNTHETIC TEST DLL ONLY. No SDK algorithms; do not install as vendor DLLs.
 */
#include <stdint.h>
static void *pending;
static uint32_t counts[3];
int __cdecl m1136_fixture_stub(void) {return -123;}
const uint32_t * __cdecl m1136_fixture_counts(void) {return counts;}
int __stdcall m1136_fixture_init(void *scratch) {
    if (pending) counts[2]++;
    pending=scratch;counts[0]++;
    for (unsigned i=0;i<908;i++) ((unsigned char *)scratch)[i]=0x5a;
    return -123;
}
int __stdcall m1136_fixture_free(void *scratch) {
    if (pending!=scratch) counts[2]++;
    for (unsigned i=0;i<908;i++) if (((unsigned char *)scratch)[i]!=0x5a) {counts[2]++;break;}
    pending=0;counts[1]++;return -456;
}
