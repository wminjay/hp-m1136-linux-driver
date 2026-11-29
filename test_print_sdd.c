/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_sdd.h"
#include "print_defaults.h"
#include "print_packaging.h"
#include "print_ddi_internal.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef TEST_ZIMF_JOB
#include "print_zimf_job.h"
#endif

static const char *models[] = {
    "HP LaserJet Professional M1136 MFP",
    "HP LaserJet Professional M1139 MFP",
};

const struct pd_services *pd_default_services(void) { return NULL; }

static uint32_t get_u32(const unsigned char *data) {
    return (uint32_t)data[0] | (uint32_t)data[1] << 8 |
           (uint32_t)data[2] << 16 | (uint32_t)data[3] << 24;
}

static int32_t get_i32(const unsigned char *data) {
    uint32_t n = get_u32(data);
    return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}

static unsigned compare(struct psdd_source profile, FILE *file) {
    unsigned char row[64];
    unsigned count = 0;
    size_t length;
    while ((length = fread(row, 1, sizeof(row), file)) != 0) {
        assert(length == sizeof(row));
        uint32_t model = get_u32(row);
        assert(model < sizeof(models) / sizeof(*models));
        profile.model = models[model];
        profile.country = get_i32(row + 4);
        profile.measure = get_i32(row + 8);
        int32_t id = get_i32(row + 12);
        uint32_t orientation = get_u32(row + 16);
        int32_t area[6];
        struct pp_paper paper;
        assert(psdd_paper_area(&profile, id, orientation, area, &paper) == get_u32(row + 20));
        for (unsigned i = 0; i < 6; ++i)
            assert(area[i] == get_i32(row + 24 + i * 4));
        assert(paper.id == get_i32(row + 48));
        assert(paper.width == get_i32(row + 52));
        assert(paper.height == get_i32(row + 56));
        assert(paper.unit == get_i32(row + 60));
        struct pp_paper fixed;
        assert(psdd_paper_size(&profile, id, &fixed));
        assert(fixed.id == paper.id && fixed.unit == paper.unit);
        assert(fixed.width == (orientation ? paper.width : paper.height));
        assert(fixed.height == (orientation ? paper.height : paper.width));
        ++count;
    }
    assert(feof(file) && !ferror(file) && count);
    return count;
}

static void check_overrides(void) {
    static const char text[] =
        "  ; comment\r\n[DefaultPrinter]\r\nPaperSize=base\r\n"
        "MarginEnglish=7,8,9,10\r\nMarginMetric=11,12,13,14\r\n"
        "[Model]\r\nPaperSize = \"custom\"\r\nPaperArea=area\r\n"
        "[base]\r\n9=2000,3000,2\r\n"
        "[custom]\r\n9=2100,3100,2\r\n"
        "[area]\r\n9=100,200,1800,2800\r\n"
        "1=1,1,9000,9999\r\n";
    struct psdd_source source = {text, sizeof(text) - 1, "model", 2, 0};
    struct psdd_value selected = psdd_lookup(&source, " MODEL", "PaperSize");
    assert(!selected.data);
    selected = psdd_lookup(&source, "MoDeL", "papersize");
    assert(selected.bytes == 6 && !memcmp(selected.data, "custom", 6));
    struct pp_paper paper;
    int32_t area[6];
    assert(psdd_paper_area(&source, 9, 0, area, &paper));
    assert(paper.width == 3100 && paper.height == 2100);
    assert(area[2] == 300 && area[3] == 100 && area[4] == 2900 && area[5] == 1800);
    assert(!psdd_paper_area(&source, 1, 1, area, &paper));
    source.model = "Other";
    assert(psdd_paper_area(&source, 9, 1, area, &paper));
    assert(paper.width == 2000 && area[2] == 11 && area[5] == 2986);

    const char truncated[] = {'[','a',']','\n','b','=','4'};
    source.data = truncated;
    source.bytes = sizeof(truncated);
    selected = psdd_lookup(&source, "a", "b");
    assert(selected.bytes == 1 && *selected.data == '4');
    source.bytes--;
    selected = psdd_lookup(&source, "a", "b");
    assert(selected.bytes == 0);
}

struct pipeline {
    struct psdd_config config;
    struct pm_services packaging;
};

static unsigned char *allocate(void *context, uint32_t kind, uint32_t bytes) {
    (void)context;
    (void)kind;
    return calloc(1, bytes);
}

static uint32_t release(void *context, uint32_t kind, unsigned char *data) {
    (void)context;
    (void)kind;
    free(data);
    return 1;
}

