/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_JBIG_ABI_H
#define M1136_PRINT_JBIG_ABI_H
#include <stdint.h>
#include <stddef.h>
#if defined(_WIN32)
#define JB_CALL __stdcall
#define JB_CDECL __cdecl
#else
#define JB_CALL
#define JB_CDECL
#endif
typedef void (JB_CDECL *jb_output)(const unsigned char *,uint32_t,void *);
/* Bounded single-plane GC-compatible streaming ABI. Inputs are a20-byte BIH,
 * or24 bytes for StartEx. M1136 SD's DWORD-aligned width, two-line template,
 * optional TP and the original
 * signed fixed-TX parameter are supported. TX0 means no move, positive TX
 * takes effect after the first stripe, negative TX before the first stripe.
 * Nonzero TX requires width>=160; original narrow-width behavior is not copied.
 * Other original profiles and invalid/oversized inputs return NULL/0.
 * First four BIH bytes/MY are normalized; L0=0 selects min(128,height),
 * MX is clamped as in GC, order>15 selects3 and options bit7 is removed.
 * Supported option bits:0x5c, with two-line bit0x40 required. Three-line GC
 * compatibility is unresolved and rejected; the independent whole-image API
 * retains its existing three-line mode. No layers, SDRST or VLENGTH.
 * Up to64M pixels/8MiB compact raster/16MiB total callback data per image.
 *
 * Calls are synchronous, caller serializes each live handle. Callback data
 * lasts only until callback returns; its return value is unused. BIH is sent
 * during Start, complete stripes during Write in4075-byte callback pieces,
 * End sends(NULL,0,context) then frees, without flushing missing rows.
 * Retain no source rows after Write. No spooler/device access or retries.
 * Caller supplies readable control/input pointers and a valid live handle.
 * Write rejects excess/short rows and failures poison the stream until End.
 * Allocation failure is atomic before the first callback (safer than GC's
 * second-allocation failure). Reentrant Write fails; reentrant End is ignored.
 * This does not implement the complete original GC exports or C++ ABI.
 */
void *JB_CALL JBIG_Start(const unsigned char *,int32_t tx,jb_output,void *);
void *JB_CALL JBIG_StartEx(const unsigned char *,int32_t tx,jb_output,void *);
uint32_t JB_CALL JBIG_Write(void *,const unsigned char *,uint32_t input_stride,uint32_t rows);
uint32_t JB_CALL JBIG_End(void *);
/* Private allocation backend; not exported. Zeroed storage is not assumed. */
void *jb_allocate(uint32_t);
void jb_release(void *);
#endif
