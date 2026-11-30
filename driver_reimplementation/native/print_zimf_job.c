/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_zimf_job.h"
#include "print_jbig_internal.h"

enum job_phase {
    JOB_START, JOB_MODE, JOB_BETWEEN_PAGES, JOB_RASTER, JOB_PAGE_END,
    JOB_PAGE_MODE, JOB_INDEX, JOB_CLOSE, JOB_CLOSED
};

struct job_reader {
    const struct pz_allocator *allocator;
    const struct pz_job_page *settings;
    struct pj_page page;
    unsigned char *bits, *scratch, *active_mode;
    struct pz_raster raster;
    enum job_phase phase;
    uint32_t expected_pages, page_count, bit_bytes, error, copies, collate;
    uint32_t capacity, workspace, position, pages_start;
    uint32_t row, column, channel, luma, raster_active, landscape, ret_enabled;
    uint32_t wire_offset, record_offsets[16], page_offsets[PJ_MAX_PAGES][2];
    uint32_t active_mode_bytes;
};

static int range(const void *p, uint32_t n) {
    return p && (uintptr_t)p <= UINTPTR_MAX - n;
}

static int overlap(const void *a, uint32_t na, const void *b, uint32_t nb) {
    return na && nb && (uintptr_t)a < (uintptr_t)b + nb && (uintptr_t)b < (uintptr_t)a + na;
}

static uint32_t reject(struct job_reader *job, uint32_t error) {
    job->error = error;
    return 0;
}

static uint32_t zero_bytes(const unsigned char *data, uint32_t count) {
    for (uint32_t i = 0; i < count; i++)
        if (data[i]) return 0;
    return 1;
}

static uint32_t le16(const unsigned char *p) {
    return p[0] | (uint32_t)p[1] << 8;
}

static uint32_t le32(const unsigned char *p) {
    return le16(p) | le16(p + 2) << 16;
}

enum { W_DEVMODE_BYTES = 220 };

static int valid_mode(const struct pz_tag *mode) {
    const unsigned char *dm = mode->data;
    return mode->bytes >= W_DEVMODE_BYTES + 0x200 &&
        le16(dm + 68) == W_DEVMODE_BYTES &&
        le16(dm + 70) == mode->bytes - W_DEVMODE_BYTES &&
        le32(dm + W_DEVMODE_BYTES) == 0x4d444453 &&
        le32(dm + W_DEVMODE_BYTES + 0x174) == mode->bytes - W_DEVMODE_BYTES;
}

static uint32_t packet_kind(const struct pz_record *record, uint32_t expected,
    struct pz_tag *mode) {
    const unsigned char *tags;
    struct pz_tag tag;
    uint32_t bytes, offset = 0, value;
    if (record->vector_count != 1 || pz_vector(record, 0, &tags, &bytes) ||
        pz_tag_next(tags, bytes, &offset, &tag) || tag.id ||
        pz_tag_uint(&tag, &value) || value != expected)
        return 0;
    while (offset < bytes) {
        if (pz_tag_next(tags, bytes, &offset, &tag)) return 0;
        if (mode && tag.id == 3) {
            if (mode->data || tag.type != 1 || tag.unit != 2 || !tag.data || (tag.bytes & 1))
                return 0;
            *mode = tag;
        }
    }
    return !mode || mode->data;
}

static uint32_t accept_config(struct job_reader *job, const struct pz_record *record,
    uint32_t expected) {
    struct pz_tag mode = {0};
    if (!packet_kind(record, expected, job->settings ? NULL : &mode))
        return reject(job, PZ_FORMAT);
    if (job->settings) return 1;
    if (!valid_mode(&mode)) return reject(job, PZ_FORMAT);
    unsigned char *copy = job->allocator->allocate(job->allocator->context, mode.bytes);
    if (!copy) return reject(job, PZ_MEMORY);
    for (uint32_t i = 0; i < mode.bytes; i++) copy[i] = mode.data[i];
    if (job->active_mode) job->allocator->release(job->allocator->context, job->active_mode);
    job->active_mode = copy;
    job->active_mode_bytes = mode.bytes;
    return 1;
}

