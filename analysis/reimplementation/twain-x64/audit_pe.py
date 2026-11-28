"""Static audit of final artifacts; run with the project's pefile environment."""
from pathlib import Path
import hashlib
import json
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    records = []
    for arch in ('x86', 'x64'):
        suffix = '-final' if arch == 'x64' else ''
        for role, names in [('unbound', ('m1136_twain_partial.ds', 'test-twain-'+arch+'.exe')),
                            ('bound', ('m1136_twain_capture_partial.ds',))]:
            directory = HERE/(role+'-'+arch+suffix)
            result = json.loads((directory/'build-result.json').read_text())
            assert result['arch'] == arch and result['pe_executions'] == 0 and not result['driver_complete']
            assert all(c['returncode'] == 0 for c in result['commands'])
            for name, pin in result['sources'].items():
                current = ROOT/name if name == 'test_twain_windows.c' else ROOT/'driver_reimplementation/native'/name
                assert hashlib.sha256(current.read_bytes()).hexdigest() == pin, name
            for name in names:
                path = directory/name
                data = path.read_bytes()
                pe = pefile.PE(data=data)
                ds = name.endswith('.ds')
                assert pe.FILE_HEADER.Machine == (0x14c if arch == 'x86' else 0x8664)
                assert pe.OPTIONAL_HEADER.Magic == (0x10b if arch == 'x86' else 0x20b)
                assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
                if arch == 'x64':
                    assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x20
                assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
                assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size
                assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
                imports = {i.dll.decode(): sorted(s.name.decode() for s in i.imports) for i in pe.DIRECTORY_ENTRY_IMPORT}
                assert set(imports) <= ({'KERNEL32.dll', 'USER32.dll', 'SETUPAPI.dll'} if ds else {'KERNEL32.dll'})
                assert all('@' not in n for v in imports.values() for n in v)
                assert sum(map(len, imports.values())) == (29 if role == 'bound' else 5 if ds else 9)
                exports = []
                entry_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint
                if ds:
                    assert entry_rva == 0
                    exports = [dict(name=s.name.decode(), ordinal=s.ordinal, rva=s.address)
                               for s in pe.DIRECTORY_ENTRY_EXPORT.symbols]
                    assert len(exports) == 1 and exports[0]['name'] == 'DS_Entry' and exports[0]['ordinal'] == 1
                    entry_rva = exports[0]['rva']
                unwind = getattr(pe, 'DIRECTORY_ENTRY_EXCEPTION', [])
                if arch == 'x64':
                    assert unwind and any(x.struct.BeginAddress <= entry_rva < x.struct.EndAddress for x in unwind)
                    previous_end = 0
                    for x in unwind:
                        assert previous_end <= x.struct.BeginAddress < x.struct.EndAddress
                        assert x.unwindinfo.Version == 1 and x.unwindinfo.Flags == 0
                        code = pe.get_section_by_rva(x.struct.BeginAddress)
                        info = pe.get_section_by_rva(x.struct.UnwindData)
                        assert code and code.Characteristics & 0x20000000
                        assert info and info.Characteristics & 0x40000000 and not info.Characteristics & 0x80000000
                        previous_end = x.struct.EndAddress
                else:
                    old = HERE/('baseline-'+role+'-x86')/name
                    assert old.read_bytes() == data
                fact = result if ds else result['client']
                assert len(data) == fact['bytes'] and hashlib.sha256(data).hexdigest() == fact['sha256']
                records.append(dict(path=str(path.relative_to(ROOT)), arch=arch, role=role,
                                    bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), imports=imports,
                                    exports=exports, entry_rva=entry_rva, unwind_entries=len(unwind),
                                    entry_unwind_covered=arch == 'x64', tls=False, delay_imports=False,
                                    rwx=False, pe_executions=0))
    for x in records[:3]:
        other = next(r for r in records[3:] if r['role'] == x['role'] and bool(r['exports']) == bool(x['exports']))
        assert x['imports'] == other['imports']
    (HERE/'pe-audit-final.json').write_text(json.dumps(records, indent=2)+'\n')
    print(json.dumps(dict(result='six-final-PEs-statically-checked', x86_baseline_byte_identical=3,
                          x64_unwind_entries=[r['unwind_entries'] for r in records[3:]], pe_executions=0)))


if __name__ == '__main__':
    main()
