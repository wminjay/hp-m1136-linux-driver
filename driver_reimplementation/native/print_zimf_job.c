/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_zimf_job.h"

enum job_phase {
    JOB_START, JOB_MODE, JOB_BETWEEN_PAGES, JOB_RASTER, JOB_PAGE_END,
    JOB_PAGE_MODE, JOB_INDEX, JOB_CLOSE, JOB_CLOSED
};

struct job_reader {
    const struct pz_allocator *allocator;
    const struct pz_job_page *settings;
    struct pj_page pages[PJ_MAX_PAGES];
    unsigned char *bits[PJ_MAX_PAGES];
    struct pz_raster raster;
    enum job_phase phase;
    uint32_t expected_pages, page_count, bit_bytes, error;
    uint32_t row, column, channel, pixel, raster_active;
};

static int range(const void *p, uint32_t n) {
    return p && (uintptr_t)p <= UINTPTR_MAX - n;
}

static int overlap(const void *a, uint32_t na, const void *b, uint32_t nb) {
    return (uintptr_t)a < (uintptr_t)b + nb && (uintptr_t)b < (uintptr_t)a + na;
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

static uint32_t packet_kind(const struct pz_record *record, uint32_t expected) {
    const unsigned char *tags;
    struct pz_tag tag;
    uint32_t bytes, offset = 0, value;
    if (record->vector_count != 1 || pz_vector(record, 0, &tags, &bytes) ||
        pz_tag_next(tags, bytes, &offset, &tag) || tag.id ||
        pz_tag_uint(&tag, &value) || value != expected)
        return 0;
    while (offset < bytes)
        if (pz_tag_next(tags, bytes, &offset, &tag)) return 0;
    return 1;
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
    const struct pz_job_page *setting = &job->settings[job->page_count];
    job->pages[job->page_count] = (struct pj_page){
        {bits, bitmap_bytes, stride * 8, raster->height, setting->stripe_height, setting->codec},
        raster->width, setting->resolution_x, setting->resolution_y,
        setting->paper, setting->source, setting->media, setting->toner_save
    };
    job->bits[job->page_count] = bits;
    job->bit_bytes += bitmap_bytes;
    job->row = job->column = job->channel = 0;
    job->raster_active = 1;
    return 1;
}

static uint32_t begin_record(void *context, const struct pz_record *record) {
    struct job_reader *job = context;
    uint32_t kind = record->kind, flags = record->flags;
    if (!zero_bytes(record->metadata + 24, 4))
        return reject(job, PZ_UNSUPPORTED);
    if (job->phase == JOB_RASTER && kind == 9 && !flags)
        return begin_raster(job, record);
    if (record->external) return reject(job, PZ_UNSUPPORTED);

    if (!flags && !record->vector_count) {
        if (kind == 0 && job->phase == JOB_START) job->phase = JOB_MODE;
        else if (kind == 2 && job->phase == JOB_BETWEEN_PAGES &&
            job->page_count < job->expected_pages) job->phase = JOB_RASTER;
        else if (kind == 3 && job->phase == JOB_PAGE_END) job->phase = JOB_PAGE_MODE;
        else if (kind == 4 && job->phase == JOB_BETWEEN_PAGES &&
            job->page_count == job->expected_pages) job->phase = JOB_INDEX;
        else return reject(job, PZ_FORMAT);
        return 1;
    }

    if (kind == 1 && !flags && job->phase == JOB_MODE && packet_kind(record, 1))
        job->phase = JOB_BETWEEN_PAGES;
    else if (kind == 5 && !flags && job->phase == JOB_BETWEEN_PAGES && packet_kind(record, 4))
        return 1;
    else if (kind == 13 && !flags && job->phase == JOB_PAGE_MODE && packet_kind(record, 3)) {
        job->page_count++;
        job->phase = JOB_BETWEEN_PAGES;
    } else if (kind == 12 && flags == job->page_count && job->phase == JOB_INDEX && packet_kind(record, 2))
        job->phase = JOB_CLOSE;
    else if (kind == 0 && flags == UINT32_MAX && job->phase == JOB_CLOSE)
        job->phase = JOB_CLOSED;
    else return reject(job, PZ_FORMAT);
    return 1;
}

static uint32_t raster_data(void *context, uint32_t offset, const unsigned char *data, uint32_t count) {
    struct job_reader *job = context;
    const struct pz_raster *raster = &job->raster;
    uint32_t stride = job->pages[job->page_count].bitmap.width / 8;
    unsigned char *bits = job->bits[job->page_count];
    (void)offset;

    while (count) {
        if (job->column >= raster->row_bytes) {
            uint32_t padding = raster->stride - job->column;
            uint32_t skip = count < padding ? count : padding;
            data += skip;
            count -= skip;
            job->column += skip;
        } else {
            unsigned char value = *data++;
            count--;
            if (!job->channel) {
                if (value != 0 && value != 255) return reject(job, PZ_UNSUPPORTED);
                job->pixel = value;
            } else if (value != job->pixel) {
                return reject(job, PZ_UNSUPPORTED);
            }
            if (++job->channel == 3) {
                uint32_t x = job->column / 3;
                uint32_t y = raster->flags == 0x90 ? raster->height - 1 - job->row : job->row;
                if (!value) bits[y * stride + x / 8] |= (unsigned char)(0x80 >> (x % 8));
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

uint32_t pz_build_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes,
    const struct pz_job_page *settings, uint32_t page_count, uint32_t copies,
    unsigned char *output, uint32_t capacity, uint32_t *used) {
    uint32_t workspace;
    if (!page_count || page_count > PJ_MAX_PAGES || !copies || copies > INT32_MAX ||
        pj_workspace(capacity, 1, &workspace) || !range(allocator, sizeof(*allocator)) ||
        !allocator->allocate || !allocator->release || !wire_bytes || !range(wire, wire_bytes) ||
        !range(output, capacity) || !range(used, sizeof(*used)))
        return PZ_ARGUMENT;

    uint32_t settings_bytes = page_count * sizeof(*settings);
    if (!range(settings, settings_bytes) ||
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
        .expected_pages = page_count};
    struct pz_callbacks callbacks = {&job, begin_record, raster_data, end_record};
    struct pz_limits limits = {256 * 1024, PJ_MAX_PIXELS * 3u};
    struct pz_decoder *decoder = pz_create(allocator, &callbacks, limits);
    if (!decoder) return PZ_MEMORY;
    uint32_t consumed;
    uint32_t rc = pz_write(decoder, wire, wire_bytes, &consumed);
    if (!rc) rc = pz_finish(decoder);
    pz_destroy(decoder);
    if (rc == PZ_CALLBACK) rc = job.error;
    if (!rc && (job.phase != JOB_CLOSED || job.page_count != page_count)) rc = PZ_FORMAT;
    if (!rc) {
        void *scratch = allocator->allocate(allocator->context, workspace);
        if (scratch) {
            uint32_t result = pj_build_job(job.pages, page_count, copies, output, capacity,
                used, scratch, workspace);
            rc = result == PJ_OK ? PZ_OK : result == PJ_ARGUMENT ? PZ_ARGUMENT : PZ_LIMIT;
            allocator->release(allocator->context, scratch);
        } else rc = PZ_MEMORY;
    }
    for (uint32_t i = 0; i < page_count; i++)
        if (job.bits[i]) allocator->release(allocator->context, job.bits[i]);
    return rc;
}
