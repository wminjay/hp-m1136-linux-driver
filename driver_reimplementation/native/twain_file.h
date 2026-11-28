/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_FILE_H
#define M1136_TWAIN_FILE_H
#include "twain_core.h"
uint16_t tw_file_setup(struct tw_source *,uint16_t,struct tw_setup_file *);
uint16_t tw_file_transfer(struct tw_source *);
#endif
