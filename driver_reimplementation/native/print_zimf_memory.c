/* SPDX-License-Identifier: GPL-2.0-or-later. Freestanding Windows copy helpers. */
#include <stddef.h>
void *__cdecl memcpy(void *destination,const void *source,size_t bytes) {
    volatile unsigned char *d=destination;const volatile unsigned char *s=source;
    for(size_t i=0;i<bytes;i++)d[i]=s[i];return destination;
}
void *__cdecl memset(void *destination,int value,size_t bytes) {
    volatile unsigned char *d=destination;
    for(size_t i=0;i<bytes;i++)d[i]=(unsigned char)value;return destination;
}