static uint32_t ascii(void *context, uint32_t to_wide, const unsigned char *src,
                      uint32_t available, unsigned char *out, uint32_t capacity) {
    (void)context;
    for (uint32_t i = 0; i < capacity && i < available / (to_wide ? 1 : 2); i++) {
        unsigned char c = src[i * (to_wide ? 1 : 2)];
        if (to_wide) {
            out[i * 2] = c;
            out[i * 2 + 1] = 0;
        } else {
            out[i] = c;
        }
        if (!c)
            return i + 1;
    }
    return 0;
}

static int32_t defaults(void *context, const uint16_t *device, unsigned char *out,
                        uint32_t capacity) {
    (void)device;
    const struct pipeline *pipeline = context;
    return psdd_defaults_w(&pipeline->config, &pipeline->packaging, out, capacity);
}

#ifdef TEST_ZIMF_JOB
struct test_wire {
    unsigned char data[4096];
    uint32_t count;
};

static void *job_allocate(void *context, uint32_t bytes) {
    return allocate(context, 0, bytes);
}

static void job_release(void *context, void *data) {
    release(context, 0, data);
}

static uint32_t write_wire(void *context, void *printer, const unsigned char *data,
                           uint32_t count, uint32_t *used) {
    (void)printer;
    struct test_wire *wire = context;
    assert(count <= sizeof(wire->data) - wire->count);
    memcpy(wire->data + wire->count, data, count);
    wire->count += count;
    *used = count;
    return 1;
}

static void check_mode_job(const struct pm_buffer *mode, const struct pd_config *config) {
    struct test_wire wire = {0};
    struct pd_services services = {.context = &wire, .allocate = job_allocate,
        .release = job_release, .write = write_wire};
    unsigned char raster[96];
    struct pd_surface surface = {.sizlBitmap = {32, 1}, .iBitmapFormat = 5,
        .cjBits = sizeof(raster), .lDelta = sizeof(raster), .pvBits = raster, .pvScan0 = raster};
    uint32_t public_bytes = mode->data[68] | (uint32_t)mode->data[69] << 8;
    struct pd_document *doc = pd_doc_start(&services, NULL, mode->data,
        public_bytes + config->private_offset, NULL, NULL, &surface);
    assert(doc && pd_doc_page_start(doc, &surface) && pd_doc_send(doc, &surface));
    assert(pd_doc_finish(doc, 0, &surface));
    pd_doc_delete(doc);

    struct pz_allocator allocator = {NULL, job_allocate, job_release};
    unsigned char output[1024], reference[1024], scratch[2048];
    unsigned char white[4] = {0};
    struct pj_page page = {{white, sizeof(white), 32, 1, 128, PJ_TWO_LINE_TP},
        32, 600, 400, 9, 7, 0, 0};
    uint32_t used, expected;
    assert(pz_build_m1136_job(&allocator, wire.data, wire.count, output, sizeof(output), &used) == PZ_OK);
    assert(pj_build_job(&page, 1, 1, reference, sizeof(reference), &expected, scratch, sizeof(scratch)) == PJ_OK);
    assert(used == expected && !memcmp(output, reference, used));
}

#ifdef TEST_ZIMF_FULL_A4
struct full_a4 {
    FILE *spool;
    uint32_t bitmap_bytes, live_bitmaps, peak_bitmaps;
    void *bitmap;
};

static uint32_t write_spool(void *context, void *printer, const unsigned char *data,
                            uint32_t count, uint32_t *used) {
    (void)printer;
    FILE *spool = context;
    *used = (uint32_t)fwrite(data, 1, count, spool);
    return *used == count;
}

static uint32_t read_spool(void *context, unsigned char *data, uint32_t count, uint32_t *used) {
    FILE *spool = context;
    *used = (uint32_t)fread(data, 1, count, spool);
    return ferror(spool) ? PZ_CALLBACK : PZ_OK;
}

static void *a4_allocate(void *context, uint32_t bytes) {
    struct full_a4 *a4 = context;
    void *memory = malloc(bytes);
    assert(memory);
    if (bytes == a4->bitmap_bytes) {
        assert(!a4->bitmap);
        a4->bitmap = memory;
        if (++a4->live_bitmaps > a4->peak_bitmaps) a4->peak_bitmaps = a4->live_bitmaps;
    }
    return memory;
}

static void a4_release(void *context, void *memory) {
    struct full_a4 *a4 = context;
    if (memory == a4->bitmap) {
        a4->bitmap = NULL;
        a4->live_bitmaps--;
    }
    free(memory);
}

