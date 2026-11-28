#!/usr/bin/env python3
"""Static row-routing/instruction checks. Does not load or execute the plugin."""
import hashlib
import json
from pathlib import Path
import struct
import capstone as cs
import pefile
if __package__:
    from .inspect_scan_layout import elf_read
else:
    from inspect_scan_layout import elf_read

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/reimplementation/scan-rows'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    plugin = ROOT/'analysis/focused/reference-binaries/bb_marvell-x86_64.so'
    raw = plugin.read_bytes()
    decoder = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    ranges = [('plane-row',0x1190,0x1285),('gray-row',0x1285,0x1341),
              ('brg-row',0x1341,0x1466),('adf-brg-row',0x1466,0x15e0),
              ('route-payload',0x2728,0x287c),('dispatch',0x2c02,0x2c38),
              ('sane-parameters',0x1e85,0x2000)]
    decoded = {}
    for name,start,end in ranges:
        ins = list(decoder.disasm(elf_read(raw,start,end-start),start))
        assert sum(i.size for i in ins)==end-start
        decoded[name] = {i.address:(i.mnemonic,i.op_str) for i in ins}
        (OUT/(name+'.asm')).write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    # Selected instruction patterns, not a whole-function equivalence proof.
    checks = [
        ('plane-row',0x1201,'movzx','r9d, byte ptr [rdx]'),
        ('plane-row',0x1219,'movzx','r9d, byte ptr [rdx + 0x7788c]'),
        ('plane-row',0x1235,'movzx','eax, byte ptr [rdx + 0xef118]'),
        ('plane-row',0x11cf,'imul','r11d, dword ptr [r10 + 0x70]'),
        ('gray-row',0x12a7,'imul','r9d, dword ptr [rcx + 0x70]'),
        ('gray-row',0x12f2,'cmp','dword ptr [rcx + 0x64], 0xd'),
        ('gray-row',0x12f8,'cmp','dword ptr [rdi + 0x57c], 2'),
        ('brg-row',0x1358,'imul','r10d, dword ptr [r8 + 0x70]'),
        ('brg-row',0x1364,'lea','ebp, [r10 + r10*2]'),
        ('brg-row',0x13cb,'lea','ebx, [r9 + r10*2]'),
        ('brg-row',0x13d4,'add','r10d, r9d'),
        ('brg-row',0x13f8,'movzx','r11d, byte ptr [r10 + rdx + 0x94]'),
        ('brg-row',0x1415,'movzx','r11d, byte ptr [rbx + rdx + 0x94]'),
        ('brg-row',0x1432,'movzx','eax, byte ptr [r9 + rdx + 0x94]'),
        ('brg-row',0x1395,'movzx','edx, byte ptr [rax + r9]'),
        ('brg-row',0x139a,'mov','byte ptr [rax], dl'),
        ('brg-row',0x139c,'add','rax, 2'),
        ('brg-row',0x13a5,'lea','eax, [rcx + rcx + 2]'),
        ('sane-parameters',0x1f72,'mov','dword ptr [rsi], 1'),
        ('sane-parameters',0x1f78,'mov','dword ptr [rsi + 0x14], 8'),
        ('route-payload',0x27fe,'lea','rsi, [rip + 0x1d9b]'),
        ('route-payload',0x2805,'mov','eax, dword ptr [rsi + rax*4]'),
        ('route-payload',0x2808,'imul','rax, rax, 0x7788c'),
        ('dispatch',0x2c1d,'sub','eax, 0xa'),
        ('dispatch',0x2c20,'test','eax, 0xfffffffd'),
    ]
    for name,address,op,args in checks:
        assert decoded[name][address]==(op,args),(name,hex(address),decoded[name][address])
    routing = list(struct.unpack('<14I',elf_read(raw,0x45a0,56)))
    assert routing==[0,0,0,0,1,2,0,0,0,0,0,0,0,0]
    win = ROOT/'extracted/catalog/x32/m1130wia2.dll'
    pe = pefile.PE(str(win)); base = pe.OPTIONAL_HEADER.ImageBase
    d32 = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_32)
    for name,start,end in [('wia-header-copy',0x10001250,0x100012c0),
                           ('wia-dispatch',0x100012c0,0x100013d4),('wia-color-consumer',0x10001410,0x10001644)]:
        ins = list(d32.disasm(pe.get_data(start-base,end-start),start))
        decoded[name] = {i.address:(i.mnemonic,i.op_str) for i in ins}
        (OUT/(name+'.asm')).write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    # The final 52 bytes are a jump table, NOT x86 instructions.
    win_table = list(struct.unpack('<13I',pe.get_data(0x100013d4-base,52)))
    assert win_table == [0x10001347,0x100013c1,0x10001300,0x10001305,0x1000130a,
                         0x100012f8,0x100013c1,0x100013c1,0x100013c1,0x10001312,
                         0x10001347,0x10001312,0x100012f8]
    win_checks = [(0x100012e3,'dec','eax'),
                  (0x10001300,'lea','esi, [edi + 0x48]'),
                  (0x10001305,'lea','esi, [edi + 0x70]'),
                  (0x1000130a,'lea','esi, [edi + 0x98]'),
                  (0x100012f8,'lea','esi, [edi + 0xc0]')]
    for address,op,args in win_checks:
        assert decoded['wia-dispatch'][address]==(op,args)
    assert decoded['wia-color-consumer'][0x1000160a]==('add','ecx, 3')
    assert decoded['wia-color-consumer'][0x1000162c]==('cmp','ecx, dword ptr [edi + 0x18c]')
    source = ROOT/'analysis/reference-source/hplip-3.22.10+dfsg0/scan/sane/marvell.c'
    result = {
        'scope':'Static table and selected instruction patterns; no binary execution or complete behavior proof',
        'passed':True,'instruction_patterns_checked':len(checks)+len(win_checks)+2,
        'wia_header_word_08_use':'context+0x18c is a loop bound in 0x10001410, counter steps by 3; not interpreted as universal image height',
        'wia_format_table_at_100013d4':{str(i+1):hex(target) for i,target in enumerate(win_table)},
        'wia_buffer_offsets':{'3':'0x48','4':'0x70','5':'0x98','6':'0xc0'},
        'sane_contract':'format enum 1 = pixel-interleaved RGB, depth = 8 bits/component',
        'elf_table_45a0':routing,'separate_plane_slots':{'3':0,'4':1,'5':2},
        'separate_output_slot_order':[0,1,2],
        'brg_output_offsets_in_plane_strides':[1,2,0],
        'profile_policy':{'flatbed_only':True,'sample_bits':8,'accepted_formats':[3,4,5,6,10],
                          'header_stride_factor':1,'unknown_header_words_04_08':'retained in caller-owned original frame; not interpreted by row core'},
        'not_automatically_proven':['all control flow','format availability on real M1136',
                                    'full WIA output ABI','meaning of partial-BRG compaction behavior'],
        'sources':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (plugin,win,source,source.with_name('sane.h'))},
    }
    (OUT/'row-layout-verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
