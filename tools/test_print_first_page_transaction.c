/* Test fixture: BOTH missing admission and checked transport symbols are
 * defined here. Do not link into a product. No libusb, always fail transport. */
#include "print_first_page_transaction.h"
#include "print_sha256.h"
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static unsigned char source[PFP_JOB_BYTES];
static int gate_calls, send_calls;
static const char *scenario;
int pfp_require_first_page_admission(int root, const unsigned char cap[PU_PLAN_SIZE], volatile sig_atomic_t *stop) {
    (void)cap;
    ++gate_calls;
    if (!strcmp(scenario,"deny")) return 0;
    if (!strcmp(scenario,"other-code")) return 2;
    if (!strcmp(scenario,"stop")) *stop = 1;
    if (!strcmp(scenario,"changed-job")) source[0] ^= 1;
    if (!strcmp(scenario,"lost-seal") && unlinkat(root,"parent.once",0)) abort(); /* test temp tree only */
    return PFP_ADMITTED;
}
int pu_send_checked(const struct pu_target *target, const unsigned char *data, size_t n,
                    volatile sig_atomic_t *stop, const struct pu_audit *audit, struct pu_report *r) {
    unsigned char h[32];
    struct pu_journal *j=audit->user;
    if (++send_calls!=1 || !j->created || j->closed || j->bytes!=PUJ_HEADER_SIZE || *stop ||
        target->bus!=1 || target->address!=23 || target->port_count!=2 || target->ports[1]!=3 ||
        !strcmp(scenario,"deny") || data==source || n!=sizeof(source) || memcmp(data,source,n) ||
        audit->record!=puj_record || pu_job_sha256(data,n,h) || memcmp(h,audit->expected_job_sha256,32)) abort();
    r->requested_bytes=n; r->result=PU_PLATFORM; /* deliberate test failure, zero transfers */
    return r->result;
}
const char *pu_result_name(int r) { return r==PU_PLATFORM?"platform":"argument"; }
int main(int argc, char **argv) {
    unsigned char cap[PU_PLAN_SIZE], manifest[PFP_MANIFEST_BYTES];
    struct pfp_transaction_result r, second;
    volatile sig_atomic_t stop=0;
    if (argc!=3) return 91;
    char *end; long fd=strtol(argv[1],&end,10);
    if (*end || fd<3 || fd>INT_MAX) return 91;
    scenario=argv[2];
    if (fread(cap,1,sizeof(cap),stdin)!=sizeof(cap) || fread(manifest,1,sizeof(manifest),stdin)!=sizeof(manifest) ||
        fread(source,1,sizeof(source),stdin)!=sizeof(source) || fgetc(stdin)!=EOF || ferror(stdin)) return 91;
    if (!strcmp(scenario,"pre-stop")) stop=1;
    int rc=pfp_first_page_transaction((int)fd,cap,sizeof(cap),manifest,sizeof(manifest),source,sizeof(source),&stop,&r);
    int g=gate_calls,s=send_calls;
    if (pfp_first_page_transaction((int)fd,cap,sizeof(cap),manifest,sizeof(manifest),source,sizeof(source),&stop,&second)!=2 ||
        second.stage!=PFP_START || second.called || g!=gate_calls || s!=send_calls || g!=(r.stage>=PFP_ADMISSION) ||
        s!=r.called || r.journal.fd!=-1 || r.journal.directory!=-1 || pfp_write_transaction_result(stdout,&r)) return 92;
    return rc;
}