static int matches_config(const struct job_reader *job, const struct pz_tag *mode) {
    if (!job->active_mode || mode->bytes != job->active_mode_bytes) return 0;
    for (uint32_t i = 0; i < mode->bytes; i++)
        if (mode->data[i] != job->active_mode[i]) return 0;
    return 1;
}

static uint32_t document_index(const struct job_reader *job, const struct pz_record *record) {
    const unsigned char *tags;
    struct pz_tag tag;
    uint32_t bytes, offset = 0, value, seen = 0;
    if (record->vector_count != 1 || pz_vector(record, 0, &tags, &bytes) ||
        pz_tag_next(tags, bytes, &offset, &tag) || tag.id ||
        tag.bytes != tag.unit || pz_tag_uint(&tag, &value) || value != 2)
        return 0;
    while (offset < bytes) {
        if (pz_tag_next(tags, bytes, &offset, &tag) || !tag.id) return 0;
        if (tag.id > 3) continue;
        if (seen & (1u << tag.id)) return 0;
        seen |= 1u << tag.id;
        if (tag.id == 1) {
            if (tag.bytes != tag.unit || pz_tag_uint(&tag, &value) ||
                value != job->page_count)
                return 0;
            continue;
        }
        if (tag.type != 1 || tag.unit != 4 || !tag.data) return 0;
        if (tag.id == 2) {
            if (tag.bytes != sizeof(job->record_offsets)) return 0;
            for (uint32_t i = 0; i < sizeof(job->record_offsets) / sizeof(uint32_t); i++)
                if (le32(tag.data + i * 4) != job->record_offsets[i]) return 0;
        } else {
            if (tag.bytes != job->page_count * 8) return 0;
            for (uint32_t i = 0; i < job->page_count; i++)
                if (le32(tag.data + i * 8) != job->page_offsets[i][0] ||
                    le32(tag.data + i * 8 + 4) != job->page_offsets[i][1])
                    return 0;
        }
    }
    return seen == 0x0e;
}

static int m1136_media(uint32_t code) {
    /* The media list used by the M1136 Windows configuration layer. */
    static const uint16_t types[] = {1, 258, 282, 262, 283, 2, 265, 513, 267, 514, 515, 512};
    for (size_t i = 0; i < sizeof(types) / sizeof(*types); i++)
        if (types[i] == code) return 1;
    return 0;
}

