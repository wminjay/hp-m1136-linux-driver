"""Inspect current PE artifacts and the preserved private-ABI boundary; do not run."""
from pathlib import Path
import hashlib
import json
import pefile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent


def audit(work, label):
    result = json.loads((work/'build-result.json').read_text())
    assert all(row['wait'] == 0 for row in result['commands'])
    assert result['IPC_layout_ABI'] == 2 and result['status_context_replay']
    assert result['pe_executions'] == 0 and not result['driver_complete']
    for name, pin in result['sources'].items():
        assert hashlib.sha256((work/name).read_bytes()).hexdigest() == pin
        path = ROOT/name if (ROOT/name).exists() else ROOT/'driver_reimplementation/native'/name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
    records = {}
    for name, pin in result['artifacts'].items():
        raw = (work/name).read_bytes()
        assert pin == dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        pe = pefile.PE(data=raw)
        x86 = label.endswith('-x86')
        assert pe.FILE_HEADER.Machine == (0x14c if x86 else 0x8664)
        assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
        assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
        imports = {d.dll.decode(): [i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
        if name.endswith('.dll'):
            assert set(imports) == {'KERNEL32.dll','ADVAPI32.dll','MSVCRT.dll'}
            exports = {e.name.decode(): e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}
            if label.startswith('ipc-'):
                old = ROOT/'analysis/reimplementation/windows-lab/builds'/('language_monitor_ipc-'+result['arch'])/'m1136_language_monitor_ipc_partial.dll'
                baseline = pefile.PE(old)
                previous = {e.name.decode(): e.ordinal for e in baseline.DIRECTORY_ENTRY_EXPORT.symbols}
                assert len(previous) == 54 and len(exports) == 55
                assert all(exports.get(key) == value for key,value in previous.items())
                assert exports['M1136LMIpcContext'] == 55
                assert name == 'm1136_language_monitor_ipc_v2_partial.dll'
            else:
                assert exports == {'InitializeMonitorEx':1,'InitializePrintMonitor':2,'M1136LMFactorySnapshot':3}
        else:
            assert set(imports) == {'KERNEL32.dll'}
            if label.startswith('ipc-'):
                assert 'm1136_language_monitor_ipc_v2_partial.dll'.encode('utf-16le') in raw
                assert {'CreateFileA','ReadFile','SetNamedPipeHandleState','GetOverlappedResult','CancelIo'} <= set(imports['KERNEL32.dll'])
            exports = {}
        unwind = getattr(pe, 'DIRECTORY_ENTRY_EXCEPTION', [])
        if not x86:
            assert unwind and all(row.unwindinfo.Version == 1 for row in unwind)
            if exports:
                ranges = [(row.struct.BeginAddress,row.struct.EndAddress) for row in unwind]
                for row in pe.DIRECTORY_ENTRY_EXPORT.symbols:
                    # The new function owns buffers/locks and is not a leaf.
                    if row.name == b'M1136LMIpcContext':
                        assert any(a <= row.address < b for a,b in ranges)
        records[name] = dict(**pin,imports=imports,exports=exports,unwind_records=len(unwind))
    return dict(result='PASS-PE-structure-and-private-ABI-version-only',artifacts=records,
                original_spooler_entry_names_unchanged=label.startswith('factory-'),
                Windows_executions=0,driver_complete=False)


if __name__=='__main__':
    results = {}
    for work in sorted((HERE/'builds-final').iterdir()):
        if work.is_dir():
            results[work.name] = audit(work,work.name)
    (HERE/'pe-audits.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps({key:value['result'] for key,value in results.items()}))
