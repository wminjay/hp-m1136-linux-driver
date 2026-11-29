/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_jbig_internal.h"

#include <cups/raster.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { WIDTH = 4800, HEIGHT = 6827, STRIDE = WIDTH / 8 };

struct raster_input {
    FILE *file;
    unsigned char sync[4];
    size_t sync_offset;
    uint64_t bytes;
};

/* Uncompressed CUPS raster reads exactly the requested header or row. Keep
   a count so a partial final header is distinguishable from ordinary EOF. */
static ssize_t read_raster(void *context, unsigned char *buffer, size_t length) {
    struct raster_input *input = context;
    size_t prefix = sizeof(input->sync) - input->sync_offset;
    if (prefix > length) prefix = length;
    if (prefix) {
        memcpy(buffer, input->sync + input->sync_offset, prefix);
        input->sync_offset += prefix;
    }
    size_t bytes = prefix + fread(buffer + prefix, 1, length - prefix, input->file);
    input->bytes += bytes;
    return ferror(input->file) ? -1 : (ssize_t)bytes;
}

static int read_page(cups_raster_t *raster, const cups_page_header2_t *header, unsigned char *bitmap) {
    int black_bits = header->cupsBitsPerColor == 1 && header->cupsColorSpace == CUPS_CSPACE_K;
    int gray_bytes = header->cupsBitsPerColor == 8 &&
        (header->cupsColorSpace == CUPS_CSPACE_W || header->cupsColorSpace == CUPS_CSPACE_SW);
    if ((!black_bits && !gray_bytes) || header->cupsWidth != WIDTH || header->cupsHeight != HEIGHT ||
        header->HWResolution[0] != 600 || header->HWResolution[1] != 600 ||
        header->PageSize[0] != 595 || (header->PageSize[1] != 841 && header->PageSize[1] != 842) ||
        header->cupsBitsPerPixel != header->cupsBitsPerColor || header->cupsNumColors != 1 ||
        header->cupsColorOrder != CUPS_ORDER_CHUNKED || header->Duplex || header->ManualFeed ||
        header->MediaPosition || header->cupsMediaType ||
        header->cupsBytesPerLine != (black_bits ? STRIDE : WIDTH)) return 0;

    unsigned char gray[WIDTH];
    for (size_t y = 0; y < HEIGHT; y++) {
        unsigned char *row = bitmap + STRIDE * y;
        unsigned char *source = black_bits ? row : gray;
        if (cupsRasterReadPixels(raster, source, header->cupsBytesPerLine) != header->cupsBytesPerLine) return 0;
        if (gray_bytes) {
            memset(row, 0, STRIDE);
            for (size_t x = 0; x < WIDTH; x++)
                if (gray[x] < 128) row[x / 8] |= (unsigned char)(0x80 >> (x % 8));
        }
    }
    return 1;
}

static const char *convert(FILE *file) {
    struct raster_input input = {.file = file};
    if (fread(input.sync, 1, sizeof(input.sync), file) != sizeof(input.sync) ||
        (memcmp(input.sync, "RaS3", 4) && memcmp(input.sync, "3SaR", 4)))
        return "Expected uncompressed CUPS Raster version 3";
    cups_raster_t *raster = cupsRasterOpenIO(read_raster, &input, CUPS_RASTER_READ);
    if (!raster) return "Cannot open CUPS raster";

    const char *error = "Cannot allocate print workspace";
    unsigned char *bitmap = malloc(STRIDE * HEIGHT);
    unsigned char *work = malloc(2 * PJ_MAX_OUTPUT);
    uint32_t position;
    if (!bitmap || !work || pj_stage_begin(work, PJ_MAX_OUTPUT, &position) != PJ_OK) goto done;
    const uint32_t pages_start = position;
    struct pj_page page = {{bitmap, STRIDE * HEIGHT, WIDTH, HEIGHT, 128, PJ_TWO_LINE_TP},
                           WIDTH, 600, 600, 9, 7, 0, 0};
    unsigned count = 0, copies = 0, collate = 0;
    for (;;) {
        cups_page_header2_t header;
        uint64_t before = input.bytes;
        if (!cupsRasterReadHeader2(raster, &header)) {
            if (input.bytes == before && feof(file) && !ferror(file) && count) break;
            error = "Incomplete or invalid CUPS raster page header";
            goto done;
        }
        if (++count > PJ_MAX_PAGES || !header.NumCopies || header.NumCopies > 999 || header.Collate > 1) {
            error = "CUPS raster page or copy count out of range";
            goto done;
        }
        if (count == 1) {
            copies = header.NumCopies;
            collate = header.Collate;
        } else if (copies != header.NumCopies || (copies > 1 && collate != (unsigned)header.Collate)) {
            error = "Inconsistent copy settings across CUPS raster pages";
            goto done;
        }
        if (!read_page(raster, &header, bitmap)) {
            error = "Unsupported A4 raster geometry, color format or incomplete pixels";
            goto done;
        }
        if (pj_stage_page(work, PJ_MAX_OUTPUT, &position, &page, collate ? 1 : copies, 1) != PJ_OK) {
            error = "ZJS page encoding exceeded its budget";
            goto done;
        }
    }
    if (pj_stage_end(work, PJ_MAX_OUTPUT, &position, pages_start, collate ? copies : 1) != PJ_OK) {
        error = "ZJS document exceeded its budget";
        goto done;
    }

    error = NULL;
    if (fwrite(work, 1, position, stdout) != position || fflush(stdout) == EOF)
        error = "Cannot write ZJS output";

done:
    free(work);
    free(bitmap);
    cupsRasterClose(raster);
    return error;
}

int main(int argc, char **argv) {
    if (argc != 6 && argc != 7) {
        fputs("ERROR: Expected job-id user title copies options [raster-file]\n", stderr);
        return 1;
    }
    FILE *input = argc == 7 ? fopen(argv[6], "rb") : stdin;
    if (!input) {
        perror("ERROR: Cannot open CUPS raster input");
        return 1;
    }
    const char *error = convert(input);
    if (input != stdin) fclose(input);
    if (!error) return 0;
    fprintf(stderr, "ERROR: %s\n", error);
    return 1;
}