static void check_full_a4(const struct pm_buffer *mode, const struct pd_config *config) {
    enum { PAGES = 3, CAPACITY = 32768, END_BYTES = 16 };
    const uint32_t prefix_bytes = sizeof("\033E\033%-12345X@PJL ENTER LANGUAGE=ZJS\nJZJZ") - 1 + 52;
    uint32_t width = config->width, height = config->height;
    uint32_t packed_stride = ((width + 31) / 32) * 4, stride = (width * 3 + 3) & ~3u;
    struct full_a4 a4 = { .spool = tmpfile(), .bitmap_bytes = packed_stride * height };
    assert(a4.spool && a4.bitmap_bytes <= PJ_MAX_PIXELS / 8 &&
           PAGES * a4.bitmap_bytes > PJ_MAX_PIXELS / 8);
    unsigned char *raster = malloc(stride * height), *packed = calloc(1, a4.bitmap_bytes);
    assert(raster && packed);
    struct pd_services services = {.context = a4.spool, .allocate = job_allocate,
        .release = job_release, .write = write_spool};
    struct pd_surface surface = {.sizlBitmap = {(int32_t)width, (int32_t)height},
        .iBitmapFormat = 5, .cjBits = stride * height, .lDelta = (int32_t)stride,
        .pvBits = raster, .pvScan0 = raster};
    uint32_t public_bytes = mode->data[68] | (uint32_t)mode->data[69] << 8;
    struct pd_document *doc = pd_doc_start(&services, NULL, mode->data,
        public_bytes + config->private_offset, NULL, NULL, &surface);
    assert(doc);

    static unsigned char output[CAPACITY], expected[CAPACITY], single[CAPACITY], scratch[2 * CAPACITY];
    uint32_t expected_bytes = 0, single_bytes = 0;
    struct pj_page page = {{packed, a4.bitmap_bytes, packed_stride * 8, height, 128, PJ_TWO_LINE_TP},
        width, 600, 400, 9, 7, 0, 0};
    for (uint32_t i = 0; i < PAGES; i++) {
        assert(pd_doc_page_start(doc, &surface));
        uint32_t x = i * 31 + 1, y = i * 233 + 2;
        memset(raster + y * stride + x * 3, 0, 3);
        assert(pd_doc_send(doc, &surface));

        packed[y * packed_stride + x / 8] = (unsigned char)(128 >> (x % 8));
        assert(pj_build_job(&page, 1, 1, single, sizeof(single), &single_bytes,
            scratch, sizeof(scratch)) == PJ_OK);
        packed[y * packed_stride + x / 8] = 0;
        uint32_t start = i ? prefix_bytes : 0, bytes = single_bytes - start - END_BYTES;
        assert(bytes + END_BYTES <= sizeof(expected) - expected_bytes);
        memcpy(expected + expected_bytes, single + start, bytes);
        expected_bytes += bytes;
    }
    memcpy(expected + expected_bytes, single + single_bytes - END_BYTES, END_BYTES);
    expected_bytes += END_BYTES;
    assert(pd_doc_finish(doc, 0, &surface));
    pd_doc_delete(doc);
    free(packed);
    free(raster);

    long wire_bytes = ftell(a4.spool);
    assert(wire_bytes > 0 && !fseek(a4.spool, 0, SEEK_SET));
    struct pz_allocator allocator = {&a4, a4_allocate, a4_release};
    uint32_t used;
    assert(pz_build_m1136_job_reader(&allocator, read_spool, a4.spool,
        output, sizeof(output), &used) == PZ_OK);
    assert(used == expected_bytes && !memcmp(expected, output, used));
    assert(a4.peak_bitmaps == 1 && !a4.live_bitmaps && !a4.bitmap && !fclose(a4.spool));
    printf("%d SDD A4 pages, %u x %u, %ld ZIMF bytes, %u ZJS bytes, one live bitmap\n",
        PAGES, width, height, wire_bytes, used);
}
#endif
#endif