static uint32_t m1136_page(struct job_reader *job, const struct pz_tag *mode) {
    enum {
        DM_ORIENTATION = 1, DM_PAPERSIZE = 2, DM_SCALE = 16, DM_COPIES = 0x100,
        DM_DEFAULTSOURCE = 0x200, DM_PRINTQUALITY = 0x400, DM_COLOR = 0x800,
        DM_DUPLEX = 0x1000, DM_YRESOLUTION = 0x2000, DM_COLLATE = 0x8000,
        DM_MEDIATYPE = 0x02000000
    };
    const unsigned char *dm = mode->data;
    if (!valid_mode(mode)) return reject(job, PZ_FORMAT);
    const unsigned char *private_mode = dm + W_DEVMODE_BYTES;

    uint32_t fields = le32(dm + 72);
    uint32_t orientation = fields & DM_ORIENTATION ? le16(dm + 76) : 1;
    uint32_t paper = le16(dm + 78), scale = le16(dm + 84);
    uint32_t copies = fields & DM_COPIES ? le16(dm + 86) : 1;
    uint32_t collate = fields & DM_COLLATE ? le16(dm + 100) : 0;
    uint32_t collated_sets = copies > 1 && collate == 1;
    uint32_t source = fields & DM_DEFAULTSOURCE ? le16(dm + 88) : 7;
    uint32_t media = fields & DM_MEDIATYPE ? le32(dm + 196) : 1;
    uint32_t y = le16(dm + 96);
    uint32_t private_scale = le32(private_mode + 0x14c);
    if (!(fields & DM_PAPERSIZE) ||
        (orientation != 1 && orientation != 2) ||
        ((fields & DM_SCALE) && scale != 0 && scale != 100) ||
        ((fields & DM_PRINTQUALITY) && le16(dm + 90) != 600) ||
        ((fields & DM_YRESOLUTION) && y != 0 && y != 600) ||
        ((fields & DM_COLOR) && le16(dm + 92) != 1) ||
        ((fields & DM_DUPLEX) && le16(dm + 94) > 1) ||
        collate > 1 ||
        !m1136_media(media) ||
        le32(private_mode + 0x140) > 1 || le32(private_mode + 0x148) ||
        (private_scale && private_scale != 100) ||
        (uint32_t)private_mode[0x15c] * private_mode[0x15d] > 1 ||
        (source != 7 && source != 4) || !copies || copies > INT16_MAX ||
        (job->page_count && (job->copies != copies || job->collate != collated_sets)))
        return reject(job, PZ_UNSUPPORTED);

    /* IDs from HPM1130SD.SDD and the matching M1136 HPLIP PPD. Windows
       manual feed is DMBIN_MANUAL (4). The PPD uses MediaPosition 2. */
    static const struct { uint16_t dm, zjs; } papers[] = {
        {1, 2}, {5, 3}, {7, 1}, {9, 9}, {11, 25}, {13, 96},
        {20, 81}, {27, 27}, {28, 91}, {34, 100}, {37, 96}, {43, 71},
        {70, 24}, {82, 72}, {257, 17}, {258, 10}, {263, 89}, {264, 34}
    };
    for (size_t i = 0; i < sizeof(papers) / sizeof(*papers); i++) {
        if (papers[i].dm != paper) continue;
        struct pj_page *page = &job->page;
        page->bitmap.stripe_height = 128;
        page->bitmap.codec = PJ_TWO_LINE_TP;
        page->resolution_x = 600;
        page->resolution_y = le32(private_mode + 0x40) == 1 ? 400 : 600;
        page->paper = papers[i].zjs;
        page->source = source == 4 ? 2 : 7;
        page->media = media == 1 ? 0 : media; /* Keep the device-tested PPD plain code. */
        page->toner_save = (private_mode[0x180] >> 3) & 1;
        job->ret_enabled = (private_mode[0x180] >> 2) & 1;
        job->copies = copies;
        job->collate = collated_sets;
        job->landscape = orientation == 2 ? (private_mode[0x180] & 2 ? 90 : 270) : 0;
        return 1;
    }
    return reject(job, PZ_UNSUPPORTED);
}

static uint32_t begin_raster(struct job_reader *job, const struct pz_record *record) {
    struct pz_raster *raster = &job->raster;
    uint32_t rc = pz_raster24(record, raster);
    if (rc) return reject(job, rc);
    if (raster->x || raster->y || raster->source_x || raster->source_y ||
        raster->byte_offset || raster->width != raster->bitmap_width ||
        raster->height != raster->bitmap_height || raster->source_width != raster->width ||
        raster->source_height != raster->height || raster->row_bytes != raster->width * 3 ||
        raster->rop != 0xcc0000 || (raster->flags != 0x80 && raster->flags != 0x90))
        return reject(job, PZ_UNSUPPORTED);

    const unsigned char *command, *bitmap;
    uint32_t bytes;
    if (pz_vector(record, 0, &command, &bytes) ||
        pz_vector(record, 2, &bitmap, &bytes) || !zero_bytes(command + 4, 28) ||
        !zero_bytes(bitmap + 4, 4) || !zero_bytes(bitmap + 60, 4) ||
        !zero_bytes(bitmap + 84, 40))
        return reject(job, PZ_UNSUPPORTED);

    if (raster->width > 65504 || raster->height > 65535)
        return reject(job, PZ_LIMIT);
    uint32_t stride = (raster->width + 31) / 32 * 4;
    uint32_t bitmap_bytes = stride * raster->height;
    if (bitmap_bytes > PJ_MAX_PIXELS / 8 - job->bit_bytes)
        return reject(job, PZ_LIMIT);

    unsigned char *bits = job->allocator->allocate(job->allocator->context, bitmap_bytes);
    if (!bits) return reject(job, PZ_MEMORY);
    for (uint32_t i = 0; i < bitmap_bytes; i++) bits[i] = 0;
    struct pj_page *page = &job->page;
    page->bitmap = (struct pj_bitmap){bits, bitmap_bytes, stride * 8, raster->height, 0, 0};
    page->width = raster->width;
    if (job->settings) {
        const struct pz_job_page *setting = &job->settings[job->page_count];
        page->bitmap.stripe_height = setting->stripe_height;
        page->bitmap.codec = setting->codec;
        page->resolution_x = setting->resolution_x;
        page->resolution_y = setting->resolution_y;
        page->paper = setting->paper;
        page->source = setting->source;
        page->media = setting->media;
        page->toner_save = setting->toner_save;
    }
    job->bits = bits;
    if (job->settings) job->bit_bytes += bitmap_bytes;
    job->row = job->column = job->channel = 0;
    job->raster_active = 1;
    return 1;
}

