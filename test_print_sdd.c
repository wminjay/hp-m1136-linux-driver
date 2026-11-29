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
    struct gs_source defaults;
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
    unsigned char ansi[156 + 0x334] = {0};
    if (!out)
        return (int32_t)sizeof(ansi) + 64;
    struct pm_buffer converted;
    return gs_defaults(ansi, sizeof(ansi), &pipeline->defaults) &&
           pm_convert(ansi, sizeof(ansi), PP_ANSI, out, capacity,
                      &pipeline->packaging, &converted);
}

static uint32_t validate_parameters(void *context, unsigned char *mode,
                                    uint32_t bytes, uint32_t layout) {
    return pp_validate(mode, bytes, layout, context);
}

static void check_pipeline(struct psdd_source *profile) {
    const int32_t bins[] = {7, 4, 1, 3, 2};
    const int32_t papers[] = {1, 9};
    const struct pp_resolution resolutions[] = {{600, 600}};
    const uint32_t fields[] = {1, 2, 3, 4, 9, 10, 12, 13, 16};
    struct pp_profile base = {
        .bins = bins, .bin_count = 5, .papers = papers, .paper_count = 2,
        .resolutions = resolutions, .resolution_count = 1,
        .has_x = 1, .x = 600, .has_y = 1, .y = 600, .fallback_x = 600,
        .country = profile->country, .measure = profile->measure,
        .country_available = 1, .measure_available = 1,
        .context = profile, .paper_size = psdd_paper_size,
    };
    struct gm_profile validation = {
        .base = &base, .fields = fields, .field_count = 9,
        .quality_present = 1, .quality = 600, .resolution_present = 1, .resolution = 600,
        .feed_present = 1, .feed = 7, .context = &base, .child = validate_parameters,
    };
    const struct dp_source device = {
        .validation = &base, .printer_present = 1, .default_dpi = 600, .sspr = 1,
        .context = profile, .paper_area = psdd_paper_area,
    };
    const struct pc_source page = {
        .validation = &validation, .parameters = &device,
        .context = profile, .paper_area = psdd_paper_area,
    };
    struct pipeline pipeline = {
        .defaults = {
            .private_defaults = &base, .child_present = 1,
            .printer_name = models[0], .printer_name_bytes = (uint32_t)strlen(models[0]) + 1,
            .device_name = "M1136", .device_name_bytes = 6,
            .country = (uint32_t)profile->country, .measure = (uint32_t)profile->measure,
        },
        .packaging = {
            .parameters = &page, .allocate = allocate, .release = release,
            .defaults = defaults, .text = ascii,
        },
    };
    pipeline.packaging.context = &pipeline;
    const struct pm_request request = {.event = 3};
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
    const struct pm_request post = {.event = 4, .mode = result.data};
    assert(pm_event(&post, &pipeline.packaging, NULL));
}

int main(int argc, char **argv) {
    assert(argc == 3);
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
    check_pipeline(&source);
    free(data);
    printf("%u original geometry comparisons and SDD-backed PDEV pipeline passed\n", count);
    return 0;
}
