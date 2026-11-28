/* Link only into local refusal tests. Any transport entry is a test failure. */
#include "print_usb_linux.h"
#include <stdlib.h>
int pu_send_checked(const struct pu_target *target,const unsigned char *job,size_t n,
                    volatile sig_atomic_t *stop,const struct pu_audit *audit,struct pu_report *report) {
    (void)target; (void)job; (void)n; (void)stop; (void)audit; (void)report;
    abort();
}
const char *pu_result_name(int code) { (void)code; return "argument"; }
