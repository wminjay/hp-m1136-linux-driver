"""Static x64 unwind/leaf coverage audit; does not execute PE instructions."""
from pathlib import Path
import hashlib
import json
import subprocess
import capstone
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MD = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
MD.detail = True


def sha(data):
    return hashlib.sha256(data).hexdigest()


def imports(pe):
    return {x.dll.decode(): sorted(s.name.decode() for s in x.imports) for x in pe.DIRECTORY_ENTRY_IMPORT}


def exports(pe):
    return {s.name.decode(): dict(ordinal=s.ordinal, rva=s.address)
            for s in getattr(pe, 'DIRECTORY_ENTRY_EXPORT', type('Empty', (), {'symbols': []})()).symbols}


def resources(pe):
    rows = []
    def visit(directory, path):
        for item in directory.entries:
            key = str(item.name) if item.name is not None else item.id
            keys = path+[key]
            if hasattr(item, 'directory'):
                visit(item.directory, keys)
            else:
                info = item.data.struct
                data = pe.get_data(info.OffsetToData, info.Size)
                assert len(data) == info.Size
                rows.append(dict(path=keys, codepage=info.CodePage, bytes=len(data), sha256=sha(data)))
    if hasattr(pe, 'DIRECTORY_ENTRY_RESOURCE'):
        visit(pe.DIRECTORY_ENTRY_RESOURCE, [])
    return rows


def is_volatile(name):
    if name in ('rax', 'eax', 'ax', 'al', 'ah', 'rcx', 'ecx', 'cx', 'cl', 'ch',
                'rdx', 'edx', 'dx', 'dl', 'dh', 'eflags', 'rflags', 'rip', 'eip'):
        return True
    return name in {f'r{i}{suffix}' for i in range(8, 12) for suffix in ('', 'd', 'w', 'b')}


def leaf_paths(pe, rva, starts):
    """Conservative bounded CFG check for table-free code pointer targets.

    Every decoded path must preserve RSP and all nonvolatile registers, with
    no CALL. RET and tail JMP terminate a path. This checks the leaf exception
    to table coverage; it does not emulate Windows RtlVirtualUnwind.
    """
    end = min([x for x in starts if x > rva] + [rva+512])
    pending = [rva]
    seen = set()
    instructions = []
    tails = set()
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        assert rva <= pc < end, (hex(rva), hex(pc), hex(end))
        seen.add(pc)
        assert len(seen) <= 128
        decoded = list(MD.disasm(pe.get_data(pc, min(15, end-pc)), pc, count=1))
        assert len(decoded) == 1
        ins = decoded[0]
        instructions.append(dict(rva=pc, bytes=ins.bytes.hex(), mnemonic=ins.mnemonic, operands=ins.op_str))
        if ins.mnemonic == 'ret':
            assert not ins.operands
            continue
        assert not ins.group(capstone.CS_GRP_CALL), (hex(rva), ins.mnemonic)
        _, writes = ins.regs_access()
        assert all(is_volatile(ins.reg_name(r)) for r in writes), (hex(rva), ins.mnemonic, [ins.reg_name(r) for r in writes])
        if ins.group(capstone.CS_GRP_JUMP):
            operand = ins.operands[0]
            if operand.type == capstone.x86.X86_OP_IMM:
                target = operand.imm
                if rva <= target < end:
                    pending.append(target)
                else:
                    section = pe.get_section_by_rva(target)
                    assert section and section.Characteristics & 0x20000000
                    tails.add(target)
            else:
                assert ins.mnemonic == 'jmp'
            if ins.mnemonic == 'jmp':
                continue
        assert ins.mnemonic not in ('int', 'int3', 'ud2', 'syscall')
        pending.append(pc+ins.size)
    return sorted(instructions, key=lambda x: x['rva']), tails


