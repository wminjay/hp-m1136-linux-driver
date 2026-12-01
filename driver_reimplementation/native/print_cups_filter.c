/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include "print_jbig_internal.h"

#include <cups/raster.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { MAX_WIDTH = 4900, MAX_HEIGHT = 8200, MAX_STRIDE = (MAX_WIDTH + 31) / 32 * 4 };
/* Private page options in the uncompressed CUPS Raster header. Zero-filled
   fields from older PPDs keep toner save off and RET enabled. */
enum { TONER_SAVE = 9, RET_DISABLED = 10 };
enum { RENDER_TOKEN_SIZE = 32 };

struct paper {
    unsigned points_x, points_y_min, points_y_max, width, height, zjs;
};

static const struct paper *select_paper(const cups_page_header2_t *header) {
    /* Preserve the tested A4 geometry. Letter and Legal use the model's
       12-point margins at 600 dpi. */
    static const struct paper media[] = {
        {595, 841, 842, 4800, 6827, 9},
        {612, 792, 792, 4900, 6400, 2},
        {612, 1008, 1008, 4900, 8200, 3},
        /* Exact Bookworm, newer Ubuntu and macOS CUPS header variants. */
        {298, 420, 420, 2283, 3300, 24},
        {298, 420, 420, 2280, 3296, 24},
        {420, 595, 595, 3300, 4758, 25},
        {420, 595, 595, 3296, 4761, 25},
        {283, 420, 420, 2158, 3300, 71},
        {283, 420, 420, 2162, 3296, 71},
        {420, 567, 567, 3300, 4525, 72},
        {420, 567, 567, 3296, 4525, 72},
        {516, 728, 729, 4002, 5814, 96}, /* JB5 shares code 96 with Monarch. */
        {516, 729, 729, 3999, 5812, 96},
        {522, 756, 756, 4150, 6100, 1},
        {553, 765, 765, 4308, 6117, 34},
        {553, 765, 765, 4306, 6120, 34},
        {522, 737, 737, 4150, 5942, 89},
        {522, 737, 737, 4147, 5942, 89},
        {558, 774, 774, 4450, 6250, 17},
        {612, 936, 936, 4900, 7600, 10},
        {279, 540, 540, 2025, 4242, 96},
        {311, 623, 623, 2298, 4938, 27},
        {312, 624, 624, 2298, 4938, 27},
        {297, 684, 684, 2275, 5500, 81},
        {459, 649, 649, 3625, 5208, 91},
        {459, 649, 649, 3627, 5210, 91},
        {499, 709, 709, 3958, 5708, 100},
        {499, 709, 709, 3958, 5706, 100},
    };
    for (size_t i = 0; i < sizeof(media) / sizeof(*media); ++i) {
        const struct paper *paper = &media[i];
        if (header->PageSize[0] == paper->points_x &&
            header->PageSize[1] >= paper->points_y_min && header->PageSize[1] <= paper->points_y_max &&
            header->cupsWidth == paper->width && header->cupsHeight == paper->height) return paper;
    }
    return NULL;
}

static int supported_media(unsigned type) {
    /* ZJS media codes from the Windows profile, with the existing CUPS plain code. */
    switch (type) {
        case 0: case 258: case 282: case 262: case 283: case 2:
        case 265: case 513: case 514: case 515: case 512: case 267:
            return 1;
        default:
            return 0;
    }
}

struct raster_input {
    FILE *file;
    unsigned char sync[4];
    size_t sync_offset;
    uint64_t bytes;
    uint64_t header_start;
    unsigned char header_prefix[RENDER_TOKEN_SIZE];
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
    uint64_t offset = input->bytes - input->header_start;
    if (offset < sizeof(input->header_prefix)) {
        size_t capture = sizeof(input->header_prefix) - (size_t)offset;
        if (capture > bytes) capture = bytes;
        memcpy(input->header_prefix + offset, buffer, capture);
    }
    input->bytes += bytes;
    return ferror(input->file) ? -1 : (ssize_t)bytes;
}

