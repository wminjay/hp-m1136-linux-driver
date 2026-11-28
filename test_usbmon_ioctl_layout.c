/* Fixed-width layout models, NOT a running ARM32 kernel/native pointer ABI. */
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include "analysis/reference-source/linux-6.1-usbmon-reader/ioctl.h"
struct get32 { uint32_t hdr, data, alloc; };
struct get64 { uint64_t hdr, data, alloc; };
struct fetch32 { uint32_t vector, nfetch, nflush; };
struct fetch64 { uint64_t vector; uint32_t nfetch, nflush; };
_Static_assert(sizeof(struct get32)==12 && sizeof(struct get64)==24,"get sizes");
_Static_assert(sizeof(struct fetch32)==12 && sizeof(struct fetch64)==16,"fetch sizes");
_Static_assert(offsetof(struct fetch32,nfetch)==4 && offsetof(struct fetch32,nflush)==8,"32 offsets");
_Static_assert(offsetof(struct fetch64,nfetch)==8 && offsetof(struct fetch64,nflush)==12,"64 offsets");
_Static_assert(_IOW(0x92,10,struct get32)==0x400c920aUL,"getx32");
_Static_assert(_IOW(0x92,10,struct get64)==0x4018920aUL,"getx64");
_Static_assert(_IOWR(0x92,7,struct fetch32)==0xc00c9207UL,"fetch32");
_Static_assert(_IOWR(0x92,7,struct fetch64)==0xc0109207UL,"fetch64");
_Static_assert(_IO(0x92,8)==0x9208UL,"flush");
int main(void) {
    printf("{\"get32\":%lu,\"get64\":%lu,\"fetch32\":%lu,\"fetch64\":%lu,\"flush\":%lu}\n",
        (unsigned long)_IOW(0x92,10,struct get32),(unsigned long)_IOW(0x92,10,struct get64),
        (unsigned long)_IOWR(0x92,7,struct fetch32),(unsigned long)_IOWR(0x92,7,struct fetch64),
        (unsigned long)_IO(0x92,8));
    return 0;
}
