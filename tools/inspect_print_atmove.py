#!/usr/bin/env python3
"""Static marker evidence and public-reference MX=16 lab configuration."""
import json
import capstone
import pefile
from inspect_print_wire import ROOT,HP,GC,digest
from inspect_print_job import reference_cpp as previous_cpp


def repaired_source():
    original=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig/jbig.c'
    patched=ROOT/'analysis/reimplementation/print-atmove/reference-patched/jbig.c'
    text=original.read_text()
    edits={
      '      if (i > 1 || !reset) line_h3 = (long)*(hp - hbpl - hbpl) << 8;':
      '      /* Local research fix: stripe 1 with L0=1 has no global y-2 row. */\n      if (i > 1 || (!reset && y > 1)) line_h3 = (long)*(hp - hbpl - hbpl) << 8;',
      '\t  if (i > 1 || !reset)\n\t    line_h3 |= *(hp - hbpl - hbpl + 1);':
      '\t  if (i > 1 || (!reset && y > 1))\n\t    line_h3 |= *(hp - hbpl - hbpl + 1);'}
    for a,b in edits.items():
        assert text.count(a)==1;text=text.replace(a,b)
    notice='/* Local research copy, modified 2026-11-09: two D=0 y-2 row reads guarded\n * against the L0=1 / second global row underflow. Not an upstream release.\n * Original downloaded source is preserved separately; GPL notice follows. */\n'
    assert patched.read_text()==notice+text
    return patched,{'original':str(original.relative_to(ROOT)),'original_sha256':digest(original),
      'patched':str(patched.relative_to(ROOT)),'patched_sha256':digest(patched),'two_exact_guards_and_notice_only':True,
      'issue':'L0=1 second global row must not load y-2; unmodified source retained',
      'no_input_buffer_padding_or_pixel_modification':True}


def inspect():
    pe=pefile.PE(str(GC));md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    ins={i.address:(i.mnemonic,i.op_str,i.bytes.hex()) for i in md.disasm(pe.get_data(0x8f245,0x295),0x1008f245)}
    checks={0x1008f342:('test','word ptr [esi + 0x14], 0x100'),0x1008f35e:('call','0x1008fa10'),0x1008f444:('push','6'),0x1008f498:('push','6')}
    for a,v in checks.items():assert ins[a][:2]==v
    src=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig/jbig.c';text=src.read_text()
    assert 'c_all > 2048' in text and 'j >= s->mx && j < hx-2' in text and 'new_tx_line = i;' in text
    assert 'jbg_buf_prefix(new_jbg_buf, &s->sde[stripe][layer][plane]);' in text
    patched,repair=repaired_source()
    return {'reference_repair':repair,'reference_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (GC,src,patched,ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig/jbig.h',ROOT/'analysis/full-driver/decompiled/HPM1210GC.dll-14c-346efc7fba/pseudocode.c')},
      'windows_marker_instruction_checks':{hex(k):ins[k] for k in checks},'new_policy':'JBIG-KIT immediate within-stripe adaptation, MX16, two-line TP, D0 P1',
      'windows_heuristics_or_deferred_policy_equivalence':False,'deferred_atmove_implemented':False,
      'warning':'Same BIH fields/marker opcode do not prove same Windows selection schedule or complete driver compatibility'}


def reference_cpp():
    text=previous_cpp()
    replacements={
      '||mode>1)': '||mode>2)',
      'jbg_enc_options(&state,mode?3:0,mode?0x5c:0,l,0,0);':'jbg_enc_options(&state,mode?3:0,mode?0x5c:0,l,mode==2?16:0,0);',
      '||raw[16]||raw[17]':'||raw[16]!=(mode==2?16:0)||raw[17]'}
    for old,new in replacements.items():
        assert text.count(old)==1,old;text=text.replace(old,new)
    return text


if __name__=='__main__':print(json.dumps(inspect(),indent=2))
