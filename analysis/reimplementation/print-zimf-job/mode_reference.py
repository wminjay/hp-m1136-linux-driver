"""Run the original SD x86 page customizer with synthetic property-map services."""
import hashlib
from pathlib import Path
import struct

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
    UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
)

ROOT = Path(__file__).resolve().parents[3]
ORIGINAL = ROOT / 'extracted/drv32/HPM1210SD.DLL'
SHA256 = '54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
ENTRY = 0x100076e0


def observe(image, image_base, flags, video):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(image_base, (len(image) + 4095) & ~4095)
    cpu.mem_write(image_base, image)
    cpu.mem_map(0x200000, 0x10000)
    obj, metadata, provider, vtable, context, dm, private = range(0x200000, 0x207000, 0x1000)
    getter, stop, stack = 0x207000, 0x208000, 0x20eff0

    def put(address, value):
        cpu.mem_write(address, struct.pack('<I', value))

    def read(address):
        return struct.unpack('<I', cpu.mem_read(address, 4))[0]

    put(obj + 4, provider)
    put(provider, vtable)
    put(vtable + 0x1c, getter)
    put(context + 0x170, dm)
    put(context + 0x174, private)
    put(dm + 0x3e, 1)
    put(private + 0x40, video)
    put(private + 0x180, flags)
    put(stack, stop)
    put(stack + 4, metadata)
    cpu.reg_write(UC_X86_REG_ESP, stack)
    cpu.reg_write(UC_X86_REG_ECX, obj)
    preserved = (UC_X86_REG_EBX, UC_X86_REG_EBP, UC_X86_REG_ESI, UC_X86_REG_EDI)
    for register in preserved:
        cpu.reg_write(register, 0x12340000 + register)
    seen = []

    def hook(emu, address, size, _):
        sp = emu.reg_read(UC_X86_REG_ESP)
        if address == getter:
            assert emu.reg_read(UC_X86_REG_ECX) == provider
            result, args = context, 0
        elif address in (0x10006810, 0x10005300):
            result, args = 0, 4
        elif address == 0x10004630:
            assert cpu.mem_read(read(sp + 4), 10) == b'startPage\0'
            result, args = 1, 4
        elif address == 0x10004410:
            # Empty raster metadata skips alignment, allocation and pixel work.
            result, args = 0, 8
        elif address == 0x10005d50:
            names = {0x1002aaa8: 'tonersave', 0x1002aaa4: 'ret', 0x1002a8ec: 'resolutionY'}
            key = read(sp + 8)
            if key in names:
                value = read(sp + 12)
                assert read(value + 8) == 2
                seen.append((names[key], read(value)))
            else:
                assert key == 0x1002a978
            result, args = 0, 0
        else:
            return
        emu.reg_write(UC_X86_REG_ESP, sp + 4 + args)
        emu.reg_write(UC_X86_REG_EAX, result)
        emu.reg_write(UC_X86_REG_EIP, read(sp))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(ENTRY, stop, count=10000)
    assert cpu.reg_read(UC_X86_REG_EIP) == stop
    assert cpu.reg_read(UC_X86_REG_ESP) == stack + 8
    assert all(cpu.reg_read(reg) == 0x12340000 + reg for reg in preserved)
    return seen


def main():
    assert hashlib.sha256(ORIGINAL.read_bytes()).hexdigest() == SHA256
    pe = pefile.PE(str(ORIGINAL))
    for flags in (0, 4, 8, 12):
        for video in (0, 1, 2):
            observed = observe(pe.get_memory_mapped_image(), pe.OPTIONAL_HEADER.ImageBase, flags, video)
            expected = []
            if flags & 8:
                expected.append(('tonersave', 1))
            if flags & 4:
                expected.append(('ret', 1))
            if video == 1:
                expected.append(('resolutionY', 400))
            assert observed == expected, (flags, video, observed, expected)
    print('12 original x86 page-customizer cases matched')


if __name__ == '__main__':
    main()
