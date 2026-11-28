/* Local type-layout probe only. Includes original public HPLIP headers without
 * copying their implementation into the independent runtime. No HPLIP function
 * is linked or called. Run on the LP64 development host, not the printer/Pi. */
#include <stddef.h>
#include <stdio.h>
#include "sane.h"
#include "hpmud.h"
#include "hpip.h"
#include "marvelli.h"

#define CHECK(member, expected) \
    _Static_assert(offsetof(struct marvell_session, member) == (expected), #member " offset mismatch")
_Static_assert(sizeof(void*) == 8 && sizeof(long) == 8 && sizeof(int) == 4, "Requires LP64 host");
CHECK(current_scan_mode, 0x550);
CHECK(current_input_source, 0x57c);
CHECK(current_resolution, 0x600);
CHECK(current_contrast, 0x610);
CHECK(currentBrightness, 0x620);
CHECK(effectiveTlx, 0x664);
CHECK(effectiveTly, 0x668);
CHECK(effectiveBrx, 0x66c);
CHECK(effectiveBry, 0x670);
CHECK(bb_session, 0x87a0);
CHECK(version, 0x87f4);

int main(void) {
    printf("{\"scope\":\"host LP64 header layout only; no plugin execution\",\"passed\":true,"
           "\"current_resolution\":%zu,\"current_contrast\":%zu,\"currentBrightness\":%zu,"
           "\"effectiveTlx\":%zu,\"effectiveTly\":%zu,\"effectiveBrx\":%zu,\"effectiveBry\":%zu,"
           "\"scan_mode_values\":[%d,%d,%d],\"source_values\":[%d,%d]}\n",
           offsetof(struct marvell_session,current_resolution),offsetof(struct marvell_session,current_contrast),
           offsetof(struct marvell_session,currentBrightness),offsetof(struct marvell_session,effectiveTlx),
           offsetof(struct marvell_session,effectiveTly),offsetof(struct marvell_session,effectiveBrx),
           offsetof(struct marvell_session,effectiveBry),CE_BLACK_AND_WHITE1,CE_GRAY8,CE_RGB24,IS_PLATEN,IS_ADF);
    return 0;
}
