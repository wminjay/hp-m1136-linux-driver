/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_ORIENTATION_H
#define M1136_SCAN_ORIENTATION_H
#include "twain_core.h"
struct so_layout {uint32_t width,height,stride,bytes;};
/* Private canonical dihedral transform: bits0..1 are clockwise quarter turns;
 * bit2 mirrors source X before rotation. Values0..7 only. Pixel groups and
 * palette indices retain their values. No allocation, I/O or retained state.
 * BW rows are four-byte aligned with unused bits/padding defined zero; other
 * output rows are compact. Dimensions<=65535, row<=16384, bytes<=MAX_PAGE. */
uint16_t so_plan(uint32_t,uint32_t,uint16_t,uint16_t,struct so_layout *);
/* Input is immutable and must be disjoint from the declared output capacity.
 * Validate every bound before writing; invalid input leaves output unchanged.
 * No palette modification or DPI resampling. Caller owns both allocations. */
uint16_t so_apply(const struct tw_page *,uint16_t,unsigned char *,uint32_t);
/* Compose a display-space clockwise/counterclockwise quarter turn (+1/-1),
 * or horizontal display mirror. Output publishes only on valid inputs. */
uint16_t so_turn(uint16_t,int,uint16_t *);
uint16_t so_mirror(uint16_t,uint16_t *);
#endif
