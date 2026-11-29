/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "print_jbig_internal.h"

enum { WIDTH = 4800, HEIGHT = 6827, STRIDE = WIDTH / 8, CAPACITY = 65536 };
static unsigned char work[2 * CAPACITY];
static unsigned char raster[HEIGHT * STRIDE];

int main(void) {
    uint32_t position;
    assert(pj_stage_begin(work, CAPACITY, &position) == PJ_OK);
    uint32_t pages_start = position;
    struct pj_page page = {{raster, sizeof(raster), WIDTH, HEIGHT, 128, PJ_TWO_LINE_TP},
                           WIDTH, 600, 600, 9, 7, 0, 0};
    for (int mark = 0; mark < 3; mark++) {
        int left = (2 + mark * 3) * (WIDTH / 16);
        for (int y = HEIGHT / 8; y < 2 * (HEIGHT / 8); y++)
            for (int x = left; x < left + WIDTH / 8; x++)
                raster[y * STRIDE + x / 8] |= 0x80 >> (x % 8);
        assert(pj_stage_page(work, CAPACITY, &position, &page, 1, 1) == PJ_OK);
    }
    assert(pj_stage_end(work, CAPACITY, &position, pages_start, 2) == PJ_OK);
    return fwrite(work, 1, position, stdout) == position ? 0 : 1;
}
