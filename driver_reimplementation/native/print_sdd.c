/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_sdd.h"
#include <limits.h>

static int space(char c) {
    return c == ' ' || c == '\t' || c == '\r';
}

static struct psdd_value trim(struct psdd_value value) {
    while (value.bytes && space(*value.data)) {
        ++value.data;
        --value.bytes;
    }
    while (value.bytes && space(value.data[value.bytes - 1]))
        --value.bytes;
    return value;
}

static unsigned char lower(unsigned char c) {
    return c >= 'A' && c <= 'Z' ? (unsigned char)(c + ('a' - 'A')) : c;
}

static int equal(struct psdd_value value, const char *text) {
    for (size_t i = 0; i < value.bytes; ++i)
        if (!text[i] || lower((unsigned char)value.data[i]) != lower((unsigned char)text[i]))
            return 0;
    return text[value.bytes] == 0;
}

struct psdd_value psdd_lookup(const struct psdd_source *source, const char *section,
                              const char *key) {
    if (!source || !source->data || !section || !key)
        return (struct psdd_value){0};
    size_t next = 0;
    int selected = 0;
    while (next < source->bytes && source->data[next]) {
        size_t start = next;
        while (next < source->bytes && source->data[next] && source->data[next] != '\n')
            ++next;
        struct psdd_value line = trim((struct psdd_value){source->data + start, next - start});
        if (next < source->bytes && source->data[next] == '\n')
            ++next;
        if (!line.bytes || *line.data == ';')
            continue;
        if (*line.data == '[') {
            size_t end = 1;
            while (end < line.bytes && line.data[end] != ']')
                ++end;
            selected = end < line.bytes &&
                       equal(trim((struct psdd_value){line.data + 1, end - 1}), section);
            continue;
        }
        if (!selected)
            continue;
        size_t split = 0;
        while (split < line.bytes && line.data[split] != '=')
            ++split;
        if (split == line.bytes || !equal(trim((struct psdd_value){line.data, split}), key))
            continue;
        struct psdd_value value = trim(
            (struct psdd_value){line.data + split + 1, line.bytes - split - 1}
        );
        if (value.bytes >= 2 &&
            (*value.data == '"' || *value.data == '\'') &&
            *value.data == value.data[value.bytes - 1]) {
            ++value.data;
            value.bytes -= 2;
        }
        return value;
    }
    return (struct psdd_value){0};
}

static struct psdd_value model_value(const struct psdd_source *source, const char *key) {
    struct psdd_value model = psdd_lookup(source, source->model, key);
    return model.bytes ? model : psdd_lookup(source, "DefaultPrinter", key);
}

static char *paper_key(int32_t id, char key[12]) {
    char *end = key + 11;
    *end = 0;
    uint32_t value = id < 0 ? (uint32_t)-(int64_t)id : (uint32_t)id;
    do {
        *--end = (char)('0' + value % 10);
        value /= 10;
    } while (value);
    if (id < 0)
        *--end = '-';
    return end;
}

enum number_style { EXACT_DECIMAL, DECIMAL_PREFIX, PROFILE_INTEGER };

static int number(struct psdd_value value, enum number_style style, uint32_t *result) {
    value = trim(value);
    if (!value.bytes)
        return 0;
    int negative = *value.data == '-';
    if (negative || *value.data == '+') {
        ++value.data;
        --value.bytes;
    }
    uint32_t radix = 10;
    if (style == PROFILE_INTEGER && value.bytes >= 2 && value.data[0] == '0') {
        char prefix = value.data[1];
        radix = prefix == 'x' ? 16 : prefix == 'o' ? 8 : prefix == 'b' ? 2 : 10;
        if (radix != 10) {
            value.data += 2;
            value.bytes -= 2;
        }
    }
    size_t i = 0;
    uint32_t parsed = 0;
    const uint32_t limit = (uint32_t)INT32_MAX + (uint32_t)negative;
    for (; i < value.bytes; ++i) {
        unsigned char c = lower((unsigned char)value.data[i]);
        uint32_t digit = c >= '0' && c <= '9' ? (uint32_t)(c - '0') :
                         c >= 'a' && c <= 'f' ? (uint32_t)(c - 'a' + 10) : radix;
        if (digit >= radix)
            break;
        if (style != PROFILE_INTEGER && parsed > (limit - digit) / radix)
            return 0;
        parsed = parsed * radix + digit;
    }
    if (style == EXACT_DECIMAL) {
        if (!i)
            return 0;
        struct psdd_value suffix = trim((struct psdd_value){value.data + i, value.bytes - i});
        if (suffix.bytes && *suffix.data != ';')
            return 0;
    }
    *result = negative ? 0u - parsed : parsed;
    return 1;
}

