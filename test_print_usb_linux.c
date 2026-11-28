/* Real backend code + fake libusb symbols: no physical device operations. */
#include "print_usb_linux.h"
#include "print_usb_fake.h"
#include <libusb.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct pu_target target(void) {
    struct pu_target t = {.bus=1,.address=7,.port_count=2,.ports={1,2},
        .serial="TEST-M1136",.call_timeout_ms=100,.total_timeout_ms=1000};
    return t;
}
static void clean(void) {
    assert(!pf.live_contexts && !pf.live_handles && !pf.live_lists && !pf.live_configs && !pf.inflight && !pf.live_claimed);
    assert(pf.releases <= 1 && pf.closes <= 1 && pf.exits <= 1);
}
int main(int argc, char **argv) {
    unsigned char *job = malloc(PU_CHUNK * 2 + 17); assert(job);
    for (size_t i = 0; i < PU_CHUNK * 2 + 17; ++i) job[i] = (unsigned char)(i*37 + 11);
    unsigned scenarios = 0;
    for (unsigned c = 0; c < 64; ++c) {
        pu_fake_reset(); struct pu_target t = target();
        volatile sig_atomic_t stop = 0; pf.stop = &stop;
        int expected = PU_OK; size_t length = PU_CHUNK * 2 + 17;
        switch (c) {
        case 0: break;
        case 1: pf.bulk_actual=7; expected=PU_SHORT; break;
        case 2: pf.bulk_actual=4; pf.fault_call=2; expected=PU_SHORT; break;
        case 3: pf.bulk_actual=0; expected=PU_SHORT; break;
        case 4: pf.bulk_rc=LIBUSB_ERROR_TIMEOUT; pf.bulk_actual=7; expected=PU_NATIVE; break;
        case 5: pf.bulk_rc=LIBUSB_ERROR_TIMEOUT; expected=PU_NATIVE; break;
        case 6: pf.bulk_rc=LIBUSB_ERROR_IO; pf.bulk_actual=0; expected=PU_NATIVE; break;
        case 7: pf.bulk_rc=LIBUSB_ERROR_NO_DEVICE; expected=PU_NATIVE; break;
        case 8: pf.bulk_rc=LIBUSB_ERROR_PIPE; expected=PU_NATIVE; break;
        case 9: pf.bulk_rc=LIBUSB_ERROR_OVERFLOW; expected=PU_NATIVE; break;
        case 10: pf.bulk_actual=-1; expected=PU_COUNT; break;
        case 11: pf.bulk_actual=PU_CHUNK+1; expected=PU_COUNT; break;
        case 12: pf.bulk_actual=-3; expected=PU_COUNT; break;
        case 13: pf.late_bulk=1; expected=PU_DEADLINE; break;
        case 14: pf.late_bulk=1; length=8; expected=PU_DEADLINE; break;
        case 15: pf.stop_bulk=1; expected=PU_STOPPED; break;
        case 16: stop=1; expected=PU_STOPPED; break;
        case 17: pf.stop_claim=1; expected=PU_STOPPED; break;
        case 18: pf.late_claim=1; expected=PU_DEADLINE; break;
        case 19: pf.release_rc=LIBUSB_ERROR_IO; expected=PU_CLEANUP; break;
        case 20: pf.bulk_actual=7; pf.release_rc=LIBUSB_ERROR_IO; expected=PU_SHORT; break;
        case 21: pf.late_close=1; expected=PU_DEADLINE; break;
        case 22: pf.init_rc=LIBUSB_ERROR_IO; expected=PU_NATIVE; break;
        case 23: pf.list_error=LIBUSB_ERROR_IO; expected=PU_NATIVE; break;
        case 24: pf.open_rc=LIBUSB_ERROR_ACCESS; expected=PU_NATIVE; break;
        case 25: pf.bad_vendor=1; expected=PU_IDENTITY; break;
        case 26: pf.bad_endpoint=1; expected=PU_DESCRIPTOR; break;
        case 27: pf.duplicate=1; expected=PU_IDENTITY; break;
        case 28: pf.absent=1; expected=PU_IDENTITY; break;
        case 29: pf.bad_ports=1; expected=PU_IDENTITY; break;
        case 30: pf.driver_active=1; expected=PU_NATIVE; break;
        case 31: pf.driver_active=LIBUSB_ERROR_NOT_SUPPORTED; expected=PU_NATIVE; break;
        case 32: pf.claim_rc=LIBUSB_ERROR_BUSY; expected=PU_NATIVE; break;
        case 33: pf.bad_serial=1; expected=PU_IDENTITY; break;
        case 34: pf.serial_unicode=1; expected=PU_IDENTITY; break;
        case 35: pf.bad_language=1; expected=PU_IDENTITY; break;
        case 36: pf.control_error_at=1; expected=PU_NATIVE; break;
        case 37: pf.control_error_at=2; expected=PU_NATIVE; break;
        case 38: pf.alt=1; expected=PU_DESCRIPTOR; break;
        case 39: pf.short_alt=1; expected=PU_DESCRIPTOR; break;
        case 40: pf.config_rc=LIBUSB_ERROR_IO; expected=PU_NATIVE; break;
        case 41: pf.config_value=2; expected=PU_IDENTITY; break;
        case 42: pf.bad_version=1; expected=PU_VERSION; break;
        case 43: pf.clock_fail_at=1; expected=PU_CLOCK; break;
        case 44: pf.clock_back_at=10; expected=PU_CLOCK; break;
        case 45: pf.clock_fail_at=2; expected=PU_CLOCK; break;
        case 46: pf.stop_control_at=2; expected=PU_STOPPED; break;
        case 47: t.bus=0; expected=PU_ARGUMENT; break;
        case 48: t.port_count=0; expected=PU_ARGUMENT; break;
        case 49: t.serial[0]=0; expected=PU_ARGUMENT; break;
        case 50: memset(t.serial,'X',sizeof(t.serial)); expected=PU_ARGUMENT; break;
        case 51: t.serial[0]=(char)0xff; expected=PU_ARGUMENT; break;
        case 52: t.call_timeout_ms=0; expected=PU_ARGUMENT; break;
        case 53: t.total_timeout_ms=300001; expected=PU_ARGUMENT; break;
        case 54: length=0; expected=PU_ARGUMENT; break;
        case 55: length=PU_MAX_JOB+1; expected=PU_ARGUMENT; break;
        case 56: pf.bulk_rc=LIBUSB_ERROR_TIMEOUT; pf.bulk_actual=-1; expected=PU_COUNT; break;
        case 57: length=1; break;
        case 58: length=PU_CHUNK; break;
        case 59: length=8; pf.bulk_rc=LIBUSB_ERROR_TIMEOUT; expected=PU_NATIVE; break;
        case 60: length=8; pf.stop_bulk=1; expected=PU_STOPPED; break;
        case 61: t.total_timeout_ms=1; expected=PU_DEADLINE; break;
        case 62: t.ports[1]=9; expected=PU_IDENTITY; break;
        case 63: t.address=9; expected=PU_IDENTITY; break;
        }
        pf.expected=job; pf.expected_length=length;
        struct pu_report r;
        int result=pu_send(&t,job,length,&stop,&r);
        if (result!=expected) fprintf(stderr,"case %u: expected %s got %s\n",c,pu_result_name(expected),pu_result_name(result));
        assert(result==expected && r.result==expected);
        clean(); ++scenarios;
        assert(r.bulk_calls==pf.bulk_calls && r.release_attempted==(int)pf.releases);
        assert(r.claim_attempted==(int)pf.claims);
        if (c==32) assert(r.claim_attempted && !r.claimed && r.claim_rc==LIBUSB_ERROR_BUSY);
        if (expected==PU_ARGUMENT || c==42 || c==43 || c==45 || c==16 || c==61) assert(!pf.init_calls);
        if (c==0) {
            assert(r.all_bytes_confirmed && r.confirmed_bytes==length && pf.bulk_calls==3);
            assert(pf.lengths[0]==PU_CHUNK && pf.lengths[1]==PU_CHUNK && pf.lengths[2]==17);
            assert(pf.controls==3 && pf.claims==1 && pf.releases==1 && r.close_returned && r.exit_returned);
        }
        if (c==1 || c==4 || c==20) assert(r.confirmed_bytes==7 && pf.bulk_calls==1);
        if (c==2) assert(r.confirmed_bytes==PU_CHUNK+4 && pf.bulk_calls==2);
        if (c>=6 && c<=12) assert(r.uncertain_delivery && !r.last_count_known && !r.confirmed_bytes && pf.bulk_calls==1);
        if (c==17 || c==18) assert(r.claimed && !pf.bulk_calls && pf.releases==1);
        if (c==14 || c==19 || c==21 || c==59 || c==60) assert(r.all_bytes_confirmed && result!=PU_OK);
        if (c==19 || c==20) assert(r.release_rc==LIBUSB_ERROR_IO && r.close_returned);
        if (c==57 || c==58) assert(pf.bulk_calls==1 && pf.lengths[0]==length);
        for (unsigned i=1;i<pf.bulk_calls;++i) assert(pf.timeouts[i]<=pf.timeouts[i-1]);
    }
    free(job);
    size_t fixture_bytes=0;
    if (argc==2) {
        FILE *f=fopen(argv[1],"rb"); assert(f);
        assert(!fseek(f,0,SEEK_END)); long n=ftell(f); assert(n>0 && (unsigned long)n<=PU_MAX_JOB);
        assert(!fseek(f,0,SEEK_SET)); job=malloc((size_t)n); assert(job);
        assert(fread(job,1,(size_t)n,f)==(size_t)n); assert(!fclose(f));
        pu_fake_reset(); struct pu_target t=target(); struct pu_report r;
        volatile sig_atomic_t stop=0; pf.stop=&stop; pf.expected=job; pf.expected_length=(size_t)n;
        assert(pu_send(&t,job,(size_t)n,&stop,&r)==PU_OK);
        assert(r.confirmed_bytes==(size_t)n && r.all_bytes_confirmed && pf.copied_bytes==(size_t)n);
        fixture_bytes=(size_t)n; free(job); clean();
    } else assert(argc==1);
    printf("{\"native_cases\":%u,\"fixture_bytes_compared\":%zu,\"live_resources\":0,\"fake_usb\":true}\n",scenarios,fixture_bytes);
    return 0;
}
