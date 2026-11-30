/* Offline SANE frontend probe. The worker launched by this test uses modeled USB. */
#include "sane_m1136.c"

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    SANE_Handle handle;
    if (API(open)("flatbed", &handle) != SANE_STATUS_GOOD) return 2;
    const int gray = !strcmp(argv[1], "gray");
    const int crop = !strcmp(argv[1], "crop");
    char mode[sizeof(SANE_VALUE_SCAN_MODE_LINEART)] = {0};
    strcpy(mode, gray ? SANE_VALUE_SCAN_MODE_GRAY : SANE_VALUE_SCAN_MODE_COLOR);
    SANE_Word dpi = 600;
    SANE_Word right = fixed_mm(crop ? 849 : 850);
    SANE_Word left = 0, bottom = fixed_mm(1169);
    if (!strcmp(argv[1], "clipped-right")) ++right;
    if (!strcmp(argv[1], "clipped-origin")) --left;
    if (!strcmp(argv[1], "rounded-right")) --right;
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
    if (!strcmp(argv[1], "no-space")) {
        API(close)(handle);
        return started != SANE_STATUS_IO_ERROR;
    }
    if (strcmp(argv[1], "scan")) {
        API(close)(handle);
        return started != SANE_STATUS_INVAL;
    }
    if (started != SANE_STATUS_GOOD) {
        fprintf(stderr, "SANE start returned %d\n", started);
        return 4;
    }
    SANE_Parameters image;
    if (API(get_parameters)(handle, &image) != SANE_STATUS_GOOD ||
        image.pixels_per_line != 5100 || image.lines != 7014 || image.bytes_per_line != 15300 ||
        image.format != SANE_FRAME_RGB || image.depth != 8 || !image.last_frame) return 5;
    unsigned char bytes[64 * 1024];
    size_t offset = 0;
    SANE_Int count;
    SANE_Status status;
    while ((status = API(read)(handle, bytes, sizeof(bytes), &count)) == SANE_STATUS_GOOD) {
        if (count <= 0 || offset + (size_t)count > 107314200) return 6;
        for (SANE_Int index = 0; index < count; ++index) {
            size_t row = offset / 15300;
            unsigned char rgb[] = {(2 * row + 31) % 251, (3 * row + 47) % 251, row % 251};
            if (bytes[index] != rgb[offset % 3]) return 7;
            ++offset;
        }
    }
    API(close)(handle);
    if (status != SANE_STATUS_EOF || count || offset != 107314200) return 8;
    printf("SANE RGB 5100 x 7014, %zu verified bytes and EOF\n", offset);
    return 0;
}