static int32_t signed_bits(uint32_t value) {
    return value <= INT32_MAX ? (int32_t)value :
           (int32_t)((int64_t)value - INT64_C(4294967296));
}

static int integer(struct psdd_value value, int32_t *result) {
    uint32_t bits;
    if (!number(value, EXACT_DECIMAL, &bits))
        return 0;
    *result = signed_bits(bits);
    return 1;
}

static size_t read_values(struct psdd_value value, int32_t *out, size_t capacity,
                          int exact) {
    for (size_t i = 0; i < capacity; ++i) {
        size_t end = 0;
        while (end < value.bytes && value.data[end] != ',' && value.data[end] != ';')
            ++end;
        if (!integer((struct psdd_value){value.data, end}, &out[i]))
            return 0;
        int has_next = end < value.bytes && value.data[end] == ',';
        if (exact && has_next != (i + 1 < capacity))
            return 0;
        if (!has_next)
            return i + 1;
        value.data += end + 1;
        value.bytes -= end + 1;
    }
    return capacity;
}

static int read_list(struct psdd_value value, int32_t *out, size_t count) {
    int32_t parsed[4];
    if (read_values(value, parsed, count, 1) != count)
        return 0;
    for (size_t i = 0; i < count; ++i)
        out[i] = parsed[i];
    return 1;
}

struct psdd_value psdd_numbered_value(const struct psdd_source *source, const char *section,
                                     int32_t id) {
    char name[64];
    const struct psdd_value override = model_value(source, section);
    if (override.bytes && override.bytes < sizeof(name)) {
        for (size_t i = 0; i < override.bytes; ++i)
            name[i] = override.data[i];
        name[override.bytes] = 0;
        section = name;
    }
    char key[12];
    return psdd_lookup(source, section, paper_key(id, key));
}

static const struct {
    int16_t width, height;
    uint8_t unit;
} standard_paper[] = {
    {0, 0, 0},
    {850, 1100, 4}, {850, 1100, 4}, {1100, 1700, 4}, {1700, 1100, 4},
    {850, 1400, 4}, {550, 850, 4}, {725, 1050, 4}, {2970, 4200, 2},
    {2100, 2970, 2}, {2100, 2970, 2}, {1480, 2100, 2}, {2570, 3640, 2},
    {1820, 2570, 2}, {850, 1300, 4}, {2150, 2750, 2}, {1000, 1400, 4},
    {1100, 1700, 4}, {850, 1100, 4}, {387, 887, 4}, {412, 950, 4},
    {450, 1037, 4}, {475, 1100, 4}, {500, 1150, 4}, {1700, 2200, 4},
    {2200, 3400, 4}, {3400, 4400, 4}, {1100, 2200, 2}, {1620, 2290, 2},
    {3240, 4580, 2}, {2290, 3240, 2}, {1140, 1620, 2}, {1140, 2290, 2},
    {2500, 3530, 2}, {1760, 2500, 2}, {1760, 1250, 2}, {1100, 2300, 2},
    {387, 750, 4}, {362, 650, 4}, {1487, 1100, 4}, {850, 1100, 4},
    {850, 1300, 4}
};

uint32_t psdd_paper_size(void *context, int32_t id, struct pp_paper *size) {
    const struct psdd_source *source = context;
    if (!source || !source->data || !source->bytes || !source->model || !size)
        return 0;
    int32_t custom[3];
    if (read_list(psdd_numbered_value(source, "PaperSize", id), custom, 3)) {
        if (custom[0] <= 0 || custom[1] <= 0 || custom[2] < 1 || custom[2] > 5)
            return 0;
        *size = (struct pp_paper){id, custom[0], custom[1], custom[2]};
        return 1;
    }
    if (id < 1 || (size_t)id >= sizeof(standard_paper) / sizeof(*standard_paper))
        id = source->country != 2 && !source->measure ? 9 : 1;
    *size = (struct pp_paper){
        id, standard_paper[id].width, standard_paper[id].height, standard_paper[id].unit
    };
    return 1;
}