static void check_pipeline(struct psdd_source *profile, int package) {
    const struct gs_source environment = {
        .printer_name = profile->model, .printer_name_bytes = (uint32_t)strlen(profile->model) + 1,
        .device_name = "M1136", .device_name_bytes = 6,
    };
    struct pipeline pipeline;
    assert(psdd_resolve(&pipeline.config, profile, &environment));
    const struct psdd_config *p = &pipeline.config;
    assert(p->base.bin_count == (package ? 2u : 5u) && p->bins[0] == 7 &&
           p->bins[1] == 4 && (package || p->bins[4] == 2));
    assert(p->base.paper_count == 18 && p->papers[0] == 1 && p->papers[17] == 27);
    assert(p->base.resolution_count == 1 && p->resolutions[0].x == 600 &&
           p->resolutions[0].y == 600 && !p->base.has_x);
    if (package) {
        assert(p->validation.field_count == 11 && p->fields[8] == 14 && p->fields[9] == 16 &&
               p->fields[10] == 26 && p->collate_supported &&
               p->validation.media_count == 12 && p->media[0] == 1 && p->media[11] == 512 &&
               p->validation.nup_count == 1 && !p->nup[0]);
    } else {
        assert(p->validation.field_count == 9 && p->fields[8] == 16 &&
               p->validation.media_count == 12 && p->media[11] == 512 &&
               p->validation.nup_count == 6 && p->nup[5] == 16);
    }
    assert(p->device.default_dpi == 600 && p->device.sspr == 1 &&
           p->device.margin_units == 118 && p->device.margins[3] == 47 &&
           (p->device.printer_flags & 1));
    pipeline.packaging = (struct pm_services){
        .context = &pipeline, .parameters = &pipeline.config.page,
        .allocate = allocate, .release = release, .defaults = defaults, .text = ascii,
    };

    unsigned char standard[1040];
    assert(psdd_defaults_w(p, NULL, NULL, 0) == sizeof(standard));
    memset(standard, 0xab, sizeof(standard));
    assert(!psdd_defaults_w(p, &pipeline.packaging, standard, sizeof(standard) - 1));
    assert(standard[0] == 0xab && standard[sizeof(standard) - 1] == 0xab);
    assert(psdd_defaults_w(p, &pipeline.packaging, standard, sizeof(standard)));
    assert(gm_confirm(standard, sizeof(standard), PP_UNICODE));
    if (package) assert((get_u32(standard + 72) & 0x02000000) && get_u32(standard + 196) == 1);
    assert(get_u32(standard + 220 + 0xa0) == 0x10041a);
    assert(get_u32(standard + 220 + 0x140) == 0);
    const struct pm_request request = {.event = 3, .mode = standard, .mode_bytes = sizeof(standard)};
    struct pm_buffer result;
    assert(pm_event(&request, &pipeline.packaging, &result));
    struct pd_config config;
    assert(pd_parse_devmode(result.data, result.bytes, 0, &config));
    struct pp_paper paper;
    int32_t area[6];
    assert(psdd_paper_area(profile, 9, 1, area, &paper));
    struct pp_dimensions geometry;
    assert(pp_dimensions(&geometry, 600, 600, 0, &paper, area, 0));
    assert(config.caps.ulLogPixelsX == 600 && config.caps.ulLogPixelsY == 600);
    assert(config.caps.ulHorzSize == (uint32_t)geometry.mm_x);
    assert(config.caps.ulVertSize == (uint32_t)geometry.mm_y);
#ifdef TEST_ZIMF_JOB
    check_mode_job(&result, &config);
#ifdef TEST_ZIMF_FULL_A4
    check_full_a4(&result, &config);
#endif
#endif
    const struct pm_request post = {.event = 4, .mode = result.data};
    assert(pm_event(&post, &pipeline.packaging, NULL));
    const struct pm_request fallback = {.event = 3};
    assert(pm_event(&fallback, &pipeline.packaging, &result));
    assert(pd_parse_devmode(result.data, result.bytes, 0, &config));
#ifdef TEST_ZIMF_JOB
    check_mode_job(&result, &config);
    puts("Both SDD-backed W mode paths matched A4 ZJS with the SD 400 dpi Y override");
#endif
    const struct pm_request fallback_post = {.event = 4, .mode = result.data};
    assert(pm_event(&fallback_post, &pipeline.packaging, NULL));

}

static uint32_t reference_word(FILE *reference) {
    unsigned char word[4];
    assert(fread(word, 1, sizeof(word), reference) == sizeof(word));
    return get_u32(word);
}

static void check_list(FILE *reference, uint32_t count, const int32_t *values) {
    assert(reference_word(reference) == count);
    for (uint32_t i = 0; i < count; ++i)
        assert(reference_word(reference) == (uint32_t)values[i]);
}

