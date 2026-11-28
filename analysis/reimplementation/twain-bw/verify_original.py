"""CPU-only execution of the acquired Gray8 palette threshold leaf.

Only Get/PutBitmapColors are simulated against an identity grayscale palette.
No Windows loader, other SDK code, files or device access is invoked.
"""
from pathlib import Path
import hashlib
import json
import struct
import time

import pefile
import unicorn
from unicorn import x86_const as x

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    start = time.monotonic()
    source = next(s for s in json.loads((HERE/'original-sources.json').read_text())
                  if s['path'].endswith('/Ltimgutl15u.dll'))
    raw = (ROOT/source['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == source['sha256']
    pe = pefile.PE(data=raw)
    mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
    mu.mem_map(pe.OPTIONAL_HEADER.ImageBase, (pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
    mu.mem_write(pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image())
    mu.mem_map(0x20000000, 0x40000)
    mu.mem_map(0x30000000, 0x1000)
    palette = bytes(v for i in range(256) for v in (i, i, i, 0))
    mu.mem_write(0x20010028, struct.pack('<I', 256))
    captured = []
    outside = []
    intercepted = []

    def guard(mu, address, size, context):
        if address in (0x100165a2, 0x100165de):
            sp = mu.reg_read(x.UC_X86_REG_ESP)
            ret, bitmap, first, count, target = struct.unpack('<5I', mu.mem_read(sp, 20))
            assert bitmap == 0x20010000 and first == 0 and count == 256
            if address == 0x100165a2:
                assert ret == 0x10008354
                mu.mem_write(target, palette)
            else:
                assert ret == 0x10008562
                captured.append(bytes(mu.mem_read(target, 1024)))
            intercepted.append(address)
            mu.reg_write(x.UC_X86_REG_EAX, 1)
            mu.reg_write(x.UC_X86_REG_ESP, sp+20)
            mu.reg_write(x.UC_X86_REG_EIP, ret)
        elif not 0x10008330 <= address < 0x10008580:
            outside.append(hex(address))
            mu.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, guard)
    tables = (0x20020000, 0x20020400, 0x20020800)
    mu.mem_write(0x20021000, struct.pack('<3I', *tables))
    digests = []
    for threshold in range(256):
        mu.reg_write(x.UC_X86_REG_ESP, 0x20008000)
        mu.reg_write(x.UC_X86_REG_EAX, 0)
        mu.mem_write(0x20008000, struct.pack('<7I', 0x30000000, 0x20010000,
                                           threshold, 255, 0xffffff, 0, 0x20021000))
        mu.emu_start(0x10008330, 0x30000000, timeout=1000000, count=100000)
        assert not outside and mu.reg_read(x.UC_X86_REG_EIP) == 0x30000000
        assert mu.reg_read(x.UC_X86_REG_EAX) == 1 and len(captured) == threshold+1
        expected = bytes(v for i in range(256) for v in ((255 if i >= threshold else 0),)*3+(0,))
        assert captured[-1] == expected, threshold
        digests.append(hashlib.sha256(captured[-1]).hexdigest())
    result = dict(result='PASS-acquired-identity-Gray8-palette-leaf', thresholds=256,
                  input_values_per_threshold=256, pixel_decisions=65536,
                  palette_sha256=digests, intercepted_calls=len(intercepted),
                  unicorn_version=unicorn.__version__, seconds=time.monotonic()-start,
                  allowed_math_or_palette_function='0x10008330..0x1000857f',
                  simulated_imports=['L_GetBitmapColors ordinal74', 'L_PutBitmapColors ordinal172'],
                  Windows_execution=False, full_SDK_execution=False, physical_scan=False)
    (HERE/'original-reference-results.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'palette_sha256'}))


if __name__ == '__main__':
    main()