static int read_page(cups_raster_t *raster, const cups_page_header2_t *header,
                     unsigned char *bitmap, const struct paper *paper, unsigned stride) {
    int black_bits = header->cupsBitsPerColor == 1 && header->cupsColorSpace == CUPS_CSPACE_K;
    int gray_bytes = header->cupsBitsPerColor == 8 &&
        (header->cupsColorSpace == CUPS_CSPACE_W || header->cupsColorSpace == CUPS_CSPACE_SW);
    unsigned black_bytes = (paper->width + 7) / 8;
    if ((!black_bits && !gray_bytes) ||
        header->HWResolution[0] != 600 || header->HWResolution[1] != 600 ||
        header->cupsBitsPerPixel != header->cupsBitsPerColor || header->cupsNumColors != 1 ||
        header->cupsColorOrder != CUPS_ORDER_CHUNKED || header->Duplex ||
        header->cupsBytesPerLine != (black_bits ? black_bytes : paper->width)) return 0;

    unsigned char gray[MAX_WIDTH];
    for (size_t y = 0; y < paper->height; y++) {
        unsigned char *row = bitmap + stride * y;
        unsigned char *source = black_bits ? row : gray;
        if (cupsRasterReadPixels(raster, source, header->cupsBytesPerLine) != header->cupsBytesPerLine) return 0;
        if (black_bits) {
            if (paper->width % 8) row[black_bytes - 1] &= (unsigned char)(0xffu << (8 - paper->width % 8));
            memset(row + black_bytes, 0, stride - black_bytes);
        } else {
            memset(row, 0, stride);
            for (size_t x = 0; x < paper->width; x++)
                if (gray[x] < 128) row[x / 8] |= (unsigned char)(0x80 >> (x % 8));
        }
    }
    return 1;
}

