/* Independent layout fixture for the documented 64-byte usbmon record.
 * Not kernel code, an ioctl client, a capture tool, or a Pi ABI runtime test. */
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

struct fixture_header {
    uint64_t urb;
    uint8_t event, transfer, endpoint, address;
    uint16_t bus;
    uint8_t setup_flag, data_flag;
    int64_t seconds;
    int32_t microseconds, status;
    uint32_t length, captured;
    uint8_t setup_union[8];
    int32_t interval, start_frame;
    uint32_t transfer_flags, descriptors;
};
#define OFFSET(field, n) _Static_assert(offsetof(struct fixture_header, field)==n, #field " offset")
_Static_assert(sizeof(struct fixture_header)==64, "64-byte header");
OFFSET(urb,0); OFFSET(event,8); OFFSET(transfer,9); OFFSET(endpoint,10);
OFFSET(address,11); OFFSET(bus,12); OFFSET(setup_flag,14); OFFSET(data_flag,15);
OFFSET(seconds,16); OFFSET(microseconds,24); OFFSET(status,28);
OFFSET(length,32); OFFSET(captured,36); OFFSET(setup_union,40);
OFFSET(interval,48); OFFSET(start_frame,52); OFFSET(transfer_flags,56); OFFSET(descriptors,60);

int main(void) {
    struct fixture_header h;
    uint16_t endian=1;
    const unsigned char *bytes=(const unsigned char *)&h;
    memset(&h,0,sizeof(h));
    h.urb=UINT64_C(0x8877665544332211); h.event='C'; h.transfer=3;
    h.endpoint=0x85; h.address=7; h.bus=1; h.setup_flag='-';
    h.seconds=-2; h.microseconds=999999; h.status=-110; h.length=3; h.captured=3;
    printf("{\"size\":%zu,\"pointer_bits\":%zu,\"byteorder\":\"%s\",\"header_hex\":\"",sizeof(h),8*sizeof(void *),
           *(unsigned char *)&endian ? "little" : "big");
    for (size_t i=0;i<sizeof(h);i++) printf("%02x",bytes[i]);
    puts("\"}");
    return 0;
}
