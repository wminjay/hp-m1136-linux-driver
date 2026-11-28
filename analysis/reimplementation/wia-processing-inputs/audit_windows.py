"""Check current WIA artifacts, retaining the previous x64 unwind guarantee."""
from pathlib import Path
import hashlib
import importlib.util
import json
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location('previous_unwind_audit', HERE.parent/'windows-unwind/audit.py')
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


def main():
    records = []
    for arch in ('x86', 'x64'):
        directory = HERE/('windows-'+arch)
        build = json.loads((directory/'build-result.json').read_text())
        assert build['arch'] == arch and build['pe_executions'] == 0
        for name, pin in build['sources'].items():
            path = ROOT/name if name == 'test_wia_com_windows.c' else ROOT/'driver_reimplementation/native'/name
            assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
        for name, fact in build['artifacts'].items():
            data = (directory/name).read_bytes()
            old_data = (HERE.parent/('windows-unwind/com-'+arch)/name).read_bytes()
            pe, old = pefile.PE(data=data), pefile.PE(data=old_data)
            assert len(data) == fact['bytes'] and hashlib.sha256(data).hexdigest() == fact['sha256']
            assert pe.FILE_HEADER.Machine == (0x14c if arch == 'x86' else 0x8664)
            exports, old_exports = helpers.exports(pe), helpers.exports(old)
            assert {n: r['ordinal'] for n, r in exports.items()} == {n: r['ordinal'] for n, r in old_exports.items()}
            assert helpers.imports(pe) == helpers.imports(old) and helpers.resources(pe) == helpers.resources(old)
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
            assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
            if name.endswith('.exe'):
                assert data == old_data
            entries = getattr(pe, 'DIRECTORY_ENTRY_EXCEPTION', [])
            coverage = []
            if arch == 'x64':
                assert len(entries) == (140 if name.endswith('.dll') else 1)
                assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x20
                targets = {r['rva'] for r in exports.values()}
                if pe.OPTIONAL_HEADER.AddressOfEntryPoint:
                    targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
                for block in getattr(pe, 'DIRECTORY_ENTRY_BASERELOC', []):
                    for x in block.entries:
                        if x.type != 10:
                            continue
                        rva = pe.get_qword_at_rva(x.rva)-pe.OPTIONAL_HEADER.ImageBase
                        section = pe.get_section_by_rva(rva)
                        if section and section.Characteristics & 0x20000000:
                            targets.add(rva)
                starts = targets | {x.struct.BeginAddress for x in entries}
                pending, checked = sorted(targets), set()
                while pending:
                    target = pending.pop(0)
                    if target in checked:
                        continue
                    checked.add(target)
                    found = [x for x in entries if x.struct.BeginAddress <= target < x.struct.EndAddress]
                    if found:
                        assert len(found) == 1
                        coverage.append(dict(rva=target, classification='unwind-table'))
                    else:
                        instructions, tails = helpers.leaf_paths(pe, target, starts)
                        coverage.append(dict(rva=target, classification='leaf-or-tail', instructions=instructions))
                        starts.update(tails)
                        pending.extend(sorted(tails-checked))
                previous_end = 0
                for x in entries:
                    assert previous_end <= x.struct.BeginAddress < x.struct.EndAddress
                    assert x.unwindinfo.Version == 1 and x.unwindinfo.Flags == 0
                    assert x.struct.BeginAddress+x.unwindinfo.SizeOfProlog <= x.struct.EndAddress
                    code = pe.get_section_by_rva(x.struct.BeginAddress)
                    info = pe.get_section_by_rva(x.struct.UnwindData)
                    assert code and code.Characteristics & 0x20000000
                    assert info and info.Characteristics & 0x40000000 and not info.Characteristics & 0x80000000
                    previous_end = x.struct.EndAddress
            records.append(dict(arch=arch, name=name, bytes=len(data), sha256=fact['sha256'],
                                exports=exports, imports=helpers.imports(pe), resources=helpers.resources(pe),
                                unwind_entries=len(entries), coverage=coverage, client_byte_identical=name.endswith('.exe'),
                                tls=False, delay_imports=False, rwx=False, pe_executions=0))
    result = dict(result='four-WIA-PEs-and-x64-code-pointer-coverage-checked', artifacts=records,
                  x64_targets_checked=sum(len(r['coverage']) for r in records),
                  x64_unwind_entries=sum(r['unwind_entries'] for r in records),
                  pe_executions=0, driver_complete=False)
    (HERE/'windows-audit.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'artifacts'}))


if __name__ == '__main__':
    main()