uint32_t psdd_paper_area(void *context, int32_t id, uint32_t portrait,
                         int32_t *area, struct pp_paper *size) {
    const struct psdd_source *source = context;
    struct pp_paper paper;
    if (!psdd_paper_size(context, id, &paper))
        return 0;
    int32_t rectangle[4];
    if (!read_list(psdd_numbered_value(source, "PaperArea", paper.id), rectangle, 4)) {
        if (!read_list(model_value(source, "MarginEnglish"), rectangle, 4))
            return 0;
        if (paper.unit == 2)
            (void)read_list(model_value(source, "MarginMetric"), rectangle, 4);
        const struct psdd_value units = psdd_lookup(
            source, "Units", paper.unit == 2 ? "MarginPerCM" : "MarginPerInch"
        );
        int32_t scale = 100;
        (void)integer(units, &scale);
        for (size_t i = 0; i < 4; ++i) {
            if (rectangle[i] < 0 || scale <= 0)
                return 0;
            int64_t scaled = ((int64_t)rectangle[i] * 100 + scale / 2) / scale;
            if (scaled > INT32_MAX)
                return 0;
            rectangle[i] = (int32_t)scaled;
        }
        rectangle[2] = paper.width - rectangle[2];
        rectangle[3] = paper.height - rectangle[3];
    }
    int32_t left = rectangle[0], top = rectangle[1], right = rectangle[2], bottom = rectangle[3];
    if (left < 0 || top < 0 || right <= left || bottom <= top ||
        right > paper.width || bottom > paper.height)
        return 0;
    if (area) {
        area[0] = paper.id;
        area[1] = 0;
        area[2] = portrait ? left : paper.height - bottom;
        area[3] = portrait ? top : left;
        area[4] = portrait ? right : paper.height - top;
        area[5] = portrait ? bottom : right;
    }
    if (!portrait) {
        int32_t width = paper.width;
        paper.width = paper.height;
        paper.height = width;
    }
    if (size)
        *size = paper;
    return 1;
}

static uint32_t model_number(const struct psdd_source *source, const char *key,
                             int32_t *result) {
    uint32_t bits;
    if (!number(model_value(source, key), DECIMAL_PREFIX, &bits))
        return 0;
    *result = signed_bits(bits);
    return 1;
}

static uint32_t paper_list(struct psdd_config *config) {
    const struct psdd_source *source = &config->source;
    size_t all = read_values(model_value(source, "Papers"), config->papers,
                             sizeof(config->papers) / sizeof(*config->papers), 0);
    int32_t automatic[128];
    size_t limit = read_values(psdd_numbered_value(source, "PapersPerBin", 7), automatic,
                               sizeof(automatic) / sizeof(*automatic), 0);
    if (!limit)
        return (uint32_t)all;
    uint32_t count = 0;
    for (size_t i = 0; i < all; ++i) {
        int32_t id = config->papers[i];
        int include = id >= 512;
        for (size_t j = 0; j < limit && !include; ++j)
            include = automatic[j] == id;
        if (include)
            config->papers[count++] = id;
    }
    return count;
}

static uint32_t resolutions(struct psdd_config *config) {
    const struct psdd_source *source = &config->source;
    int32_t values[32];
    size_t count = read_values(model_value(source, "ResolutionXY"), values, 32, 0);
    if (count) {
        count /= 2;
        for (size_t i = 0; i < count; ++i)
            config->resolutions[i] = (struct pp_resolution){values[2 * i], values[2 * i + 1]};
    } else {
        count = read_values(model_value(source, "Resolution"), values, 21, 0);
        for (size_t i = 0; i < count; ++i)
            config->resolutions[i] = (struct pp_resolution){values[i], values[i]};
    }
    return (uint32_t)count;
}