static void check_profile_overrides(void) {
    static const char data[] =
        "[DefaultPrinter]\n"
        "Bins=7,4\nPapers=1,5,9,512\nFields=1,2,3,4,9,10,13\n"
        "Source=7\nDefaultFeed=7\nPrintQuality=600\nResolution=600\n"
        "BitFlags=0x60\nCompression=JBIG\n"
        "[M]\nSource=4\nDefaultFeed=4\nPrintQuality=300\n"
        "Bin4=5\nResolutionXY=300,600,600,1200\n"
        "[PapersPerBin]\n7=5,9\n";
    const struct psdd_source source = {data, sizeof(data) - 1, "M", 86, 0};
    const struct gs_source environment = {
        .printer_name = "Q", .printer_name_bytes = 2,
    };
    struct psdd_config config;
    assert(psdd_resolve(&config, &source, &environment));
    assert(config.base.paper_count == 3 && config.papers[0] == 5 &&
           config.papers[1] == 9 && config.papers[2] == 512);
    assert(config.validation.feed == 4 && config.validation.quality == 300);
    assert(config.base.resolution_count == 2 &&
           config.resolutions[0].x == 300 && config.resolutions[0].y == 600 &&
           config.resolutions[1].x == 600 && config.resolutions[1].y == 1200);
    unsigned char mode[156 + 0x334] = {0};
    assert(gs_defaults(mode, sizeof(mode), &config.defaults));
    assert(mode[46] == 5 && mode[56] == 4 && mode[58] == (300 & 255));
    assert(get_u32(mode + 156 + 0xa0) == 0x60 && get_u32(mode + 156 + 0x38) == 0);
}

static void check_profile(struct psdd_source source, FILE *reference) {
    const struct gs_source environment = {
        .printer_name = "Fixture printer", .printer_name_bytes = sizeof("Fixture printer"),
        .device_name = "Fixture device", .device_name_bytes = sizeof("Fixture device"),
        .version_present = 1, .os_major = 10, .os_platform = 2, .driver_version = 0x600,
        .timeout = 15, .retry = 45,
    };
    struct psdd_config config;
    assert(psdd_resolve(&config, &source, &environment));
    check_list(reference, config.base.bin_count, config.bins);
    check_list(reference, config.base.paper_count, config.papers);
    check_list(reference, config.validation.media_count, config.media);
    assert(reference_word(reference) == config.base.resolution_count * 2);
    for (uint32_t i = 0; i < config.base.resolution_count; ++i) {
        assert(reference_word(reference) == (uint32_t)config.resolutions[i].x);
        assert(reference_word(reference) == (uint32_t)config.resolutions[i].y);
    }
    check_list(reference, config.validation.nup_count, config.nup);
    assert(reference_word(reference) == config.validation.field_count);
    for (uint32_t i = 0; i < config.validation.field_count; ++i)
        assert(reference_word(reference) == config.fields[i]);
    for (unsigned i = 0; i < 3; ++i) {
        source.country = (int32_t)reference_word(reference);
        source.measure = (int32_t)reference_word(reference);
        unsigned char expected[156 + 0x334], actual[sizeof(expected)] = {0};
        assert(fread(expected, 1, sizeof(expected), reference) == sizeof(expected));
        assert(psdd_resolve(&config, &source, &environment));
        assert(gs_defaults(actual, sizeof(actual), &config.defaults));
        for (unsigned j = 0; j < sizeof(expected); ++j) {
            if (actual[j] != expected[j])
                fprintf(stderr, "country %d mode byte %u: %02x != %02x\n",
                        source.country, j, actual[j], expected[j]);
            assert(actual[j] == expected[j]);
        }
    }
    assert(fgetc(reference) == EOF && feof(reference) && !ferror(reference));
    puts("Six original profile lists and three complete ANSI defaults matched");
}

int main(int argc, char **argv) {
    assert(argc == 3 || argc == 4);
    FILE *sdd = fopen(argv[1], "rb");
    assert(sdd);
    assert(!fseek(sdd, 0, SEEK_END));
    long size = ftell(sdd);
    assert(size > 0 && size < 1024 * 1024);
    rewind(sdd);
    char *data = malloc((size_t)size);
    assert(data && fread(data, 1, (size_t)size, sdd) == (size_t)size);
    assert(!fclose(sdd));
    FILE *reference = fopen(argv[2], "rb");
    assert(reference);
    struct psdd_source source = {data, (size_t)size, models[0], 86, 0};
    const unsigned count = compare(source, reference);
    assert(!fclose(reference));
    check_overrides();
    int package = argc == 4 && !strcmp(argv[3], "--package");
    if (package) source.model = "M1136 Independent Print";
    check_pipeline(&source, package);
    check_profile_overrides();
    if (argc == 4 && !package) {
        reference = fopen(argv[3], "rb");
        assert(reference);
        check_profile(source, reference);
        assert(!fclose(reference));
    }
    free(data);
    printf("%u original geometry comparisons and SDD-backed PDEV pipeline passed\n", count);
    return 0;
}
