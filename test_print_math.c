/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_math.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
union numeric {
  double d;
  uint64_t u;
};
static void expect(double x, double y, double expected, uint32_t range) {
  struct npm_result r;
  assert(
      npm_power(((union numeric){.d = x}).u, ((union numeric){.d = y}).u, &r));
  assert(r.bits == ((union numeric){.d = expected}).u && r.range == range);
}
int main(int argc, char **argv) {
  if (argc == 2 && !strcmp(argv[1], "vectors")) {
    uint64_t xy[2];
    while (fread(xy, sizeof(xy), 1, stdin) == 1) {
      struct npm_result r;
      assert(npm_power(xy[0], xy[1], &r));
      assert(fwrite(&r, sizeof(r), 1, stdout) == 1);
    }
    return ferror(stdin) || ferror(stdout);
  }
  assert(argc == 1);
  struct npm_result nans;
  assert(npm_power(UINT64_C(0x7ff0000000000031), UINT64_C(0xfff8000000000001),
                   &nans) &&
         nans.bits == UINT64_C(0xfff8000000000001) &&
         nans.range == (NPM_NAN | NPM_DOMAIN));
  assert(npm_power(UINT64_C(0xfff8000000000001), UINT64_C(0x7ff8000000000001),
                   &nans) &&
         nans.bits == UINT64_C(0x7ff8000000000001));
  assert(!npm_power(0, 0, NULL));
  expect(2, 3, 8, 0);
  expect(-2, 3, -8, 0);
  expect(-2, 4, 16, 0);
  expect(4, .5, 2, 0);
  expect(0, 0, 1, 0);
  expect(-0., 3, -0., 0);
  expect(-0., 2, 0, 0);
  expect(2, -1074, 0x1p-1074, NPM_TINY);
  expect(2, -1075, 0, NPM_TINY);
  struct npm_result r;
  assert(npm_power(UINT64_C(0x7ff0000000000001), 0, &r) &&
         r.bits == UINT64_C(0x7ff8000000000001) &&
         r.range == (NPM_NAN | NPM_DOMAIN));
  assert(npm_power(UINT64_C(0x3ff0000000000000), UINT64_C(0xfff0000000000000),
                   &r) &&
         r.bits == UINT64_C(0xfff8000000000000) && r.range == NPM_DOMAIN);
  uint32_t table[65536];
  for (uint32_t i = 0; i < 65536; i++)
    table[i] = i;
  assert(!npm_gamma(NULL, 256, 2200) && !npm_gamma(table, 0, 2200) &&
         !npm_gamma(table, 65537, 2200));
  assert(npm_gamma(table, 1, 0) == 2 && npm_gamma(table, 1, 1000) == 2 &&
         npm_gamma(table, 1, 10001) == 2 && !npm_gamma(table, 1, 1));
  uint32_t bad[] = {0, 1, 4, 3};
  assert(!npm_gamma(bad, 4, 2200) && bad[0] == 0 && bad[1] == 1 &&
         bad[2] == 4 && bad[3] == 3);
  for (uint32_t gamma = 100; gamma <= 10000; gamma += 300) {
    for (uint32_t i = 0; i < 256; i++)
      table[i] = i;
    assert(npm_gamma(table, 256, gamma) == (gamma == 1000 ? 2 : 1) &&
           table[0] == 0 && table[255] == 255);
    for (uint32_t i = 1; i < 256; i++)
      assert(table[i] >= table[i - 1] && table[i] < 256);
  }
  for (uint32_t i = 0; i < 65536; i++)
    table[i] = i;
  assert(npm_gamma(table, 65536, 2200) == 1 && table[0] == 0 &&
         table[65535] == 65535);
  for (uint32_t i = 1; i < 65536; i++)
    assert(table[i] >= table[i - 1] && table[i] < 65536);
  puts("print math passed; binary64 numerical core only");
  return 0;
}