static uint32_t rotate_landscape(struct job_reader *job) {
    struct pj_bitmap *bitmap = &job->page.bitmap;
    uint32_t width = job->page.width, height = bitmap->height;
    uint32_t stride = bitmap->width / 8, rotated_stride = (height + 31) / 32 * 4;
    if (rotated_stride * 8 > 65535 || width > (PJ_MAX_PIXELS / 8) / rotated_stride)
        return reject(job, PZ_LIMIT);
    uint32_t bytes = rotated_stride * width;
    unsigned char *rotated = job->allocator->allocate(job->allocator->context, bytes);
    if (!rotated) return reject(job, PZ_MEMORY);
    for (uint32_t i = 0; i < bytes; i++) rotated[i] = 0;
    for (uint32_t y = 0; y < height; y++) {
        const unsigned char *row = job->bits + y * stride;
        uint32_t target_x = job->landscape == 270 ? height - 1 - y : y;
        for (uint32_t x = 0; x < width; x++) {
            if (!(row[x / 8] & (0x80u >> (x % 8)))) continue;
            uint32_t target_y = job->landscape == 270 ? x : width - 1 - x;
            rotated[target_y * rotated_stride + target_x / 8] |= (unsigned char)(0x80u >> (target_x % 8));
        }
    }
    job->allocator->release(job->allocator->context, job->bits);
    job->bits = rotated;
    bitmap->data = rotated;
    bitmap->bytes = bytes;
    bitmap->width = rotated_stride * 8;
    bitmap->height = width;
    job->page.width = height;
    return 1;
}

static uint32_t stage_page(struct job_reader *job) {
    if (job->landscape && !rotate_landscape(job)) return 0;
    uint32_t rc = PJ_OK;
    if (!job->scratch) {
        job->scratch = job->allocator->allocate(job->allocator->context, job->workspace);
        if (!job->scratch) return reject(job, PZ_MEMORY);
        rc = pj_stage_begin(job->scratch, job->capacity, &job->position);
        job->pages_start = job->position;
    }
    if (!rc)
        rc = pj_stage_page(job->scratch, job->capacity, &job->position, &job->page,
            job->collate ? 1 : job->copies,
            job->settings || job->ret_enabled);
    if (rc) return reject(job, rc == PJ_ARGUMENT ? PZ_ARGUMENT : PZ_LIMIT);
    job->allocator->release(job->allocator->context, job->bits);
    job->bits = NULL;
    return 1;
}