static struct psdd_value default_value(const struct psdd_source *source, uint32_t pass,
                                       uint32_t key) {
    const char *section = pass ? source->model : "DefaultPrinter";
    if (key >= GS_PAPER_KEY && key < GS_PAPER_KEY + 17) {
        char field[] = "Bin00";
        unsigned bin = key - GS_PAPER_KEY;
        field[3] = (char)('0' + (bin < 10 ? bin : bin / 10));
        field[4] = bin < 10 ? 0 : (char)('0' + bin % 10);
        return psdd_lookup(source, section, field);
    }
    static const char *const keys[0xa9f - 0xa2c] = {
        [0xa2c - 0xa2c] = "High-speed direct LPT",
        [0xa2e - 0xa2c] = "Anti-Aliasing",
        [0xa30 - 0xa2c] = "Compression",
        [0xa31 - 0xa2c] = "Density",
        [0xa32 - 0xa2c] = "Data1",
        [0xa33 - 0xa2c] = "Data2",
        [0xa34 - 0xa2c] = "Dither",
        [0xa35 - 0xa2c] = "MediaType",
        [0xa37 - 0xa2c] = "BitFlags",
        [0xa38 - 0xa2c] = "Orient",
        [0xa39 - 0xa2c] = "GrayBits",
        [0xa3a - 0xa2c] = "Scale",
        [0xa3b - 0xa2c] = "Source",
        [0xa3c - 0xa2c] = "PrintQuality",
        [0xa3d - 0xa2c] = "Color",
        [0xa3e - 0xa2c] = "Duplex",
        [0xa3f - 0xa2c] = "CompressionQuality",
        [0xa40 - 0xa2c] = "Show Status",
        [0xa41 - 0xa2c] = "YResolution",
        [0xa42 - 0xa2c] = "PhysPlanes",
        [0xa43 - 0xa2c] = "DotGainAdjust",
        [0xa44 - 0xa2c] = "Pattern Scale",
        [0xa45 - 0xa2c] = "Memory Limit",
        [0xa46 - 0xa2c] = "CellSize",
        [0xa49 - 0xa2c] = "TTOption",
        [0xa4a - 0xa2c] = "UnsharpMask",
        [0xa4b - 0xa2c] = "GCR",
        [0xa4c - 0xa2c] = "BlackGeneration",
        [0xa4d - 0xa2c] = "Depletion",
        [0xa4e - 0xa2c] = "Mirror",
        [0xa4f - 0xa2c] = "DiffusionNoise",
        [0xa50 - 0xa2c] = "GrayLightness",
        [0xa51 - 0xa2c] = "HueLightness",
        [0xa6f - 0xa2c] = "Lightness",
        [0xa73 - 0xa2c] = "Contrast",
        [0xa7b - 0xa2c] = "Saturation",
        [0xa7c - 0xa2c] = "ColorMatching",
        [0xa82 - 0xa2c] = "ColorSpace0", "ColorSpace1", "ColorSpace2", "ColorSpace3",
        "ColorSpace4", "ColorSpace5", "ColorSpace6", "ColorSpace7",
        [0xa8b - 0xa2c] = "ColorsToPatterns",
        [0xa8c - 0xa2c] = "ColorThreshold0", "ColorThreshold1", "ColorThreshold2",
        "ColorThreshold3", "ColorThreshold4", "ColorThreshold5",
        [0xa92 - 0xa2c] = "EnhanceContrast", "ContrastHighCutoff", "ContrastLowCutoff",
        "EnhanceLightness", "nUpMode", "DriverPaper", "nUp", "Aspect1", "PageOrderBits",
        "nUpGutter", "PosterRows", "PosterCols", "PosterOverlap",
    };
    const char *name = key == 0x9d9 ? "Fields" :
                       key >= 0xa2c && key < 0xa9f ? keys[key - 0xa2c] : NULL;
    return psdd_lookup(source, section, name);
}

static uint32_t default_number(void *context, uint32_t pass, uint32_t key, uint32_t fallback) {
    uint32_t result;
    return number(default_value(context, pass, key), PROFILE_INTEGER, &result) ? result : fallback;
}

static const char *default_text(void *context, uint32_t pass, uint32_t key, uint32_t *length) {
    struct psdd_value value = default_value(context, pass, key);
    *length = value.bytes <= UINT32_MAX ? (uint32_t)value.bytes : 0;
    return value.data;
}

static uint32_t validate_sd(void *context, unsigned char *mode, uint32_t size, uint32_t layout) {
    return pp_validate(mode, size, layout, context);
}

