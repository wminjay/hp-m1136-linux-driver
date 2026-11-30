#include <cups/raster.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    cups_page_header2_t header = {0};
    if (!cupsRasterInitPWGHeader(&header, pwgMediaForPWG("iso_a4_210x297mm"),
                                "sgray_8", 150, 150, "one-sided", NULL)) return 2;
    header.cupsInteger[CUPS_RASTER_PWG_TotalPageCount] = 1;
    unsigned char *row = malloc(header.cupsBytesPerLine);
    int fd = open(argv[2], O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (!row || fd < 0) return 3;
    cups_raster_t *raster = cupsRasterOpen(fd, !strcmp(argv[1], "pwg") ?
                                          CUPS_RASTER_WRITE_PWG : CUPS_RASTER_WRITE_APPLE);
    if (!raster || !cupsRasterWriteHeader2(raster, &header)) return 4;
    for (unsigned y = 0; y < header.cupsHeight; ++y) {
        memset(row, 255, header.cupsBytesPerLine);
        if (y >= 150 && y < 210) memset(row + 140, 0, 650);
        if (cupsRasterWritePixels(raster, row, header.cupsBytesPerLine) != header.cupsBytesPerLine) return 5;
    }
    cupsRasterClose(raster);
    free(row);
    return close(fd) == 0 ? 0 : 6;
}
