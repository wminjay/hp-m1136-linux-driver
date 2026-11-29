/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include <cups/raster.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define CONVERTER "/usr/lib/cups/filter/rastertopdf"

static ssize_t read_input(void *context, unsigned char *data, size_t size) {
    FILE *file = context;
    size_t count = fread(data, 1, size, file);
    return ferror(file) ? -1 : (ssize_t)count;
}

static int validate(FILE *file) {
    unsigned char prefix[sizeof("RaS2PwgRaster")];
    size_t length = fread(prefix, 1, sizeof(prefix), file);
    int pwg = length == sizeof(prefix) && !memcmp(prefix, "RaS2PwgRaster", sizeof(prefix));
    int apple = length >= 12 && !memcmp(prefix, "UNIRAST\0", 8);
    if ((!pwg && !apple) || fseek(file, 0, SEEK_SET) != 0) return 0;

    uint32_t declared = apple ? (uint32_t)prefix[8] << 24 | (uint32_t)prefix[9] << 16 |
                                (uint32_t)prefix[10] << 8 | prefix[11] : 0;
    if (declared == UINT32_MAX) declared = 0;
    cups_raster_t *raster = cupsRasterOpenIO(read_input, file, CUPS_RASTER_READ);
    if (!raster) return 0;

    unsigned char *row = NULL;
    size_t capacity = 0;
    uint64_t pages = 0;
    cups_page_header2_t header;
    int valid = 0;
    while (cupsRasterReadHeader2(raster, &header)) {
        if (pwg) {
            unsigned count = header.cupsInteger[CUPS_RASTER_PWG_TotalPageCount];
            if (count && count != UINT32_MAX) {
                if (declared && declared != count) goto done;
                declared = count;
            }
        }
        if (++pages > (declared ? declared : UINT32_MAX) || !header.cupsHeight || !header.cupsBytesPerLine ||
            header.cupsColorOrder != CUPS_ORDER_CHUNKED) goto done;
        if (header.cupsBytesPerLine > capacity) {
            unsigned char *next = realloc(row, header.cupsBytesPerLine);
            if (!next) goto done;
            row = next;
            capacity = header.cupsBytesPerLine;
        }
        for (unsigned y = 0; y < header.cupsHeight; ++y)
            if (cupsRasterReadPixels(raster, row, header.cupsBytesPerLine) != header.cupsBytesPerLine) goto done;
    }
    valid = pages && (!declared || pages == declared) && !ferror(file);
done:
    free(row);
    cupsRasterClose(raster);
    return valid;
}

static FILE *spool(FILE *input) {
    FILE *file = tmpfile();
    if (!file) return NULL;
    unsigned char buffer[65536];
    size_t count;
    while ((count = fread(buffer, 1, sizeof(buffer), input)) != 0) {
        if (fwrite(buffer, 1, count, file) != count) break;
    }
    if (!feof(input) || ferror(input) || ferror(file) || fseek(file, 0, SEEK_SET) != 0) {
        fclose(file);
        return NULL;
    }
    return file;
}

int main(int argc, char **argv) {
    if (argc != 6 && argc != 7) {
        fputs("ERROR: Expected job-id user title copies options [raster-file]\n", stderr);
        return 1;
    }
    FILE *file = argc == 7 ? fopen(argv[6], "rb") : spool(stdin);
    if (!file || !validate(file)) {
        fputs("ERROR: Incomplete or invalid PWG/Apple Raster document\n", stderr);
        if (file) fclose(file);
        return 1;
    }
    int fd = fileno(file);
    if (fd != STDIN_FILENO) {
        if (dup2(fd, STDIN_FILENO) < 0) {
            perror("ERROR: Cannot pass validated raster input");
            fclose(file);
            return 1;
        }
        fclose(file);
    }
    if (lseek(STDIN_FILENO, 0, SEEK_SET) < 0) {
        perror("ERROR: Cannot rewind validated raster input");
        return 1;
    }
    argv[6] = NULL;
    execv(CONVERTER, argv);
    perror("ERROR: Cannot launch rastertopdf");
    return 1;
}
