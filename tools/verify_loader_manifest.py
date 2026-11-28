#!/usr/bin/env python3
"""Static MOV/PUSH provenance checks; no machine-code execution or DLL loading.

Checks every GetProcAddress module argument, loader handle store, counter ADD,
and the report-bit patterns against decoded PE instructions. It does not prove
all control dependencies, Windows API behavior, or whole-function equivalence.
"""
from pathlib import Path
import hashlib
import json

import capstone as cs
from capstone.x86_const import X86_OP_IMM, X86_OP_MEM, X86_OP_REG
import pefile

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT/'analysis/full-driver/recovery-20261104'


def absolute(operand):
    if operand.type==X86_OP_MEM and not operand.mem.base and not operand.mem.index:
        return operand.mem.disp & 0xffffffff
    return None


def main():
    path = ROOT/'extracted/support/Ltwvc15u.dll'
    manifest_path = ROOT/'driver_reimplementation/data/loader_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest['source_sha256']
    evidence = json.loads((REC/'loader-bindings.json').read_text())
    assert hashlib.sha256((REC/'loader-bindings.json').read_bytes()).hexdigest()==manifest['binding_evidence_sha256']
    pe = pefile.PE(str(path)); base = pe.OPTIONAL_HEADER.ImageBase
    decoder = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_32); decoder.detail = True
    instructions = list(decoder.disasm(pe.get_data(0x10074db0-base,31848),0x10074db0))
    assert sum(i.size for i in instructions)==31848
    calls = {int(s['load_call_address'],16):s for s in manifest['libraries']}
    handles = {}
    for n, instruction in enumerate(instructions):
        if instruction.address not in calls:
            continue
        spec = calls[instruction.address]
        for following in instructions[n+1:n+6]:
            operands = following.operands
            if (following.mnemonic=='mov' and len(operands)==2 and absolute(operands[0]) is not None
                and operands[1].type==X86_OP_REG and following.reg_name(operands[1].reg)=='eax'):
                handles[spec['handle_slot']] = absolute(operands[0]); break
        else:
            raise AssertionError('No handle store after load')
        counter = int(spec['counter_address'],16)
        adds = [(k,i) for k,i in enumerate(instructions[:n])
                if i.mnemonic=='add' and absolute(i.operands[0])==counter]
        assert len(adds)==1 and adds[0][0]>=n-20
        add_index, addition = adds[0]
        assert addition.operands[0].size==4
        operand = addition.operands[1]
        if operand.type==X86_OP_IMM:
            assert operand.imm==1
        else:
            assert operand.type==X86_OP_REG
            writers = [i for i in instructions[:add_index] if operand.reg in i.regs_access()[1]]
            last = writers[-1]
            assert last.mnemonic=='mov' and last.operands[1].type==X86_OP_IMM and last.operands[1].imm==1
    assert len(handles)==38
    symbol_calls = {int(s['call_address'],16):s for s in evidence['symbols']}
    manifest_bindings = {b['slot']:b for s in manifest['libraries'] for b in s['bindings']}
    registers = {}; last_push = None; checked = []; cross = []
    owner = None
    for instruction in instructions:
        operands = instruction.operands
        def origin(op):
            address = absolute(op)
            if address is not None:
                return address
            if op.type==X86_OP_REG:
                return registers.get(instruction.reg_name(op.reg))
            return None
        if instruction.mnemonic=='mov' and operands[0].type==X86_OP_REG:
            registers[instruction.reg_name(operands[0].reg)] = origin(operands[1])
        elif instruction.mnemonic=='push':
            last_push = origin(operands[0])
        elif instruction.mnemonic=='call':
            address = instruction.address
            if address in symbol_calls:
                symbol = symbol_calls[address]
                binding = manifest_bindings[symbol['decompiled_destination']]
                expected = handles[binding['source_handle']]
                assert last_push==expected, f'Module argument mismatch at {address:x}: {last_push} != {expected}'
                assert binding['export']==(symbol['ordinal'] if symbol['ordinal'] is not None else symbol['name'])
                checked.append(address)
                if binding['source_handle']!=owner['handle_slot']:
                    cross.append({'call':hex(address),'slot':binding['slot'],'source_handle':binding['source_handle']})
            for reg in ('eax','ecx','edx'):
                registers.pop(reg,None)
            if address in calls:
                owner = calls[address]
                registers['eax'] = handles[owner['handle_slot']]
            last_push = None
        elif instruction.mnemonic=='jmp':
            registers.clear()
        # Conditional jumps preserve register provenance on the fall-through
        # path. This checker does not infer whether that path is reachable.
    assert len(checked)==1603
    report_ins = list(decoder.disasm(pe.get_data(0x1007f770-base,0x1d1),0x1007f770))
    report_bits = {}
    for n, instruction in enumerate(report_ins):
        if instruction.mnemonic!='cmp' or absolute(instruction.operands[0]) is None:
            continue
        for following in report_ins[n+1:]:
            ops = following.operands
            if (following.mnemonic in ('or','mov') and len(ops)==2 and ops[0].type==X86_OP_REG
                and following.reg_name(ops[0].reg)=='eax' and ops[1].type==X86_OP_IMM):
                report_bits[absolute(instruction.operands[0])] = ops[1].imm & 0xffffffff
                break
        else:
            raise AssertionError('No report-bit update after handle check')
    for spec in manifest['libraries']:
        assert report_bits.get(handles[spec['handle_slot']],0)==spec['reported_mask']
    extra = {a:b for a,b in report_bits.items() if a not in handles.values()}
    assert extra=={0x1020b030:0x20000}
    result = {'passed':True,'scope':'Static instruction patterns and argument provenance, not execution equivalence',
              'handle_stores_checked':38,'counter_adds_checked':38,'module_arguments_checked':len(checked),
              'report_masks_checked':38,'cross_module_lookups':cross,
              'report_only_address':'0x1020b030','report_only_mask':0x20000,
              'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
              'primary_secondary_control_dependencies':'manually transcribed; not automatically proven by this checker'}
    out = ROOT/'analysis/reimplementation/loader-manifest-verification.json'
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
