"""Extract unloading interface facts and compare every clear/call with x86 PE.

Reads the acquired DLL as data; never loads or executes it. The resulting
selector/slot table contains interface facts, not vendor function bodies.
"""
import datetime
import hashlib
import json
from pathlib import Path
import re

import capstone
from capstone.x86 import X86_OP_MEM,X86_OP_REG,X86_OP_IMM,X86_REG_ESI,X86_REG_EDI,X86_REG_EAX
import pefile

ROOT=Path(__file__).resolve().parents[1]
START=0x1007ca20
SIZE=0x2d50


def parse(source,loaded):
    a=source.index('void __cdecl LBase::UnloadLibraries(');b=source.index('\n/* Address:',a);source=source[a:b]
    blocks=[]
    for match in re.finditer(r'\bif\s*\(',source):
        p=source.index('(',match.start());depth=1;q=p+1
        while depth:depth+=(source[q]=='(')-(source[q]==')');q+=1
        t=q
        while source[t].isspace():t+=1
        assert source[t]=='{'
        depth=1;end=t+1
        while depth:depth+=(source[end]=='{')-(source[end]=='}');end+=1
        blocks.append(dict(start=match.start(),body=t,end=end,condition=source[p+1:q-1]))
    by_handle={row['handle_slot']:row for row in loaded['libraries']};rows=[]
    for match in re.finditer(r'FreeLibrary\((\w+)\);',source):
        block=max((v for v in blocks if v['body']<match.start()<v['end']),key=lambda v:v['body'])
        parents=[v for v in blocks if v['body']<block['start']<v['end']]+[block]
        masks={int(k):int(v,0) for parent in parents for k,v in re.findall(r'param_(1|2)\s*&\s*(0x[0-9a-f]+|[0-9]+)',parent['condition'])}
        counter=re.findall(r'(DAT_[0-9a-f]+)\s*=\s*\1\s*\+\s*-1',block['condition']);assert len(counter)==1
        body=source[block['body']+1:block['end']-1]
        clears=re.findall(r'\b(pL_\w+)\s*=\s*[^;]*?0x0\s*;',body)
        handle=match.group(1);old=by_handle[handle]
        assert (masks[1],masks.get(2,0),int(counter[0][4:],16))==(old['primary_mask'],old['secondary_mask'],int(old['counter_address'],16))
        assert len(clears)==len(set(clears)) and set(clears)<=set(b['slot'] for b in old['bindings'])
        rows.append(dict(handle_slot=handle,primary_mask=masks[1],secondary_mask=masks.get(2,0),
            counter_address=old['counter_address'],clear_slots=clears,
            retained_slots=[b['slot'] for b in old['bindings'] if b['slot'] not in clears]))
    assert len(rows)==38 and [r['handle_slot'] for r in rows]==[r['handle_slot'] for r in loaded['libraries']]
    return rows