def main():
    records = []
    sources = {}
    for role in ('com', 'properties', 'port'):
        for arch in ('x86', 'x64'):
            directory = HERE/(role+'-'+arch)
            build = json.loads((directory/'build-result.json').read_text())
            assert build['arch'] == arch and build['pe_executions'] == 0
            for name, pin in build['sources'].items():
                path = ROOT/name if name.startswith('test_') else ROOT/'driver_reimplementation/native'/name
                assert sha(path.read_bytes()) == pin, name
                sources[str(path.relative_to(ROOT))] = pin
            assert all(c['wait'] == 0 for c in build['commands'])
            for name, pin in sorted(build['artifacts'].items()):
                data = (directory/name).read_bytes()
                old_data = (HERE/('baseline-'+role+'-'+arch)/name).read_bytes()
                pe = pefile.PE(data=data)
                old = pefile.PE(data=old_data)
                assert sha(data) == pin['sha256'] and len(data) == pin['bytes']
                assert pe.FILE_HEADER.Machine == (0x14c if arch == 'x86' else 0x8664)
                assert imports(pe) == imports(old) and exports(pe) == exports(old)
                assert pe.OPTIONAL_HEADER.AddressOfEntryPoint == old.OPTIONAL_HEADER.AddressOfEntryPoint
                assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
                assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
                assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
                # Section RVAs may move when xdata is added. Compare each
                # resource payload/identity rather than directory RVA bytes.
                assert resources(pe) == resources(old)
                entries = getattr(pe, 'DIRECTORY_ENTRY_EXCEPTION', [])
                assert not getattr(old, 'DIRECTORY_ENTRY_EXCEPTION', [])
                targets = {x['rva'] for x in exports(pe).values()}
                if pe.OPTIONAL_HEADER.AddressOfEntryPoint:
                    targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
                code_pointers = set()
                coverage = []
                if arch == 'x64':
                    assert entries and pe.OPTIONAL_HEADER.DllCharacteristics & 0x20
                    previous_end = 0
                    for x in entries:
                        start, end = x.struct.BeginAddress, x.struct.EndAddress
                        assert previous_end <= start < end
                        assert x.unwindinfo.Version == 1 and x.unwindinfo.Flags == 0
                        assert start+x.unwindinfo.SizeOfProlog <= end
                        code, info = pe.get_section_by_rva(start), pe.get_section_by_rva(x.struct.UnwindData)
                        assert code and code.Characteristics & 0x20000000
                        assert info and info.Characteristics & 0x40000000 and not info.Characteristics & 0x80000000
                        previous_end = end
                    for block in getattr(pe, 'DIRECTORY_ENTRY_BASERELOC', []):
                        for x in block.entries:
                            if x.type != 10:
                                continue
                            rva = pe.get_qword_at_rva(x.rva)-pe.OPTIONAL_HEADER.ImageBase
                            section = pe.get_section_by_rva(rva)
                            if section and section.Characteristics & 0x20000000:
                                code_pointers.add(rva)
                    targets.update(code_pointers)
                    starts = targets | {x.struct.BeginAddress for x in entries}
                    pending_targets = sorted(targets)
                    checked_targets = set()
                    while pending_targets:
                        target = pending_targets.pop(0)
                        if target in checked_targets:
                            continue
                        checked_targets.add(target)
                        found = [x for x in entries if x.struct.BeginAddress <= target < x.struct.EndAddress]
                        if found:
                            assert len(found) == 1
                            coverage.append(dict(rva=target, classification='unwind-table', function_start=found[0].struct.BeginAddress))
                        else:
                            instructions, tails = leaf_paths(pe, target, starts)
                            coverage.append(dict(rva=target, classification='leaf-or-tail', instructions=instructions,
                                                 direct_tail_targets=sorted(tails)))
                            starts.update(tails)
                            pending_targets.extend(sorted(tails-checked_targets))
                    command = ['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readobj', '--unwind', str(directory/name)]
                    result = subprocess.run(command, capture_output=True)
                    assert result.returncode == 0 and not result.stderr
                    (directory/(name+'.unwind.txt')).write_bytes(result.stdout)
                else:
                    assert data == old_data
                records.append(dict(role=role, arch=arch, name=name, path=str((directory/name).relative_to(ROOT)),
                                    bytes=len(data), sha256=sha(data), old_bytes=len(old_data), old_sha256=sha(old_data),
                                    imports=imports(pe), exports=exports(pe), resources=resources(pe), entry_rva=pe.OPTIONAL_HEADER.AddressOfEntryPoint,
                                    unwind_entries=len(entries), relocated_code_pointer_targets=len(code_pointers), coverage=coverage,
                                    x86_byte_identical=arch == 'x86', tls=False, delay_imports=False, rwx=False, pe_executions=0))
    summary = dict(result='twelve-PEs-and-x64-code-pointer-unwind-coverage-checked', artifacts=records,
                   x86_unchanged=sum(r['arch'] == 'x86' for r in records),
                   x64_unwind_entries=sum(r['unwind_entries'] for r in records if r['arch'] == 'x64'),
                   x64_targets_checked=sum(len(r['coverage']) for r in records),
                   table_covered_targets=sum(t['classification'] == 'unwind-table' for r in records for t in r['coverage']),
                   leaf_targets=sum(t['classification'] == 'leaf-or-tail' for r in records for t in r['coverage']),
                   product_source_pins=sources, pe_executions=0, driver_complete=False)
    (HERE/'audit-result.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('artifacts', 'product_source_pins')}))


if __name__ == '__main__':
    main()
