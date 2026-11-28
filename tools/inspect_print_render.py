#!/usr/bin/env python3
"""Record derived MX override and why new rendering is not vendor FED parity."""
import json
import capstone
import pefile
from inspect_print_wire import ROOT,HP,SD,digest


def inspect():
    pe=pefile.PE(str(SD));md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    ins={i.address:(i.mnemonic,i.op_str,i.bytes.hex()) for i in md.disasm(pe.get_data(0x17bd0,0xe5),0x10017bd0)}
    expected={0x10017c8d:('mov','byte ptr [esi + 0x58], 0x10'),0x10017c91:('mov','byte ptr [esi + 0x5a], 3'),0x10017c95:('mov','byte ptr [esi + 0x5b], 0x5c')}
    for a,v in expected.items():assert ins[a][:2]==v
    lj=(HP/'prnt/hpcups/LJZjStream.cpp').read_text();halftone=(HP/'prnt/hpcups/Halftoner.cpp').read_text()
    color=(HP/'prnt/hpcups/ColorMatcher.cpp').read_text()
    assert 'm_PM.eHT = FED;' in lj and 'm_PM.BlackFEDTable = HTBinary_open;' in lj and 'ulMapDJ600_CCM_K' in lj
    assert 'HPRand()' in halftone and 'fRasterEvenOrOdd' in halftone and '*diffusionErrorPtr++ = tone >> 1;' in halftone
    assert 'Interpolate(map, (BYTE)r, (BYTE)g,(BYTE)b' in color
    files=[SD,ROOT/'analysis/full-driver/decompiled/HPM1210SD.DLL-14c-54d1114392/pseudocode.c']+[HP/'prnt/hpcups'/n for n in ('LJZjStream.cpp','Halftoner.cpp','Halftoner.h','ColorMatcher.cpp')]
    return {'reference_hashes':{str(p.relative_to(ROOT)):digest(p) for p in files},'derived_constructor_instructions':{hex(k):ins[k] for k in expected},
      'important_addition':'ZjbigEncoder overrides base MX=0 to MX=16; existing fixed-template codecs are NOT full reproduction of that derived profile',
      'actual_final_device_parameters_verified':False,'adaptive_template_movement_implemented':False,
      'source_gray_polarity':'New API: 0 black / 255 white. HPLIP mapped ink-tone domain must not be confused with this input.',
      'new_render_methods':'Explicit threshold and Bayer4 policies, NOT HPLIP FED or Windows output equivalence',
      'new_c_reference':'Self-written inverse-geometry/formula oracle, NOT a vendor renderer or independent external implementation'}


if __name__=='__main__':print(json.dumps(inspect(),indent=2))