def main():
    dll=ROOT/'extracted/support/Ltwvc15u.dll'
    loaded=json.loads((ROOT/'driver_reimplementation/data/loader_manifest.json').read_bytes())
    digest=hashlib.sha256(dll.read_bytes()).hexdigest();assert digest==loaded['source_sha256']
    source=ROOT/'analysis/full-driver/decompiled/Ltwvc15u.dll-14c-8a58f8418e/pseudocode.c'
    rows=parse(source.read_text(),loaded);pe=pefile.PE(str(dll));base=pe.OPTIONAL_HEADER.ImageBase
    md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32);md.detail=True
    instructions=list(md.disasm(pe.get_data(START-base,SIZE),START));assert sum(i.size for i in instructions)==SIZE
    exports={}
    for entry in pe.DIRECTORY_ENTRY_EXPORT.symbols:
        if entry.name:
            match=re.match(r'^\?([^@]+)@',entry.name.decode('ascii'))
            if match:exports[match.group(1)]=base+entry.address
    imported=[i.address for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports if d.dll.upper()==b'KERNEL32.DLL' and i.name==b'FreeLibrary']
    assert imported==[0x100a70e4]
    assert [(i.mnemonic,i.op_str) for i in instructions if i.operands and i.operands[0].type==X86_OP_REG and
        i.operands[0].reg==X86_REG_ESI and i.mnemonic not in ('push','pop')]==[('xor','esi, esi')]
    assert any(i.mnemonic=='mov' and i.op_str=='ebp, dword ptr [0x100a70e4]' for i in instructions)
    calls=[n for n,i in enumerate(instructions) if i.mnemonic=='call'];assert len(calls)==38
    subtractions=[i for i in instructions if i.mnemonic=='sub' and i.operands[0].type==X86_OP_MEM]
    assert [i.operands[0].mem.disp for i in subtractions]==[int(row['counter_address'],16) for row in rows]
    previous=-1;checked=0
    for index,(row,n) in enumerate(zip(rows,calls)):
        call=instructions[n];assert call.op_str=='ebp'
        push=max(k for k in range(previous+1,n) if instructions[k].mnemonic=='push')
        last=max(k for k in range(previous+1,push) if X86_REG_EAX in instructions[k].regs_access()[1])
        argument=instructions[last]
        assert (instructions[push].op_str=='eax' and argument.mnemonic=='mov' and
                argument.operands[1].type==X86_OP_MEM and argument.operands[1].mem.disp==exports[row['handle_slot']])
        decrement=subtractions[index]
        rhs=decrement.operands[1]
        assert (rhs.type==X86_OP_IMM and rhs.imm==1) or (index<3 and rhs.type==X86_OP_REG and rhs.reg==X86_REG_EDI)
        assert decrement.address<call.address
        clear=[i.operands[0].mem.disp for i in instructions[previous+1:n] if i.mnemonic=='mov' and
            len(i.operands)==2 and i.operands[0].type==X86_OP_MEM and not i.operands[0].mem.base and not i.operands[0].mem.index and
            i.operands[1].type==X86_OP_REG and i.operands[1].reg==X86_REG_ESI and
            i.operands[0].mem.disp in {exports[name] for name in row['clear_slots']}]
        assert clear==[exports[name] for name in row['clear_slots']],row['handle_slot']
        after=instructions[n+1]
        assert (after.mnemonic=='mov' and after.operands[0].type==X86_OP_MEM and
            after.operands[0].mem.disp==exports[row['handle_slot']] and after.operands[1].type==X86_OP_REG and after.operands[1].reg==X86_REG_ESI)
        row['free_call_address']=hex(call.address);row['handle_clear_address']=hex(after.address)
        checked+=len(clear);previous=n
    assert checked==1595 and sum(len(row['retained_slots']) for row in rows)==8
    # No unaccounted zero stores: 1595 function slots and 38 module handles.
    zero_stores=[i for i in instructions if i.mnemonic=='mov' and len(i.operands)==2 and
        i.operands[0].type==X86_OP_MEM and not i.operands[0].mem.base and not i.operands[0].mem.index and
        i.operands[1].type==X86_OP_REG and i.operands[1].reg==X86_REG_ESI]
    assert len(zero_stores)==1595+38
    manifest=dict(schema=1,source_sha256=digest,entry=hex(START),profile='x86-normal-return-unload',libraries=rows)
    target=ROOT/'driver_reimplementation/data/loader_unload_manifest.json';target.write_text(json.dumps(manifest,indent=2)+'\n')
    work=ROOT/'analysis/reimplementation/loader-unload'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
    work.mkdir(mode=0o700,parents=True,exist_ok=False)
    (work/'manifest.json').write_bytes(target.read_bytes())
    (work/'disassembly.tsv').write_text('\n'.join('%08x\t%s\t%s'%(i.address,i.mnemonic,i.op_str) for i in instructions)+'\n')
    report=dict(source_sha256=digest,instruction_bytes=SIZE,instructions=len(instructions),free_library_calls=38,
        matched_counter_decrements=38,matched_function_clears=1595,matched_handle_clears=38,matched_free_arguments=38,retained_symbol_slots=8,
        selector_conditions='decompiler branches matched prior PE-reviewed loader selectors; not full control-flow equivalence',
        dll_executed=False,pi_contacted=False,manifest_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    (work/'verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(evidence=str(work),**report),indent=2))


if __name__=='__main__':main()
