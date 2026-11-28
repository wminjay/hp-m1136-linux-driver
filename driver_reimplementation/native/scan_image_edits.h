/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_IMAGE_EDITS_H
#define M1136_SCAN_IMAGE_EDITS_H
#include "scan_edit_order.h"
#include "scan_image_list.h"

/* The UI owns each image's records separately from the job defaults. Selecting
 * an image does not copy its records into the defaults. A scalar control edit
 * updates the selected image and the defaults, without changing other images.
 * NULL selected means that there is no current image. These functions retain
 * no pointers and perform no allocation or synchronization. */
uint16_t sie_get(const struct te_list *defaults, const struct te_list *selected,
                 uint16_t use_selected, uint32_t kind, int32_t *value);
uint16_t sie_set(struct te_list *defaults, struct te_list *selected,
                 uint32_t kind, int32_t value);
/* Invoke only for the image navigation control. The observed OnHScroll path
 * changes selection only at code8 (end scroll), and only for a position
 * different from last. changed tells the UI to prepare the selected preview.
 * The independent adapter validates indices and rejects aliases atomically;
 * it does not reproduce MFC fallback or the original invalid-index throw. */
uint16_t sie_scroll(struct sil_list *, int32_t *last, uint32_t code,
                    int32_t position, uint16_t *changed);

/* Only the seven observed scalar-control wrappers are implemented by sie_set:
 * brightness2, sharpen3, contrast4, red7, green8, blue9, saturation10.
 * Other transformations have distinct original wrappers and return BADVALUE.
 * Bounded-storage exhaustion leaves BOTH lists unchanged. The independent
 * storage/return-code policy is not the original CArray allocation/throw ABI.
 * Output/list aliases and partially overlapping list objects are rejected. */
#endif
