#!/usr/bin/env python3
"""Static provenance/table/Windows-instruction checks; no vendor execution."""
import hashlib
import json
from pathlib import Path
import re
import sys
import capstone
import pefile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from driver_reimplementation.print_jbig_tables import LSZ,NMPS,NLPS
REF=ROOT/'analysis/reference-source/jbigkit-2.2'


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect():
    manifest=REF/'manifest.json'; meta=json.loads(manifest.read_text()); hashes=meta['sha256']
    for name,h in hashes.items(): assert digest(ROOT/name)==h,name
    source=(REF/'jbigkit-2.2/libjbig/jbig_ar.c').read_text()
    for name,table in [('lsztab',LSZ),('nmpstab',NMPS),('nlpstab',NLPS)]:
        raw=re.search(r'\b'+name+r'\[113\] = \{(.*?)\};',source,re.S).group(1)
        assert tuple(int(v.strip(),0) for v in raw.split(',') if v.strip())==table
    assert digest(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt')==digest(REF/'jbigkit-2.2/COPYING')
    binary=ROOT/'extracted/drv32/HPM1210GC.dll'; pe=pefile.PE(str(binary))
    md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    instructions={i.address:(i.mnemonic,i.op_str,i.bytes.hex()) for i in md.disasm(pe.get_data(0x8f0d8,0x16d),0x1008f0d8)}
    checks={0x1008f0ef:('and','eax, 0xffff0000'),0x1008f0f9:('add','eax, 0x8000'),0x1008f118:('test','eax, 0xf8000000'),
            0x1008f1d4:('shr','eax, 0x13'),0x1008f217:('shr','eax, 0xb'),0x1008f244:('ret','')}
    for address,expected in checks.items(): assert instructions[address][:2]==expected
    pseudocode=ROOT/'analysis/full-driver/decompiled/HPM1210GC.dll-14c-346efc7fba/pseudocode.c'
    text=pseudocode.read_text(); stripe=text.split('/* Address: 1008f245 Name:',1)[1].split('/* Address: 1008f4da',1)[0]
    assert 'FUN_1008eff6(0xff,*piVar2);' in stripe and 'FUN_1008eff6(2,*piVar2);' in stripe
    return {'reference_hashes':{**hashes,str(manifest.relative_to(ROOT)):digest(manifest),str(binary.relative_to(ROOT)):digest(binary),str(pseudocode.relative_to(ROOT)):digest(pseudocode)},
        'table_values_checked':339,'windows_flush_instruction_checks':{hex(k):instructions[k] for k in checks},
        'windows_stripe_marker_static':'FF 02 (SDNORM); no runtime equivalence claim',
        'license':'New Python arithmetic/template adaptation and tables: GPL-2.0-or-later, not clean-room',
        'archive_signature_verified':False,'independent_published_digest_verified':False,
        'vendor_dll_executed':False,'implemented_profile':'DL=D=0 P=1 MX=MY=ORDER=OPTIONS=0, explicit L0, normal stripe continuation'}


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