static int read_render_token(const char *token_path, unsigned char *token) {
    struct stat info;
    int fd = open(token_path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    int ok = !fstat(fd, &info) && S_ISREG(info.st_mode) && info.st_uid == 0 &&
        (info.st_mode & 07777) == 0640 && info.st_size == RENDER_TOKEN_SIZE &&
        read(fd, token, RENDER_TOKEN_SIZE) == RENDER_TOKEN_SIZE;
    close(fd);
    return ok;
}

static int write_render_header(const unsigned char *token, uint32_t length) {
    unsigned char header[RENDER_TOKEN_SIZE + 4];
    memcpy(header, token, RENDER_TOKEN_SIZE);
    for (int i = 0; i < 4; ++i)
        header[RENDER_TOKEN_SIZE + i] = (unsigned char)(length >> (24 - 8 * i));
    return fwrite(header, 1, sizeof(header), stdout) == sizeof(header);
}

static const char *convert(FILE *file) {
    unsigned char token[RENDER_TOKEN_SIZE];
    const char *token_path = getenv("M1136_RENDER_TOKEN_FILE");
    const char *content_type = getenv("CONTENT_TYPE");
    /* Direct CUPS raster skips Ghostscript, including when CUPS decompresses it. */
    int direct_raster = content_type && !strcmp(content_type, "application/vnd.cups-raster");
    int require_footer = token_path && !direct_raster;
    if (token_path && !read_render_token(token_path, token))
        return "Cannot read private CUPS render token";
    struct raster_input input = {.file = file};
    if (fread(input.sync, 1, sizeof(input.sync), file) != sizeof(input.sync))
        return "Expected uncompressed CUPS Raster version 3";
    if (require_footer && content_type && !strcmp(content_type, "application/pdf") &&
        !memcmp(input.sync, "M13E", 4)) {
        unsigned char receipt[RENDER_TOKEN_SIZE];
        if (fread(receipt, 1, sizeof(receipt), file) != sizeof(receipt) ||
            memcmp(receipt, token, sizeof(receipt)) || fgetc(file) != EOF || !feof(file) || ferror(file))
            return "Incomplete or invalid private CUPS empty selection";
        if (!write_render_header(token, 0) || fflush(stdout) == EOF)
            return "Cannot write private CUPS empty selection";
        return NULL;
    }
    if (memcmp(input.sync, "RaS3", 4) && memcmp(input.sync, "3SaR", 4))
        return "Expected uncompressed CUPS Raster version 3";
    cups_raster_t *raster = cupsRasterOpenIO(read_raster, &input, CUPS_RASTER_READ);
    if (!raster) return "Cannot open CUPS raster";

    const char *error = "Cannot allocate print workspace";
    unsigned char *bitmap = malloc(MAX_STRIDE * MAX_HEIGHT);
    unsigned char *work = malloc(2 * PJ_MAX_OUTPUT);
    uint32_t position;
    if (!bitmap || !work || pj_stage_begin(work, PJ_MAX_OUTPUT, &position) != PJ_OK) goto done;
    const uint32_t pages_start = position;
    int has_page = 0;
    unsigned copies = 0, collate = 0;
    for (;;) {
        cups_page_header2_t header;
        input.header_start = input.bytes;
        if (!cupsRasterReadHeader2(raster, &header)) {
            uint64_t tail = input.bytes - input.header_start;
            int complete = require_footer ? tail == RENDER_TOKEN_SIZE &&
                !memcmp(input.header_prefix, token, RENDER_TOKEN_SIZE) : tail == 0;
            if (complete && feof(file) && !ferror(file) && has_page) break;
            error = require_footer ? "Incomplete private CUPS raster or missing renderer success receipt" :
                "Incomplete or invalid CUPS raster page header";
            goto done;
        }
        if (!header.NumCopies || header.NumCopies > 999 || header.Collate > 1) {
            error = "CUPS raster copy count out of range";
            goto done;
        }
        if (!has_page) {
            copies = header.NumCopies;
            collate = header.Collate;
        } else if (copies != header.NumCopies || (copies > 1 && collate != (unsigned)header.Collate)) {
            error = "Inconsistent copy settings across CUPS raster pages";
            goto done;
        }
        const struct paper *paper = select_paper(&header);
        if (!paper) {
            error = "Unsupported raster paper size or geometry";
            goto done;
        }
        if (!supported_media(header.cupsMediaType)) {
            error = "Unsupported raster media type";
            goto done;
        }
        /* Older PPDs leave MediaPosition at zero for automatic selection. */
        unsigned source = header.MediaPosition ? header.MediaPosition : 7;
        if (header.ManualFeed || (source != 2 && source != 7)) {
            error = "Unsupported raster input source";
            goto done;
        }
        unsigned toner_save = header.cupsInteger[TONER_SAVE];
        unsigned ret_disabled = header.cupsInteger[RET_DISABLED];
        if (toner_save > 1 || ret_disabled > 1) {
            error = "Unsupported raster toner save or RET setting";
            goto done;
        }
        unsigned stride = (paper->width + 31) / 32 * 4;
        struct pj_page page = {{bitmap, stride * paper->height, stride * 8, paper->height, 128, PJ_TWO_LINE_TP},
                               paper->width, 600, 600, paper->zjs, source, header.cupsMediaType, toner_save};
        if (!read_page(raster, &header, bitmap, paper, stride)) {
            error = "Unsupported raster color format, settings or incomplete pixels";
            goto done;
        }
        /* CUPS may expand copies into more raster pages than the offline API
           accepts in a page array. Each encoded page consumes the job budget. */
        if (pj_stage_page(work, PJ_MAX_OUTPUT, &position, &page, collate ? 1 : copies, !ret_disabled) != PJ_OK) {
            error = "ZJS page encoding exceeded its budget";
            goto done;
        }
        has_page = 1;
    }
    if (pj_stage_end(work, PJ_MAX_OUTPUT, &position, pages_start, collate ? copies : 1) != PJ_OK) {
        error = "ZJS document exceeded its budget";
        goto done;
    }

    if (token_path && !write_render_header(token, position)) {
        error = "Cannot write private CUPS render header";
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
