/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdio.h>
#include <png.h>

enum { WIDTH = 5100, HEIGHT = 7014, ROW_BYTES = WIDTH * 3 };

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    FILE *input = fopen(argv[1], "rb");
    if (!input) return 2;
    png_structp png = png_create_read_struct(PNG_LIBPNG_VER_STRING, NULL, NULL, NULL);
    png_infop info = png ? png_create_info_struct(png) : NULL;
    if (!info || setjmp(png_jmpbuf(png))) return 3;
    png_init_io(png, input);
    png_set_crc_action(png, PNG_CRC_ERROR_QUIT, PNG_CRC_ERROR_QUIT);
    png_read_info(png, info);
    if (png_get_image_width(png, info) != WIDTH || png_get_image_height(png, info) != HEIGHT ||
        png_get_bit_depth(png, info) != 8 || png_get_color_type(png, info) != PNG_COLOR_TYPE_RGB ||
        png_get_interlace_type(png, info) != PNG_INTERLACE_NONE ||
        png_get_rowbytes(png, info) != ROW_BYTES) return 4;
    png_byte row[ROW_BYTES];
    for (unsigned y = 0; y < HEIGHT; ++y) {
        png_read_row(png, row, NULL);
        if (fwrite(row, 1, sizeof(row), stdout) != sizeof(row)) return 5;
    }
    png_read_end(png, info);
    png_destroy_read_struct(&png, &info, NULL);
    if (fgetc(input) != EOF || ferror(input) || fclose(input) || fflush(stdout)) return 6;
    return 0;
}
