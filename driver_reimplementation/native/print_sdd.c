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

static int integer(struct psdd_value value, int32_t *result) {
    value = trim(value);
    if (!value.bytes)
        return 0;
    int negative = *value.data == '-';
    if (negative || *value.data == '+') {
        ++value.data;
        --value.bytes;
    }
    size_t i = 0;
    uint32_t number = 0;
    const uint32_t limit = (uint32_t)INT32_MAX + (uint32_t)negative;
    for (; i < value.bytes && value.data[i] >= '0' && value.data[i] <= '9'; ++i) {
        uint32_t digit = (uint32_t)(value.data[i] - '0');
        if (number > (limit - digit) / 10)
            return 0;
        number = number * 10 + digit;
    }
    if (!i)
        return 0;
    struct psdd_value suffix = trim((struct psdd_value){value.data + i, value.bytes - i});
    if (suffix.bytes && *suffix.data != ';')
        return 0;
    *result = negative ? (int32_t)-(int64_t)number : (int32_t)number;
    return 1;
}

static int read_list(struct psdd_value value, int32_t *out, size_t count) {
    if (!value.bytes)
        return 0;
    int32_t parsed[4];
    for (size_t i = 0; i < count; ++i) {
        size_t end = 0;
        while (end < value.bytes && value.data[end] != ',' && value.data[end] != ';')
            ++end;
        if (!integer((struct psdd_value){value.data, end}, &parsed[i]))
            return 0;
        int has_next = end < value.bytes && value.data[end] == ',';
        if (has_next != (i + 1 < count))
            return 0;
        if (has_next) {
            value.data += end + 1;
            value.bytes -= end + 1;
        }
    }
    for (size_t i = 0; i < count; ++i)
        out[i] = parsed[i];
    return 1;
}

static struct psdd_value paper_value(const struct psdd_source *source, const char *section,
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
    if (read_list(paper_value(source, "PaperSize", id), custom, 3)) {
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
    if (!read_list(paper_value(source, "PaperArea", paper.id), rectangle, 4)) {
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
