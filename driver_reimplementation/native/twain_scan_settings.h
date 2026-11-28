/* SPDX-License-Identifier: GPL-2.0-or-later. Internal TWAIN selection helpers. */
#ifndef M1136_TWAIN_SCAN_SETTINGS_H
#define M1136_TWAIN_SCAN_SETTINGS_H
#include "twain_core.h"
int tw_scan_cap_enumeration(const struct tw_source *,uint16_t,uint16_t *,uint32_t *,uint32_t *,uint32_t *,uint32_t *);
uint16_t tw_scan_cap_set(struct tw_source *,uint16_t,uint16_t,uint32_t);
uint16_t tw_scan_cap_reset(struct tw_source *,uint16_t);
uint16_t tw_scan_layout(struct tw_source *,uint16_t,struct tw_image_layout *);
/* Original scan parameter slice: signed mils /10 towards zero, cap flatbed
 * bottom at1169 and right at the returned maximum. Output order T/L/B/R.
 * Arithmetic only: negative or unordered results can remain in this output;
 * the acquisition adapter separately validates its supported physical domain.
 * Allows in-place conversion and publishes atomically on structural success. */
uint16_t tw_scan_endpoints(const int32_t [4],int32_t,uint16_t,int32_t [4]);
uint32_t tw_scan_mils_item(uint32_t);
uint32_t tw_scan_physical_item(const struct tw_source *,uint16_t);
void tw_scan_refresh_physical(struct tw_source *);
uint16_t tw_scan_units_container(struct tw_source *,const struct tw_capability *);
uint16_t tw_scan_brightness_container(struct tw_source *,const struct tw_capability *);
uint16_t tw_scan_selection_container(struct tw_source *,const struct tw_capability *);
uint16_t tw_scan_resolution_container(struct tw_source *,const struct tw_capability *);
uint16_t tw_scan_count_container(struct tw_source *,const struct tw_capability *);
uint16_t tw_scan_indicators_container(struct tw_source *,const struct tw_capability *);
/* UTF-16 executable path length excludes NUL. Read no more than length units;
 * empty/failure/truncation (length >=260) deterministically selects ONEVALUE. */
uint16_t tw_scan_units_application_container(const uint16_t *,uint32_t);
#endif