static uint32_t admit_record(struct job_reader *job, const struct pz_record *record) {
    uint32_t kind = record->kind, flags = record->flags;
    if (!zero_bytes(record->metadata + 24, 4))
        return reject(job, PZ_UNSUPPORTED);
    if (job->phase == JOB_RASTER && kind == 9 && !flags)
        return begin_raster(job, record);
    if (record->external) return reject(job, PZ_UNSUPPORTED);

    if (!flags && !record->vector_count) {
        if (kind == 0 && job->phase == JOB_START) job->phase = JOB_MODE;
        else if (kind == 2 && job->phase == JOB_BETWEEN_PAGES &&
            job->page_count < job->expected_pages) {
            job->page_offsets[job->page_count][0] = job->wire_offset;
            job->phase = JOB_RASTER;
        } else if (kind == 3 && job->phase == JOB_PAGE_END) {
            job->page_offsets[job->page_count][1] = job->wire_offset;
            job->phase = JOB_PAGE_MODE;
        } else if (kind == 4 && job->phase == JOB_BETWEEN_PAGES &&
            job->page_count && (!job->settings || job->page_count == job->expected_pages))
            job->phase = JOB_INDEX;
        else return reject(job, PZ_FORMAT);
        return 1;
    }

    if (kind == 1 && !flags && job->phase == JOB_MODE) {
        if (!accept_config(job, record, 1)) return 0;
        job->phase = JOB_BETWEEN_PAGES;
    } else if (kind == 5 && !flags && job->phase == JOB_BETWEEN_PAGES)
        return accept_config(job, record, 4);
    else if (kind == 13 && !flags && job->phase == JOB_PAGE_MODE) {
        struct pz_tag mode = {0};
        if (!packet_kind(record, 3, job->settings ? NULL : &mode))
            return reject(job, PZ_FORMAT);
        if (!job->settings) {
            if (!m1136_page(job, &mode)) return 0;
            if (!matches_config(job, &mode)) return reject(job, PZ_FORMAT);
        }
        if (!stage_page(job)) return 0;
        job->page_count++;
        job->phase = JOB_BETWEEN_PAGES;
    } else if (kind == 12 && flags == job->page_count && job->phase == JOB_INDEX && document_index(job, record))
        job->phase = JOB_CLOSE;
    else if (kind == 0 && flags == UINT32_MAX && job->phase == JOB_CLOSE)
        job->phase = JOB_CLOSED;
    else return reject(job, PZ_FORMAT);
    return 1;
}

static uint32_t begin_record(void *context, const struct pz_record *record) {
    struct job_reader *job = context;
    if (!admit_record(job, record)) return 0;
    if (record->kind < sizeof(job->record_offsets) / sizeof(uint32_t))
        job->record_offsets[record->kind] = job->wire_offset;
    job->wire_offset += record->size;
    return 1;
}

static uint32_t raster_data(void *context, uint32_t offset, const unsigned char *data, uint32_t count) {
    static const uint16_t weight[] = {114, 587, 299}; /* Full-range BGR, BT.601 luma. */
    static const uint8_t rank[4][4] = {
        {0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}
    };
    struct job_reader *job = context;
    const struct pz_raster *raster = &job->raster;
    uint32_t stride = job->page.bitmap.width / 8;
    unsigned char *bits = job->bits;
    (void)offset;

    while (count) {
        if (job->column >= raster->row_bytes) {
            uint32_t padding = raster->stride - job->column;
            uint32_t skip = count < padding ? count : padding;
            data += skip;
            count -= skip;
            job->column += skip;
        } else {
            uint32_t value = *data++;
            count--;
            if (job->settings) {
                if (!job->channel) {
                    if (value != 0 && value != 255) return reject(job, PZ_UNSUPPORTED);
                    job->luma = value;
                } else if (value != job->luma) {
                    return reject(job, PZ_UNSUPPORTED);
                }
            } else {
                if (!job->channel) job->luma = 0;
                job->luma += value * weight[job->channel];
            }
            if (++job->channel == 3) {
                uint32_t x = job->column / 3;
                uint32_t y = raster->flags == 0x90 ? raster->height - 1 - job->row : job->row;
                uint32_t threshold = 8u + 16u * rank[y % 4][x % 4];
                if (job->settings ? !value : job->luma + 500u < threshold * 1000u)
                    bits[y * stride + x / 8] |= (unsigned char)(0x80 >> (x % 8));
                job->channel = 0;
            }
            job->column++;
        }
        if (job->column == raster->stride) {
            job->column = 0;
            job->row++;
        }
    }
    return 1;
}

static uint32_t end_record(void *context) {
    struct job_reader *job = context;
    if (job->raster_active) {
        if (job->row != job->raster.height || job->column || job->channel)
            return reject(job, PZ_FORMAT);
        job->raster_active = 0;
        job->phase = JOB_PAGE_END;
    }
    return 1;
}

static uint32_t read_job(struct pz_decoder *decoder, const struct pz_allocator *allocator,
    pz_job_read read, void *context) {
    const uint32_t capacity = 65536;
    unsigned char *buffer = allocator->allocate(allocator->context, capacity);
    if (!buffer) return PZ_MEMORY;
    uint32_t rc = PZ_OK;
    for (;;) {
        uint32_t count = 0, consumed = 0;
        rc = read(context, buffer, capacity, &count);
        if (rc || !count) break;
        if (count > capacity) {
            rc = PZ_CALLBACK;
            break;
        }
        rc = pz_write(decoder, buffer, count, &consumed);
        if (rc) break;
    }
    allocator->release(allocator->context, buffer);
    return rc;
}

