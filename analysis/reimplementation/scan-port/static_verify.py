from pathlib import Path
import hashlib,json,subprocess
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
expected={'KERNEL32.dll':{'GetProcessHeap','HeapAlloc','HeapFree','GetLastError','GetCurrentThreadId','CreateFileW','CreateEventW','ResetEvent','CloseHandle','ReadFile','WriteFile','DeviceIoControl','WaitForSingleObject','GetOverlappedResult','CancelIo','GetTickCount'},'SETUPAPI.dll':{'SetupDiGetClassDevsW','SetupDiEnumDeviceInterfaces','SetupDiGetDeviceInterfaceDetailW','SetupDiDestroyDeviceInfoList'}}
for arch,machine in (('x86',0x14c),('x64',0x8664)):
    work=HERE/('windows-'+arch+'-current');build=json.loads((work/'build-result.json').read_text());artifacts={}
    for n,pin in build['sources'].items():
        p=ROOT/n if n=='test_scanner_port_windows.c' else ROOT/'driver_reimplementation/native'/n
        assert sha(p.read_bytes())==pin,n
    for n,pin in build['artifacts'].items():
        b=(work/n).read_bytes();assert sha(b)==pin['sha256'] and len(b)==pin['bytes'];p=pefile.PE(data=b)
        assert p.FILE_HEADER.Machine==machine and p.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
        assert not p.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not p.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
        assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in p.sections)
        imports={e.dll.decode():{x.name.decode() for x in e.imports} for e in p.DIRECTORY_ENTRY_IMPORT}
        assert imports==(expected if n.endswith('.dll') else {'KERNEL32.dll':{'LoadLibraryW','GetProcAddress','FreeLibrary','ExitProcess'}}),imports
        if n.endswith('.dll'):
            assert not p.OPTIONAL_HEADER.AddressOfEntryPoint
            exports=sorted((e.name.decode(),e.ordinal) for e in p.DIRECTORY_ENTRY_EXPORT.symbols);assert exports==[('cp_acquire',1),('cp_release',2)]
        else:assert p.OPTIONAL_HEADER.AddressOfEntryPoint
        artifacts[n]={**pin,'imports':{k:sorted(v) for k,v in imports.items()}}
    (work/'static-verification.json').write_text(json.dumps(dict(result='existing-port-pe-static-checks-passed',arch=arch,artifacts=artifacts,exports=exports,pe_executions=0),indent=2)+'\n')
probe=HERE/'abi-layout-probe-current';probe.mkdir(exist_ok=False)
source='''#include "scanner_capture_port_win32.h"
#include "scanner_win32_api.h"
_Static_assert(sizeof(struct sw_overlapped)==(sizeof(void *)==4?20:32),"OVERLAPPED size");
_Static_assert(offsetof(struct sw_overlapped,event)==(sizeof(void *)==4?16:24),"event offset");
_Static_assert(offsetof(struct sw_overlapped,offset)==2*sizeof(void *),"offset union");
_Static_assert(sizeof(struct sw_interface)==(sizeof(void *)==4?28:32),"interface size");
_Static_assert(offsetof(struct sw_interface,reserved)==24,"interface reserved");
_Static_assert(sizeof(struct ac_config)==44,"engine config");
_Static_assert(sizeof(struct cp_request)==(sizeof(void *)==4?64:72),"request size");
_Static_assert(offsetof(struct cp_request,config)==2*sizeof(void *),"config offset");
_Static_assert(sizeof(struct cp_page)==(sizeof(void *)==4?28:32),"page size");
_Static_assert(offsetof(struct cp_page,bytes)==sizeof(void *),"page bytes");
_Static_assert(sizeof(struct cp_progress)==24,"progress counters");
_Static_assert(sizeof(struct sw_result)==48,"native result");
_Static_assert(sizeof(struct cp_result)==72,"capture result");
#if !defined(_WIN64)
#pragma pack(push,1)
#endif
struct detail {uint32_t size;uint16_t path[1];};
#if !defined(_WIN64)
#pragma pack(pop)
#endif
_Static_assert(sizeof(struct detail)==(sizeof(void *)==4?6:8),"detail cbSize");
_Static_assert(offsetof(struct detail,path)==4,"DevicePath offset");
'''
(probe/'probe.c').write_text(source);records=[]
for arch,target in (('x86','i686-pc-windows-msvc'),('x64','x86_64-pc-windows-msvc')):
    args=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-c',str(probe/'probe.c'),'-I'+str(ROOT/'driver_reimplementation/native'),'-o',str(probe/(arch+'.obj'))]
    r=subprocess.run(args,capture_output=True,timeout=45);(probe/(arch+'.stdout')).write_bytes(r.stdout);(probe/(arch+'.stderr')).write_bytes(r.stderr);records.append(dict(arch=arch,assertions=15,wait=r.returncode,argv=args));assert r.returncode==0,r.stderr
(probe/'result.json').write_text(json.dumps(dict(result='two-target-existing-port-abi-checks-passed',records=records,scope='independent declarations checked against public contracts; no installed SDK/WDK or Windows runtime verification',pe_executions=0),indent=2)+'\n');print('two targets: imports/exports and 15 layout assertions each passed')
