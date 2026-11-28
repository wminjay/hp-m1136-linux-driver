"""Static PE qualification of synthetic fixtures, never a Windows execution."""
import hashlib
import json
from pathlib import Path
import pefile

HERE = Path(__file__).resolve().parent
ALLOWED = {'KERNEL32.dll', 'USER32.dll', 'GDI32.dll', 'COMCTL32.dll'}
FORBIDDEN = {'DeviceIoControl', 'CancelIo', 'GetOverlappedResult', 'CreateThread',
    'LoadLibraryW', 'WinExec', 'CreateProcessW', 'CreateProcessA'}


def main():
    rows = []
    for arch, machine in (('x86', 0x14c), ('x64', 0x8664)):
        work = HERE/('build-02-'+arch)
        build = json.loads((work/'build-result.json').read_text())
        assert build['pe_executions'] == 0 and build['production_units'] == 36
        assert len(build['commands']) == 45
        for c in build['commands']:
            assert c['returncode'] == 0
            assert not (work/(c['label']+'.stderr')).read_bytes()
        for name, pin in build['artifacts'].items():
            p = work/name
            b = p.read_bytes()
            assert len(b) == pin['bytes'] and hashlib.sha256(b).hexdigest() == pin['sha256']
            pe = pefile.PE(data=b)
            assert pe.FILE_HEADER.Machine == machine
            assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
            assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[5].Size > 0
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size  # TLS
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size  # delay imports
            imports = {d.dll.decode(): [s.name.decode() for s in d.imports]
                       for d in pe.DIRECTORY_ENTRY_IMPORT}
            assert set(imports) <= ALLOWED
            assert all(not FORBIDDEN.intersection(symbols) for symbols in imports.values())
            dll = name.endswith('.ds')
            assert bool(pe.FILE_HEADER.Characteristics & 0x2000) == dll
            exports = {s.name.decode(): s.ordinal for s in
                       getattr(getattr(pe, 'DIRECTORY_ENTRY_EXPORT', None), 'symbols', [])}
            assert exports == ({'DS_Entry': 1, 'LabConfigure': 2, 'LabObserve': 3} if dll else {})
            assert bool(pe.OPTIONAL_HEADER.AddressOfEntryPoint) != dll
            if dll:
                assert set(imports) == ALLOWED
                assert 'CreateThread' not in imports['KERNEL32.dll']
            else:
                assert {'LoadLibraryExW', 'ProcessIdToSessionId'} <= set(imports['KERNEL32.dll'])
                assert {'GetPixel', 'CreateCompatibleBitmap'} <= set(imports['GDI32.dll'])
            if arch == 'x64':
                assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x20
                assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[3].Size > 0
            rows.append(dict(arch=arch, name=name, **pin, imports=imports, exports=exports,
                             ASLR=True, NX=True, PE_executions=0))
    result = dict(result='PASS-static-only', artifacts=rows, PE_executions=0,
                  physical_transport=False, native_GUI_verified=False)
    (HERE/'static-audit.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(result=result['result'], artifacts=len(rows), PE_executions=0)))


if __name__ == '__main__':
    main()
