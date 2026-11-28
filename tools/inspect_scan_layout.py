#!/usr/bin/env python3
"""Static PE/ELF layout checks. No DLL/plugin execution or scanner I/O."""
import hashlib
import json
from pathlib import Path
import struct
import capstone as cs
from capstone.x86_const import X86_OP_IMM, X86_OP_MEM, X86_OP_REG
import pefile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/reimplementation/scan-core-20261104'


def elf_read(raw, address, size):
    if raw[:6] != b'\x7fELF\x02\x01':
        raise ValueError('Expected little-endian ELF64')
    phoff = struct.unpack_from('<Q',raw,32)[0]
    stride, count = struct.unpack_from('<HH',raw,54)
    for n in range(count):
        kind, flags, offset, va, pa, filesz, memsz, align = struct.unpack_from('<II6Q',raw,phoff+n*stride)
        if kind==1 and va <= address and address+size <= va+filesz:
            data = raw[offset+address-va:offset+address-va+size]
            if len(data)!=size:
                raise ValueError('Truncated ELF mapping')
            return data
    raise ValueError('Requested ELF bytes not file-backed')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    win = ROOT/'extracted/catalog/x32/m1130wia2.dll'
    plugin = ROOT/'analysis/focused/reference-binaries/bb_marvell-x86_64.so'
    pe = pefile.PE(str(win)); base = pe.OPTIONAL_HEADER.ImageBase
    d32 = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_32); d32.detail = True
    facts = {}
    imports = {i.ordinal:i.address for dll in pe.DIRECTORY_ENTRY_IMPORT
               if dll.dll.lower()==b'ws2_32.dll' for i in dll.imports}
    for label,va,size,count,ordinal in (
        ('settings-to-wire',0x100036e0,0x130,25,8),
        ('settings-from-wire',0x10003810,0x130,25,14),
        ('image-header-from-wire',0x100029b0,0x80,6,14)):
        ins = list(d32.disasm(pe.get_data(va-base,size),va))
        (OUT/f'{label}.asm').write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
        stores = [i.operands[0].mem.disp for i in ins if i.mnemonic=='mov'
                  and i.operands[0].type==X86_OP_MEM
                  and i.reg_name(i.operands[0].mem.base)=='esi'
                  and i.operands[1].type==X86_OP_REG and i.reg_name(i.operands[1].reg)=='eax']
        assert stores==list(range(0,count*4,4)),(label,stores)
        network_calls = 0
        for i in ins:
            if i.mnemonic=='call' and i.operands[0].type==X86_OP_IMM:
                target = i.operands[0].imm
                thunk = next(d32.disasm(pe.get_data(target-base,6),target))
                if (thunk.mnemonic=='jmp' and thunk.operands[0].type==X86_OP_MEM
                    and thunk.operands[0].mem.disp==imports[ordinal]):
                    network_calls += 1
        assert network_calls==count,(label,network_calls)
        # The six-field routine also calls ReadFile's wrapper before conversion.
        facts[label] = {'entry':hex(va),'size_bytes':count*4,'converted_offsets':stores,
                        'network_order_import_ordinal':ordinal}
    for label,va,size in (('settings-worker',0x10001000,0x1fa),('image-payload-reader',0x10002a30,0x1b0)):
        ins = list(d32.disasm(pe.get_data(va-base,size),va))
        (OUT/f'{label}.asm').write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    raw = plugin.read_bytes()
    d64 = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64); d64.detail = True
    ins = list(d64.disasm(elf_read(raw,0x15e0,0xa4),0x15e0))
    offsets = [i.operands[0].mem.disp for i in ins if i.mnemonic=='mov'
               and i.operands[0].type==X86_OP_MEM and i.reg_name(i.operands[0].mem.base)=='rdi']
    expected = list(range(0,36,4))+[40]+list(range(60,100,4))
    assert offsets==expected,offsets
    facts['plugin-settings-receive'] = {'elf_entry':'0x15e0','copied_swapped_offsets':offsets,
                                       'not_copied_offsets':[36,44,48,52,56]}
    (OUT/'plugin-settings-receive.asm').write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    for label,va,size in (('plugin-start',0x2101,0x627),('plugin-messages',0x1750,0x351)):
        ins = list(d64.disasm(elf_read(raw,va,size),va))
        (OUT/f'{label}.asm').write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    constants = {hex(a):struct.unpack('<d',elf_read(raw,a,8))[0] for a in (0x45d8,0x45e0,0x45e8,0x45f0)}
    assert constants=={'0x45d8':100.0,'0x45e0':25.4,'0x45e8':65536.0,'0x45f0':1/65536},constants
    facts['plugin-coordinate-constants'] = constants
    facts['sources'] = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (win,plugin)}
    facts['scope'] = 'Static byte-order/store-pattern and constant checks; field semantics also require manual data-flow review'
    facts['passed'] = True
    (OUT/'layout-verification.json').write_text(json.dumps(facts,indent=2)+'\n')
    print(json.dumps(facts,indent=2))


if __name__=='__main__':
    main()
