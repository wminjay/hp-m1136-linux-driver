#!/usr/bin/env python3
"""Local comparison regression; modeled off_t widths, NOT Pi runtime proof.

Compile the exact current comparison with 32/64-bit signed sizes, execute its
boundary cases on the Mac, and syntax-check it for ARMv6 without a sysroot.
The previous 32-bit expression must fail -Werror=sign-compare as a control.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLANG = '/usr/bin/clang'
FLAGS = ['-std=c11', '-Wall', '-Wextra', '-Werror', '-Wsign-compare']


def current_guard():
    source = (ROOT/'driver_reimplementation/native/print_usb_main.c').read_text()
    matches = re.findall(r'^\s*((?:\(uintmax_t\))?before\.st_size > .+?)\) return NULL;$', source, re.M)
    if len(matches) != 1 or 'before.st_size <= 0 ||' not in source:
        raise ValueError('Cannot isolate the real size guard with its nonpositive check')
    header = (ROOT/'driver_reimplementation/native/print_usb_linux.h').read_text()
    limit = re.search(r'^#define PU_MAX_JOB (.+)$', header, re.M).group(1)
    return matches[0], limit


def source_for(bits, guard):
    _, limit = current_guard()
    cases = [('-1', 1), ('0', 1), ('1', 0), ('PU_MAX_JOB-1', 0),
             ('PU_MAX_JOB', 0), ('PU_MAX_JOB+1', 1), ('2147483647', 1)]
    if bits == 64:
        cases += [('4294967296LL', 1), ('9223372036854775807LL', 1), ('(-9223372036854775807LL-1)', 1)]
    else:
        cases += [('(-2147483647-1)', 1)]
    checks = ' || '.join(f'(rejected(({value})) != {expected})' for value, expected in cases)
    return f'''typedef __INT{bits}_TYPE__ size_type;
typedef __UINTMAX_TYPE__ uintmax_t;
#define PU_MAX_JOB {limit}
_Static_assert(sizeof(size_type) * __CHAR_BIT__ == {bits}, "wrong size model");
_Static_assert(PU_MAX_JOB == 16777216u, "limit must remain 16 MiB");
static int rejected(size_type size) {{
    struct {{ size_type st_size; }} before = {{ size }};
    return before.st_size <= 0 || {guard};
}}
int main(void) {{ return {checks}; }}
'''


class SizeGuardTests(unittest.TestCase):
    def check_fixed(self, bits):
        guard, _ = current_guard()
        with tempfile.TemporaryDirectory(prefix='m1136-size-guard-') as directory:
            path = Path(directory)/'guard.c'; binary = Path(directory)/'guard'
            path.write_text(source_for(bits, guard))
            for command in ([CLANG, *FLAGS, '-O2', str(path), '-o', str(binary)],
                            [str(binary)],
                            [CLANG, *FLAGS, '-target', 'armv6-unknown-linux-gnueabihf', '-nostdinc', '-fsyntax-only', str(path)]):
                p = subprocess.run(command, capture_output=True, text=True, timeout=30)
                self.assertEqual(p.returncode, 0, p.stderr)

    def test_32bit_boundary_cases_and_arm_syntax(self):
        self.check_fixed(32)

    def test_64bit_boundary_cases_and_arm_syntax(self):
        self.check_fixed(64)

    def test_old_32bit_expression_is_a_failing_control(self):
        with tempfile.TemporaryDirectory(prefix='m1136-size-old-control-') as directory:
            path = Path(directory)/'old.c'; path.write_text(source_for(32, 'before.st_size > PU_MAX_JOB'))
            p = subprocess.run([CLANG, *FLAGS, '-target', 'armv6-unknown-linux-gnueabihf', '-nostdinc', '-fsyntax-only', str(path)], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('sign-compare', p.stderr)
            self.assertIn('error:', p.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
