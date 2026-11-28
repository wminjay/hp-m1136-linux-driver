/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_RUNTIME_H
#define M1136_STATUS_RUNTIME_H
#include "status_message.h"
enum { NSA_OPTIONS_MAGIC=0x4e534131,NSA_PROPERTIES=128,NSA_TEXT_LIMIT=32767 };
enum { NSA_ORIGINAL_SPLIT=0,NSA_CORRECTED_SPLIT=1 };
struct nsa_span {const uint16_t *data;uint32_t units;};
struct nsa_property {struct nsa_span key,value;};
/* Properties borrow immutable input tokens/line until the options are no longer
 * used. inputPipe is copied, printerid is numeric; both original special keys
 * stay out of the property dictionary. Last assignment wins; empty keys are
 * ignored, empty values retained. Fresh options are zero-initialized.
 * ORIGINAL_SPLIT preserves the original raw space splitter's end-index-as-count
 * bug. CORRECTED_SPLIT uses delimiter-start, an explicit application policy.
 * Neither raw mode implements shell quoting or treats tabs as delimiters.
 */
struct nsa_options {
  uint32_t magic,error,count,printer_id,has_input;
  uint16_t input_pipe[256];
  struct nsa_property properties[NSA_PROPERTIES];
};
int LM_CALL nsa_parse_tokens(struct nsa_options *,uint32_t,const uint16_t *const *);
int LM_CALL nsa_parse_line(struct nsa_options *,const uint16_t *,uint32_t);
int LM_CALL nsa_option(const struct nsa_options *,const uint16_t *,struct nsa_span *);
/* Clone into caller-owned, suitably aligned memory. All nonempty spans must
 * refer to the source raw prefix or its inline media_storage. Zero-length
 * spans become NULL. The clone has no dependency on the original callback.
 */
int LM_CALL nsa_message_size(const struct nsm_message *,uint32_t *);
int LM_CALL nsa_message_clone(void *,uint32_t,const struct nsm_message *,struct nsm_message **);
#endif
