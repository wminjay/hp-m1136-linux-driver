/* Offline SANE frontend probe. The worker launched by this test uses modeled USB. */
#include "sane_m1136.c"

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    SANE_Handle handle;
    if (API(open)("flatbed", &handle) != SANE_STATUS_GOOD) return 2;
    const int scan_gray = !strcmp(argv[1], "scan-gray");
    const int scan_lineart = !strcmp(argv[1], "scan-lineart");
    const int scan = !strcmp(argv[1], "scan") || scan_gray || scan_lineart;
    const int gray_no_space = !strcmp(argv[1], "gray-no-space");
    const int gray = !strcmp(argv[1], "gray") || scan_gray || gray_no_space || !strcmp(argv[1], "gray-rounded-right");
    const int lineart = scan_lineart || !strcmp(argv[1], "lineart") || !strcmp(argv[1], "lineart-clipped-origin");
    const int crop = !strcmp(argv[1], "crop");
    char mode[sizeof(SANE_VALUE_SCAN_MODE_LINEART)] = {0};
    strcpy(mode, gray ? SANE_VALUE_SCAN_MODE_GRAY :
                 lineart ? SANE_VALUE_SCAN_MODE_LINEART : SANE_VALUE_SCAN_MODE_COLOR);
    SANE_Word dpi = 600;
    SANE_Word right = fixed_mm(crop ? 849 : 850);
    SANE_Word left = 0, bottom = fixed_mm(1169);
    if (!strcmp(argv[1], "clipped-right")) ++right;
    if (!strcmp(argv[1], "clipped-origin") || !strcmp(argv[1], "lineart-clipped-origin")) --left;
    if (!strcmp(argv[1], "rounded-right") || !strcmp(argv[1], "gray-rounded-right")) --right;
    if (!strcmp(argv[1], "rounded-bottom")) --bottom;
    if (API(control_option)(handle, MODE, SANE_ACTION_SET_VALUE, mode, NULL) ||
        API(control_option)(handle, RESOLUTION, SANE_ACTION_SET_VALUE, &dpi, NULL) ||
        API(control_option)(handle, LEFT, SANE_ACTION_SET_VALUE, &left, NULL) ||
        API(control_option)(handle, BOTTOM, SANE_ACTION_SET_VALUE, &bottom, NULL) ||
        API(control_option)(handle, RIGHT, SANE_ACTION_SET_VALUE, &right, NULL)) return 3;

    if (!strcmp(argv[1], "scan")) {
        SANE_Int info;
        right = fixed_mm(850) + 1;
        if (API(control_option)(handle, RIGHT, SANE_ACTION_SET_VALUE, &right, &info) ||
            !(info & SANE_INFO_INEXACT) || right != fixed_mm(850) ||
            API(control_option)(handle, RIGHT, SANE_ACTION_SET_VALUE, &right, &info) ||
            (info & SANE_INFO_INEXACT)) return 3;
    }

    SANE_Status started = API(start)(handle);
    if (!strcmp(argv[1], "no-space") || gray_no_space) {
        API(close)(handle);
        return started != SANE_STATUS_IO_ERROR;
    }
    if (!scan) {
        API(close)(handle);
        return started != SANE_STATUS_INVAL;
    }
    if (started != SANE_STATUS_GOOD) {
        fprintf(stderr, "SANE start returned %d\n", started);
        return 4;
    }
    SANE_Parameters image;
    const size_t row_bytes = gray ? 5100 : lineart ? 638 : 15300;
    const size_t image_bytes = row_bytes * 7014;
    if (API(get_parameters)(handle, &image) != SANE_STATUS_GOOD ||
        image.pixels_per_line != 5100 || image.lines != 7014 || (size_t)image.bytes_per_line != row_bytes ||
        image.format != (gray || lineart ? SANE_FRAME_GRAY : SANE_FRAME_RGB) ||
        image.depth != (lineart ? 1 : 8) || !image.last_frame) return 5;
    unsigned char bytes[64 * 1024];
    size_t offset = 0;
    SANE_Int count;
    SANE_Status status;
    while ((status = API(read)(handle, bytes, sizeof(bytes), &count)) == SANE_STATUS_GOOD) {
        if (count <= 0 || offset + (size_t)count > image_bytes) return 6;
        for (SANE_Int index = 0; index < count; ++index) {
            size_t row = offset / row_bytes, col = offset % row_bytes;
            unsigned char expected;
            if (gray) {
                expected = (row + 29 * (col % 8)) % 251;
            } else if (lineart) {
                expected = 0;
                for (unsigned bit = 0; bit < 8 && 8 * col + bit < 5100; ++bit)
                    if ((row + 29 * bit) % 251 < 128) expected |= 0x80u >> bit;
            } else {
                unsigned char rgb[] = {(2 * row + 31) % 251, (3 * row + 47) % 251, row % 251};
                expected = rgb[offset % 3];
            }
            if (bytes[index] != expected) return 7;
            ++offset;
        }
    }
    API(close)(handle);
    if (status != SANE_STATUS_EOF || count || offset != image_bytes) return 8;
    printf("SANE %s 5100 x 7014, %zu verified bytes and EOF\n", mode, offset);
    return 0;
}
