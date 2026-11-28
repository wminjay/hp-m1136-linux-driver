/* Local non-USB test child. Only input is an inherited test registry and a
 * fixed-length DATA stream. 0=material match, 2=clean rejection, 3=test error.
 */
#include "print_first_page_handoff.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    unsigned char cap[PU_PLAN_SIZE], m[PFP_MANIFEST_BYTES], j[PFP_JOB_BYTES];
    struct pfp_inputs out;
    if (argc != 2) return 3;
    char *end;
    long root = strtol(argv[1], &end, 10);
    if (*end || root < 3 || root > INT_MAX || fread(cap, 1, sizeof(cap), stdin) != sizeof(cap) ||
        fread(m, 1, sizeof(m), stdin) != sizeof(m) || fread(j, 1, sizeof(j), stdin) != sizeof(j) ||
        fgetc(stdin) != EOF || ferror(stdin)) return 3;
    memset(&out, 0xa5, sizeof(out));
    if (!pfp_check_handoff((int)root, cap, sizeof(cap), m, sizeof(m), j, sizeof(j), &out))
        return memcmp(out.job, j, sizeof(j)) ? 3 : 0;
    for (size_t i=0; i<sizeof(out); ++i) if (((unsigned char *)&out)[i]) return 3;
    return 2;
}
