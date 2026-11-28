/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_FIRST_PAGE_ADMISSION_H
#define M1136_FIRST_PAGE_ADMISSION_H
#include "print_first_page_transaction.h"
#include "print_first_page_authority.h"
/* Call once in the dedicated child before transaction. Adopts BOTH validated
 * distinct blocking pipe endpoints on success. No retry/rebind or destructor.
 * READY is only a checkpoint. A decision packet alone is never authority. */
int pfp_bind_first_page_gate(int ready, int decision, const unsigned char session[32]);
#endif
