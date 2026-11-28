/* SPDX-License-Identifier: GPL-2.0-or-later. Pure math probe, no device I/O. */
#include "print_math.h"
#include <stddef.h>
#define IMPORT __attribute__((dllimport))
IMPORT void *NPM_CALL LoadLibraryW(const uint16_t *);
IMPORT void *NPM_CALL GetProcAddress(void *,const char *);
IMPORT int NPM_CALL FreeLibrary(void *);
IMPORT void NPM_CALL ExitProcess(uint32_t);
IMPORT void *NPM_CALL GetStdHandle(uint32_t);
IMPORT int NPM_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int(NPM_CALL *power_fn)(uint64_t,uint64_t,struct npm_result *);
typedef int(NPM_CALL *gamma_fn)(uint32_t *,uint32_t,uint32_t);
void math_probe_main(void) {
  void *module=LoadLibraryW(u"m1136_print_math_partial.dll");int pass=0;
  if(module) {
    power_fn power=(power_fn)GetProcAddress(module,"npm_power");gamma_fn gamma=(gamma_fn)GetProcAddress(module,"npm_gamma");
    struct npm_result result;uint32_t table[256];for(uint32_t i=0;i<256;i++)table[i]=i;
    pass=power&&gamma&&power(UINT64_C(0x4000000000000000),UINT64_C(0x4008000000000000),&result)&&result.bits==UINT64_C(0x4020000000000000)&&!result.range;
    pass=pass&&power(UINT64_C(0x3ff0000000000000),UINT64_C(0xfff0000000000000),&result)&&result.bits==UINT64_C(0xfff8000000000000)&&result.range==NPM_DOMAIN;
    pass=pass&&gamma(table,256,2200)==1&&table[0]==0&&table[64]==136&&table[255]==255;
    if(!FreeLibrary(module))pass=0;
  }
  const char *message=pass?"print math passed; no device I/O\n":"print math failed\n";
  uint32_t n=0,done=0;while(message[n])n++;(void)WriteFile(GetStdHandle((uint32_t)-11),message,n,&done,NULL);ExitProcess(pass?0:1);
}