static uint32_t build_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes,
    pz_job_read read, void *context,
    const struct pz_job_page *settings, uint32_t page_count, uint32_t copies,
    unsigned char *output, uint32_t capacity, uint32_t *used) {
    uint32_t workspace;
    if (!page_count || page_count > PJ_MAX_PAGES || copies > INT32_MAX ||
        pj_workspace(capacity, 1, &workspace) || !range(allocator, sizeof(*allocator)) ||
        !allocator->allocate || !allocator->release ||
        (!read && (!wire_bytes || !range(wire, wire_bytes))) ||
        !range(output, capacity) || !range(used, sizeof(*used)))
        return PZ_ARGUMENT;

    uint32_t settings_bytes = settings ? page_count * sizeof(*settings) : 0;
    if ((settings && !range(settings, settings_bytes)) ||
        overlap(used, sizeof(*used), output, capacity) ||
        overlap(used, sizeof(*used), wire, wire_bytes) ||
        overlap(used, sizeof(*used), settings, settings_bytes) ||
        overlap(used, sizeof(*used), allocator, sizeof(*allocator)) ||
        overlap(output, capacity, wire, wire_bytes) ||
        overlap(output, capacity, settings, settings_bytes) ||
        overlap(output, capacity, allocator, sizeof(*allocator)))
        return PZ_ARGUMENT;
    *used = 0;

    struct job_reader job = {.allocator = allocator, .settings = settings,
        .expected_pages = page_count, .copies = copies,
        .capacity = capacity, .workspace = workspace, .wire_offset = 4};
    struct pz_callbacks callbacks = {&job, begin_record, raster_data, end_record};
    struct pz_limits limits = {256 * 1024, PJ_MAX_PIXELS * 3u};
    struct pz_decoder *decoder = pz_create(allocator, &callbacks, limits);
    if (!decoder) return PZ_MEMORY;
    uint32_t consumed;
    uint32_t rc = read ? read_job(decoder, allocator, read, context)
                       : pz_write(decoder, wire, wire_bytes, &consumed);
    if (!rc) rc = pz_finish(decoder);
    pz_destroy(decoder);
    if (rc == PZ_CALLBACK && job.error) rc = job.error;
    if (!rc && job.phase != JOB_CLOSED) rc = PZ_FORMAT;
    if (!rc && pj_stage_end(job.scratch, capacity, &job.position, job.pages_start,
                            job.collate ? job.copies : 1))
        rc = PZ_LIMIT;
    if (!rc) {
        for (uint32_t i = 0; i < job.position; i++) output[i] = job.scratch[i];
        *used = job.position;
    }
    if (job.bits) allocator->release(allocator->context, job.bits);
    if (job.scratch) allocator->release(allocator->context, job.scratch);
    if (job.active_mode) allocator->release(allocator->context, job.active_mode);
    return rc;
}

uint32_t pz_build_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes, const struct pz_job_page *settings,
    uint32_t page_count, uint32_t copies, unsigned char *output, uint32_t capacity, uint32_t *used) {
    if (!settings || !copies) return PZ_ARGUMENT;
    return build_job(allocator, wire, wire_bytes, NULL, NULL, settings, page_count, copies,
        output, capacity, used);
}

uint32_t pz_build_m1136_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes,
    unsigned char *output, uint32_t capacity, uint32_t *used) {
    return build_job(allocator, wire, wire_bytes, NULL, NULL, NULL, PJ_MAX_PAGES, 0,
        output, capacity, used);
}

uint32_t pz_build_m1136_job_reader(const struct pz_allocator *allocator, pz_job_read read,
    void *context, unsigned char *output, uint32_t capacity, uint32_t *used) {
    if (!read) return PZ_ARGUMENT;
    return build_job(allocator, NULL, 0, read, context, NULL, PJ_MAX_PAGES, 0,
        output, capacity, used);
}
