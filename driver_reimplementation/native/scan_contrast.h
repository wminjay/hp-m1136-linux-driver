/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Internal scan/SDK arithmetic. */
#ifndef M1136_SCAN_CONTRAST_H
#define M1136_SCAN_CONTRAST_H
#include <stdint.h>
/* Independent LUT interface, not the original SDK bitmap ABI.
 * Contrast is -1000..1000; entries is a power of two in 2..65536.
 * Capacity is in uint32_t entries. Zero contrast produces an identity LUT.
 * Invalid arguments fail with 10 before mutation; success is zero.
 * All nonnull pointers refer to valid caller-owned aligned storage.
 * No allocation, I/O, floating-point dependency or global mutable state. */
uint16_t sc_contrast_table(int32_t,uint32_t,uint32_t *,uint32_t);
/* Convert an unsigned-level LUT to two's-complement sample indices AND
 * output values, as in the acquired signed-LUT helper. Values must be in
 * the LUT domain. Applying this twice restores the unsigned LUT. */
uint16_t sc_signed_lut(uint32_t *,uint32_t,uint32_t);
/* Unpacked scalar row helpers. 8-bit uses 256 entries; 16-bit accepts the
 * above domains (e.g. unpacked 12-bit, not packed/left-aligned SDK pixels).
 * Samples and every LUT value must lie in that domain. Capacity is bytes.
 * Exact in-place is supported; other overlap and LUT aliasing are rejected.
 * Caller handles palettes, channel selection, rows/padding and bitmap state.
 * Bitmap flags, SDK packed layouts/regions and ownership remain external. */
uint16_t sc_remap8(const void *,uint32_t,const uint32_t *,uint32_t,void *,uint32_t);
uint16_t sc_remap16(const void *,uint32_t,const uint32_t *,uint32_t,void *,uint32_t);
/* BGR + reserved byte palette entries. Channel 0 maps all, 1 red, 2 green,
 * 3 blue. Preserve reserved bytes and unselected components; colors 1..256.
 * The LUT has exactly 256 entries; capacity is bytes. Same overlap rules. */
uint16_t sc_remap_palette4(const void *,uint32_t,const uint32_t *,uint32_t,void *,uint32_t);
#endif
