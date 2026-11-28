"""Audit structure/imports of the ten cross-built candidates without executing."""
from pathlib import Path
import hashlib,json,pefile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    results={}
    for row in json.loads((HERE/'build-release-results.json').read_text()):
        assert row['wait']==0 and not row['stderr'];label=row['label'];work=HERE/'builds-release'/label
        built=json.loads((work/'build-result.json').read_text());assert all(c['wait']==0 for c in built['commands'])
        for name,sha in built['sources'].items():
            current=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name
            assert hashlib.sha256(current.read_bytes()).hexdigest()==sha==hashlib.sha256((work/name).read_bytes()).hexdigest()
        records={}
        for name,expected in built['artifacts'].items():
            raw=(work/name).read_bytes();assert pin(raw)==expected;pe=pefile.PE(data=raw)
            x86=label.endswith('-x86');assert pe.FILE_HEADER.Machine==(0x14c if x86 else 0x8664)
            assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports={d.dll.decode():[i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
            exports={e.name.decode():e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols} if hasattr(pe,'DIRECTORY_ENTRY_EXPORT') else {}
            if label.startswith('factory-') and name.endswith('.dll'):
                assert set(imports)=={'KERNEL32.dll','ADVAPI32.dll','MSVCRT.dll','USERENV.dll','WTSAPI32.dll'}
                assert exports==dict(InitializeMonitorEx=1,InitializePrintMonitor=2,M1136LMFactorySnapshot=3,M1136LMPlanLaunch=4)
                assert {'OpenThreadToken','OpenProcessToken','GetTokenInformation','DuplicateTokenEx','CreateProcessAsUserW'}<=set(imports['ADVAPI32.dll'])
                assert imports['WTSAPI32.dll']==['WTSQueryUserToken']
                assert set(imports['USERENV.dll'])=={'CreateEnvironmentBlock','DestroyEnvironmentBlock'}
                assert not {'AdjustTokenPrivileges','SetTokenInformation','RevertToSelf','ImpersonateLoggedOnUser','SetSecurityInfo'}&set(imports['ADVAPI32.dll'])
                assert {'CreateProcessW','GetModuleFileNameW','WTSGetActiveConsoleSessionId'}<=set(imports['KERNEL32.dll'])
            if name=='test-language-monitor-factory.exe':assert set(imports)=={'KERNEL32.dll'}
            if name=='m1136-status.exe':
                previous=ROOT/'analysis/reimplementation/status-ews-channel'/('windows-x86' if x86 else 'windows-x64')/name
                assert previous.read_bytes()==raw
            unwind=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[])
            if not x86:assert unwind and all(r.unwindinfo.Version==1 for r in unwind)
            records[name]=dict(**expected,imports=imports,exports=exports,unwind_records=len(unwind))
        results[label]=dict(result='PASS-PE-structure-only',artifacts=records,Windows_executions=0,driver_complete=False)
    assert sum(len(r['artifacts']) for r in results.values())==10
    (HERE/'pe-audits.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps({k:v['result'] for k,v in results.items()}))
if __name__=='__main__':main()
