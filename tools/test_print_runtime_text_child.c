/* Readiness fixture only: no project backend, libusb calls, devices or jobs.
 * Optional self-mutation demonstrates a private text change with unchanged
 * file bytes and final mappings. The modified function is never executed. */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

__attribute__((noinline, used)) static int unused_marker(void) { return 42; }

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "normal") && strcmp(argv[1], "changed"))) return 90;
    if (!strcmp(argv[1], "changed")) {
        uintptr_t address = (uintptr_t)unused_marker;
        uintptr_t page = address & ~(uintptr_t)4095;
        if (sysconf(_SC_PAGESIZE) != 4096 ||
            mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC)) return 91;
        *(volatile unsigned char *)address ^= 1;
        if (mprotect((void *)page, 4096, PROT_READ | PROT_EXEC)) return 92;
    }
    if (write(STDOUT_FILENO, "READY\n", 6) != 6) return 93;
    unsigned char byte;
    /* EOF releases a fixture only; there is no GO or sender behind it. */
    return read(STDIN_FILENO, &byte, 1) == 0 ? 0 : 94;
}
