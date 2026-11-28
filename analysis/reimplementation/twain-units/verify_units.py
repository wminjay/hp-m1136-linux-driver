"""Offline coordinate reference and bounded acquired-code CPU comparison.

No PE loader, imports, USB, scanner images or Windows execution is involved.
Only arithmetic basic x87 instructions are admitted. This is emulator evidence,
not proof of physical Windows/FPU execution or the complete TWAIN source.
"""
from pathlib import Path
import ctypes as c
import hashlib
import json
import math
import random
import struct
import subprocess
import time

import pefile
import unicorn
from unicorn import x86_const as x

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / 'driver_reimplementation/native'
DPIS = (75, 100, 150, 200, 300, 600, 1200)


class Original:
    def __init__(self):
        source = json.loads((HERE / 'original-source.json').read_text())
        raw = (ROOT / source['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == source['sha256']
        pe = pefile.PE(data=raw)
        self.mu = mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        mu.mem_map(pe.OPTIONAL_HEADER.ImageBase,
                   (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
        mu.mem_write(pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image())
        mu.mem_map(0x20000000, 0x80000)
        mu.mem_map(0x30000000, 0x1000)
        self.allowed = ((0x10016ee0, 0x100170c6),
                        (0x100173a0, 0x10017495),
                        (0x100174b0, 0x1001758b),
                        (0x10023320, 0x10023345),
                        (0x10023350, 0x100233a4),
                        (0x10024360, 0x10024393))
        self.outside = []
        self.logs = 0
        mu.hook_add(unicorn.UC_HOOK_CODE, self.guard)

    def guard(self, mu, address, size, context):
        if address == 0x1001bd10:
            # Explicit no-op of this known logger only. Arguments remain for
            # the caller's cdecl cleanup. Do not substitute any math helper.
            sp = mu.reg_read(x.UC_X86_REG_ESP)
            ret = struct.unpack('<I', mu.mem_read(sp, 4))[0]
            assert ret in (0x10017482, 0x10017582)
            mu.reg_write(x.UC_X86_REG_ESP, sp + 4)
            mu.reg_write(x.UC_X86_REG_EIP, ret)
            self.logs += 1
        elif not any(lo <= address < hi for lo, hi in self.allowed):
            self.outside.append(hex(address))
            mu.emu_stop()

    def run(self, address, unit, dpi, args=()):
        mu = self.mu
        self.outside = []
        mu.reg_write(x.UC_X86_REG_FPCW, 0x27f)
        mu.reg_write(x.UC_X86_REG_FPSW, 0)
        mu.reg_write(x.UC_X86_REG_FPTAG, 0xffff)
        mu.reg_write(x.UC_X86_REG_ESP, 0x20008000)
        mu.mem_write(0x1007d9c4, struct.pack('<H', unit))
        mu.mem_write(0x1007a538, struct.pack('<I', dpi))
        mu.mem_write(0x1007dbce, b'\0')
        mu.mem_write(0x20008000, struct.pack('<' + 'I' * (len(args) + 1),
                                           0x30000000, *args))
        mu.emu_start(address, 0x30000000, timeout=1000000, count=3000)
        if self.outside or mu.reg_read(x.UC_X86_REG_EIP) != 0x30000000:
            raise RuntimeError((self.outside, hex(mu.reg_read(x.UC_X86_REG_EIP))))
        return mu.reg_read(x.UC_X86_REG_EAX)

    def layout(self, unit, dpi, mils):
        return self.run(0x100173a0, unit, dpi, (mils,))

    def decode(self, unit, dpi, whole, fraction):
        self.mu.mem_write(0x20010000, struct.pack('<hH', whole, fraction))
        return self.run(0x100174b0, unit, dpi, (0x20010000,))

    def physical(self, unit, dpi):
        self.run(0x10016ee0, unit, dpi)
        return struct.unpack('<II', self.mu.mem_read(0x1007d920, 8))


def main():
    start = time.monotonic()
    output = HERE / 'units-reference.dylib'
    argv = ['/usr/bin/cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
            '-ffp-contract=off', '-shared', '-I' + str(NATIVE),
            *(str(NATIVE / (s + '.c')) for s in
              ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file')),
            str(ROOT / 'test_twain_units.c'), '-o', str(output)]
    built = subprocess.run(argv, capture_output=True, timeout=45)
    (HERE / 'reference-compile.stdout').write_bytes(built.stdout)
    (HERE / 'reference-compile.stderr').write_bytes(built.stderr)
    assert built.returncode == 0, built.stderr
    lib = c.CDLL(str(output))
    lib.units_layout_item.argtypes = [c.c_uint16, c.c_uint16, c.c_uint32]
    lib.units_layout_item.restype = c.c_uint32
    lib.units_physical_item.argtypes = [c.c_uint16, c.c_uint16, c.c_uint16]
    lib.units_physical_item.restype = c.c_uint32
    lib.units_decode_top.argtypes = [c.c_uint16, c.c_uint16, c.c_int16,
                                    c.c_uint16, c.POINTER(c.c_uint32)]
    lib.units_decode_top.restype = c.c_uint32
    counts = dict(layout_rational=0, decode_rational=0, physical_rational=0,
                  original_layout=0, original_decode=0, original_physical=0)
    mismatches = []

    def check(group, case, got, expected):
        counts[group] += 1
        if got != expected:
            mismatches.append(dict(group=group, case=case, got=got, expected=expected))
            if len(mismatches) >= 30:
                raise AssertionError(mismatches)

    def pack(raw):
        return ((raw & 65535) << 16) | ((raw >> 16) & 65535)

    def factor(unit, dpi, physical=False):
        if physical:
            return ((1, 1), (127, 50), (6, 1), (72, 1), (1440, 1), (dpi, 1))[unit]
        return ((1, 1), (127, 50), (72, 1), (dpi, 1), (0, 1), (0, 1))[unit]

    orig = Original()
    for dpi in DPIS:
        for unit in range(6):
            mul, div = factor(unit, dpi)
            for mils in range(11691):
                expected = pack(mils * mul * 65536 // (1000 * div) + 1) if unit < 4 else 0
                got = lib.units_layout_item(unit, dpi, mils)
                check('layout_rational', [unit, dpi, mils], got, expected)
                if mils % 113 == 0 or mils in (1, 125, 1000, 8500, 11689, 11690):
                    check('original_layout', [unit, dpi, mils], got,
                          orig.layout(unit, dpi, mils))
            mul, div = factor(unit, dpi, True)
            physical = orig.physical(unit, dpi)
            for i, (cap, mils) in enumerate(((0x1111, 8500), (0x1112, 11690))):
                got = lib.units_physical_item(unit, dpi, cap)
                check('physical_rational', [unit, dpi, cap], got,
                      pack(mils * mul * 65536 // (1000 * div) + 1))
                check('original_physical', [unit, dpi, cap], got, physical[i])

    rng = random.Random(0x1136)
    cases = [(w, f) for w in (-32768, -2, -1, 0, 1, 2, 11, 12, 13, 32767)
             for f in (0, 1, 32767, 32768, 65470, 65471, 65535)]
    cases += [(rng.randint(-32768, 32767), rng.randrange(65536)) for _ in range(1200)]
    # Dense physical-boundary and exact half-way values, plus random raw FIX.
    cases += [(raw // 65536, raw % 65536) for raw in range(0, 32 * 65536, 1999)]
    cases += [(raw // 65536, raw % 65536) for raw in (260096, 780288, 1300480, 1820672)]
    for dpi in DPIS:
        for unit in range(6):
            mul, div = factor(unit, dpi)
            for whole, frac in cases:
                value = whole * 65536 + frac
                if unit < 4:
                    numerator = value * (100 if unit == 3 else 1000) * div
                    denominator = 65536 * mul
                    mils = (numerator * 2 + denominator) // (2 * denominator) if numerator >= 0 else -((-numerator) // denominator)
                else:
                    mils = 0
                valid = unit < 4 and 0 <= mils < (1169 if unit == 3 else 11690)
                # GET supplies the full bed; native unit 3 SET scales all
                # axes down tenfold, including bottom to 1169 mils.
                out = c.c_uint32(0xdeadbeef)
                cc = lib.units_decode_top(unit, dpi, whole, frac, c.byref(out))
                check('decode_rational', [unit, dpi, whole, frac],
                      [cc, out.value], [0, mils] if valid else [10, 0])
                # Compare the numeric helper only where a nonnegative <=bed
                # result is representable by the public ROI bridge.
                if unit < 4 and 0 <= mils < 11690 and abs(whole) < 2000:
                    check('original_decode', [unit, dpi, whole, frac],
                          mils, orig.decode(unit, dpi, whole, frac))
    result = dict(result='PASS' if not mismatches else 'FAIL',
                  counts=counts, mismatches=mismatches, seconds=time.monotonic() - start,
                  unicorn_version=unicorn.__version__, logger_noop_calls=orig.logs,
                  acquired_code_loaded_by_os=False, windows_execution=False,
                  physical_scan=False, fpu_hardware_claim=False, compile_argv=argv)
    (HERE / 'reference-results.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    assert not mismatches


if __name__ == '__main__':
    main()