uint32_t psdd_resolve(struct psdd_config *config, const struct psdd_source *source,
                      const struct gs_source *environment) {
    if (!config || !source || !source->data || !source->bytes || !source->model ||
        !environment || !environment->printer_name)
        return 0;
    *config = (struct psdd_config){.source = *source, .defaults = *environment};
    struct psdd_source *file = &config->source;
    config->base = (struct pp_profile){
        .bins = config->bins, .papers = config->papers, .resolutions = config->resolutions,
        .country = file->country, .measure = file->measure,
        .country_available = 1, .measure_available = 1,
        .context = file, .paper_size = psdd_paper_size,
    };
    config->base.bin_count = (uint32_t)read_values(model_value(file, "Bins"), config->bins, 17, 0);
    config->base.paper_count = paper_list(config);
    config->base.resolution_count = resolutions(config);
    config->base.has_x = model_number(file, "DefaultRes", &config->base.x);
    config->base.has_y = model_number(file, "YResolution", &config->base.y);
    char country[12];
    config->base.has_paper = integer(psdd_lookup(file, "DefaultPaper", paper_key(file->country, country)),
                                     &config->base.paper);

    config->validation = (struct gm_profile){
        .base = &config->base, .fields = config->fields, .media = config->media, .nup = config->nup,
        .context = &config->base, .child = validate_sd,
    };
    int32_t list[64];
    size_t fields = read_values(model_value(file, "Fields"), list, 32, 0);
    config->validation.field_count = (uint32_t)fields;
    for (size_t i = 0; i < fields; ++i) {
        config->fields[i] = (uint32_t)list[i];
        if (list[i] == 16) config->collate_supported = 1;
    }
    config->validation.media_count = (uint32_t)read_values(model_value(file, "Media"), config->media, 12, 0);
    for (size_t i = 0; i < fields; ++i) {
        if (config->fields[i] != 26 || !config->validation.media_count) continue;
        int32_t preferred;
        config->default_media = (uint32_t)config->media[0];
        if (model_number(file, "MediaType", &preferred))
            for (uint32_t j = 0; j < config->validation.media_count; j++)
                if (config->media[j] == preferred) config->default_media = (uint32_t)preferred;
        break;
    }
    config->validation.nup_count = (uint32_t)read_values(model_value(file, "NUps"), config->nup, 32, 0);
    config->validation.quality_present = model_number(file, "PrintQuality", &config->validation.quality);
    config->validation.resolution_present = model_number(file, "Resolution", &config->validation.resolution);
    config->validation.feed_present = model_number(file, "DefaultFeed", &config->validation.feed);
    config->base.fallback_x = config->validation.quality;

    if (!config->base.paper_count || !config->base.resolution_count || !fields)
        return 0;
    config->device = (struct dp_source){
        .validation = &config->base, .printer_present = 1,
        .default_dpi = config->base.has_x ? config->base.x : config->base.fallback_x,
        .context = file, .paper_area = psdd_paper_area,
    };
    size_t capabilities = read_values(model_value(file, "Capabilities"), list, 64, 0);
    for (size_t i = 0; i < capabilities; ++i)
        if (list[i] >= 1 && list[i] <= 32)
            config->device.printer_flags |= UINT32_C(1) << (list[i] - 1);
    (void)model_number(file, "RotateAble", &config->device.rotate_able);
    (void)model_number(file, "CopyAble", &config->device.copy_able);
    (void)model_number(file, "SSPR", &config->device.sspr);
    (void)integer(psdd_lookup(file, "Units", "MarginPerCM"), &config->device.margin_units);
    (void)read_list(model_value(file, "MarginMetric"), config->device.margins, 4);
    config->page = (struct pc_source){
        .validation = &config->validation, .parameters = &config->device,
        .context = file, .paper_area = psdd_paper_area,
    };
    config->defaults.private_defaults = &config->base;
    config->defaults.country = (uint32_t)file->country;
    config->defaults.measure = (uint32_t)file->measure;
    config->defaults.child_present = 1;
    config->defaults.context = file;
    config->defaults.number = default_number;
    config->defaults.text = default_text;
    return 1;
}

int32_t psdd_defaults_w(const struct psdd_config *config, const struct pm_services *services,
                        unsigned char *output, uint32_t capacity) {
    if (!config || config->defaults.private_defaults != &config->base)
        return 0;
    const struct gs_source *defaults = &config->defaults;
    uint32_t size = gs_sizeof(NULL, 0, defaults->version_present,
                              defaults->os_major, defaults->os_platform);
    uint32_t bytes = size + 0x334;
    if (!output)
        return (int32_t)(bytes + 64);
    if (capacity < bytes + 64)
        return 0;
    unsigned char ansi[156 + 0x334] = {0};
    struct pm_buffer result;
    if (!services || !services->text || !gs_defaults(ansi, bytes, defaults))
        return 0;
    if (config->default_media && size >= 136) {
        ansi[43] |= 2; /* DM_MEDIATYPE in the public ANSI mode. */
        for (uint32_t i = 0; i < 4; i++)
            ansi[132 + i] = (unsigned char)(config->default_media >> (i * 8));
    }
    if (!gm_sign(ansi, bytes, PP_ANSI)) return 0;
    for (uint32_t i = 0; i < bytes + 64; i++) output[i] = 0;
    return pm_convert(ansi, bytes, PP_ANSI, output, capacity, services, &result);
}
