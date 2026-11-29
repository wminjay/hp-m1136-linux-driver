"""Observe the original SD's media property and ZJS media and RET table entries."""
import configparser
import hashlib
from pathlib import Path
import struct

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP

ROOT = Path(__file__).resolve().parents[3]
SD = ROOT / "extracted/drv32/HPM1210SD.DLL"
SDD = ROOT / "extracted/catalog/English/PrntDriver/HPM1130SD.SDD"
SD_SHA256 = "54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa"
SDD_SHA256 = "bd9dd373d1fcf887a9c0aed5005c5c17b03da94a2476ece114101c6298a0f913"


def observe(pe, codes):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    base = pe.OPTIONAL_HEADER.ImageBase
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(0, 4096)
    cpu.mem_map(0x200000, 0x10000)
    context, obj, mode, private, prop_map = range(0x201000, 0x206000, 0x1000)
    slots, stop, stack = 0x206000, 0x207000, 0x20eff0
    node, end, payload = prop_map + 0x100, prop_map + 0x200, prop_map + 0x300
    strings, properties, entries = {}, [], {}

    def put(address, value):
        cpu.mem_write(address, struct.pack("<I", value))

    def get(address):
        return struct.unpack("<I", cpu.mem_read(address, 4))[0]

    def hook(machine, address, size, data):
        sp = machine.reg_read(UC_X86_REG_ESP)
        if address == 0x10004630:
            assert machine.mem_read(get(sp + 4), 10) == b"startPage\0"
            result, args = 1, 4
        elif address == 0x10005d50:
            assert get(sp + 4) == prop_map
            key = get(sp + 8)
            if key == 0x1002a978:
                value = get(sp + 12)
                properties.append((get(value), get(value + 8)))
            result, args = 0, 0
        elif address == 0x10003f20:
            assert get(sp + 8) <= 32
            result = machine.reg_read(UC_X86_REG_ECX)
            strings[result] = bytes(machine.mem_read(get(sp + 4), get(sp + 8))).decode("ascii")
            args = 8
        elif address == 0x1000b100:
            key = strings[get(sp + 4)]
            assert key not in entries
            result, args = slots + len(entries) * 8, 4
            entries[key] = result
        elif address == 0x10003ff0:
            assert strings[get(sp + 8)] == "mediaType"
            result, args = get(sp + 4), 8
            put(result, prop_map)
            put(result + 4, node if properties else end)
            if properties:
                put(payload, properties[0][0])
        else:
            return
        machine.reg_write(UC_X86_REG_EAX, result)
        machine.reg_write(UC_X86_REG_ESP, sp + 4 + args)
        machine.reg_write(UC_X86_REG_EIP, get(sp))

    def run(entry, argument, this, popped, fallback=0):
        put(stack, stop)
        put(stack + 4, argument)
        put(stack + 8, fallback)
        cpu.reg_write(UC_X86_REG_ESP, stack)
        cpu.reg_write(UC_X86_REG_ECX, this)
        cpu.emu_start(entry, stop, count=30000)
        assert cpu.reg_read(UC_X86_REG_EIP) == stop
        assert cpu.reg_read(UC_X86_REG_ESP) == stack + 4 + popped
        return cpu.reg_read(UC_X86_REG_EAX)

    put(obj + 4, context)
    put(context + 0x170, mode)
    put(context + 0x174, private)
    put(prop_map + 4, end)
    put(node + 0x28, payload)
    put(node + 0x30, 4)
    cpu.hook_add(UC_HOOK_CODE, hook)
    for code in codes:
        for fields in (0, 0x02000000):
            properties.clear()
            put(mode + 0x28, fields)
            put(mode + 0x84, code)
            run(0x10006490, prop_map, obj, 4)
            assert properties == ([(code, 3)] if fields else [])
            value = run(0x10004410, 0x1002a978, prop_map, 8)
            assert value == (code if fields else 0)
    run(0x1000c0b0, prop_map, 0, 0)
    media = entries["mediaType"]
    assert (get(media), get(media + 4)) == (6, 1)
    ret = entries["ret"]
    assert (get(ret), get(ret + 4)) == (22, 1)


def main():
    assert hashlib.sha256(SD.read_bytes()).hexdigest() == SD_SHA256
    assert hashlib.sha256(SDD.read_bytes()).hexdigest() == SDD_SHA256
    ini = configparser.ConfigParser(interpolation=None, strict=False, inline_comment_prefixes=(";",))
    ini.read(SDD, encoding="ascii")
    types = [int(code) for code in ini["DefaultPrinter"]["Media"].split(",")]
    observe(pefile.PE(str(SD)), types)
    print(f"{2 * len(types)} original page-property cases passed; mediaType maps to ZJS item 6, UINT32")
    print("RET maps to ZJS item 22, UINT32")


if __name__ == "__main__":
    main()
