#!/usr/bin/env python3
"""Cross-check recovered loader calls against PE instructions, not by executing them.
The comparison covers literal names, their order and exported destination slots.
It is not a proof of whole-function behavioral equivalence.
"""
from collections import Counter
import json
from pathlib import Path
import re
import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_EAX
import pefile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/full-driver/recovery-20261104'
PE_PATH = ROOT/'extracted/support/Ltwvc15u.dll'
C_PATH = OUT/'final-ltwvc/pseudocode.c'
START, SIZE = 0x10074db0, 31848


def main():
    pe = pefile.PE(str(PE_PATH))
    base = pe.OPTIONAL_HEADER.ImageBase
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    instructions = list(md.disasm(pe.get_data(START-base, SIZE), START))
    assert sum(i.size for i in instructions) == SIZE
    destinations = {}
    for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
        if exp.name:
            name = exp.name.decode('ascii')
            m = re.match(r'^\?([^@]+)@@', name)
            if m:
                destinations.setdefault(base+exp.address, set()).add(m.group(1))

    def text_at(address, wide=False):
        assert base <= address < base+pe.OPTIONAL_HEADER.SizeOfImage
        raw = pe.get_data(address-base, 1024)
        if wide:
            for n in range(0, len(raw)-1, 2):
                if raw[n:n+2] == b'\0\0':
                    return raw[:n].decode('utf-16le')
        else:
            return raw.split(b'\0', 1)[0].decode('ascii')
        raise ValueError('Unterminated literal')

    dlls, symbols = [], []
    for n, ins in enumerate(instructions):
        if ins.mnemonic != 'call' or ins.op_str not in ('esi', 'ebp'):
            continue
        literal = None
        for prev in reversed(instructions[max(0,n-10):n]):
            if prev.mnemonic == 'call':
                break
            if prev.mnemonic == 'push' and prev.operands[0].type == X86_OP_IMM:
                literal = prev.operands[0].imm
                break
        assert literal is not None, hex(ins.address)
        ordinal = ins.op_str=='esi' and 0 < literal <= 0xffff
        row = {'call_address':hex(ins.address), 'literal_address':hex(literal),
               'name':('#'+str(literal)) if ordinal else text_at(literal, wide=(ins.op_str=='ebp')),
               'ordinal':literal if ordinal else None}
        if ins.op_str == 'ebp':
            dlls.append(row)
            continue
        destination = None
        for nxt in instructions[n+1:n+10]:
            if nxt.mnemonic == 'call':
                break
            if nxt.mnemonic == 'mov' and len(nxt.operands)==2:
                a,b = nxt.operands
                if a.type==X86_OP_MEM and not a.mem.base and not a.mem.index and b.type==X86_OP_REG and b.reg==X86_REG_EAX:
                    destination = a.mem.disp & 0xffffffff
                    break
                if a.type==X86_OP_REG and a.reg==X86_REG_EAX:
                    break
        assert destination is not None, hex(ins.address)
        row['destination_address'] = hex(destination)
        row['destination_symbols'] = sorted(destinations.get(destination, set()))
        symbols.append(row)

    source = C_PATH.read_text()
    c_raw = re.findall(r'(\w+)\s*=\s*\(\*pdVar1\)\s*\(\s*(\w+)\s*,\s*(?:"([^"]+)"|\(char \*\)(0x[0-9a-f]+))\s*\)', source)
    c_symbols = [(dest,module,name or '#'+str(int(ordinal,16))) for dest,module,name,ordinal in c_raw]
    c_dlls = re.findall(r'\(\*(?:pdVar2|PTR_delay_LoadLibraryW_10209274)\)\s*\(\s*\(ushort \*\)L"([^"]+)"\s*\)', source)
    assert len(symbols)==len(c_symbols)==1603
    assert [r['name'] for r in symbols] == [r[2] for r in c_symbols], 'Symbol-name sequence differs'
    assert len(dlls)==len(c_dlls)==38
    assert [r['name'] for r in dlls] == c_dlls, 'DLL-name sequence differs'
    for asm, c in zip(symbols, c_symbols):
        assert c[0] in asm['destination_symbols'], (asm,c)
        asm['decompiled_destination'] = c[0]
        asm['decompiled_module_handle'] = c[1]
    files = list((ROOT/'extracted').rglob('*'))
    for dll in dlls:
        dll['present_paths'] = [str(p.relative_to(ROOT)) for p in files if p.is_file() and p.name.lower()==dll['name'].lower()]
    calls = Counter(i.op_str for i in instructions if i.mnemonic=='call')
    assert calls == Counter({'esi':1603, 'ebp':38, 'eax':1, 'dword ptr [0x1020a848]':1})
    assert '(*pL_VecInit)(auStack_38c)' in source
    assert '(*pL_VecFree)(auStack_38c)' in source
    assert instructions[-1].mnemonic=='jmp' and instructions[-1].op_str=='0x1007f770'
    assert 'GetLoadedLibraries()' in source
    report = {
        'scope':'Static loader-call and literal/destination comparison, not execution equivalence',
        'instruction_count':len(instructions), 'function_bytes':SIZE,
        'dll_calls':len(dlls), 'symbol_calls':len(symbols),
        'named_symbol_calls':sum(s['ordinal'] is None for s in symbols),
        'ordinal_symbol_calls':sum(s['ordinal'] is not None for s in symbols),
        'literal_sequences_match':True, 'all_symbol_destination_slots_match':True,
        'vector_init_free_same_buffer':True, 'final_GetLoadedLibraries_tailcall_present':True,
        'referenced_dlls_present_in_package':sum(bool(d['present_paths']) for d in dlls),
        'passed':True,
    }
    (OUT/'loader-bindings.json').write_text(json.dumps({'libraries':dlls,'symbols':symbols},indent=2)+'\n')
    (OUT/'loader-verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
