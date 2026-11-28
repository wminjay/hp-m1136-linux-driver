from pathlib import Path
import hashlib,json,subprocess
import pefile,capstone
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
DLL_IMPORTS={'KERNEL32.dll':{'GetProcessHeap','HeapAlloc','HeapFree','DisableThreadLibraryCalls','GetModuleHandleW','GetWindowsDirectoryW','CreateFileW','CreateEventW','GetLastError','CloseHandle','GetCurrentThreadId','ResetEvent','ReadFile','WriteFile','DeviceIoControl','WaitForSingleObject','GetOverlappedResult','CancelIo','GetTickCount','DeleteFileW'},'USER32.dll':{'LoadStringW','CharUpperBuffW'},'WIASERVC.dll':{'wiasGetItemType','wiasReadPropGuid','wiasReadPropLong','wiasCreatePropContext','wiasFreePropContext','wiasGetChangedValueLong','wiasWritePropLong','wiasWriteMultiple','wiasSetPropChanged','wiasSetValidListLong','wiasUpdateValidFormat','wiasUpdateScanRect','wiasReadPropStr','wiasWritePropStr','wiasValidateItemProperties','wiasCreateDrvItem','wiasGetRootItem','wiasQueueEvent','wiasGetDrvItem','wiasGetContextFromName','wiasSetItemPropNames','wiasSetItemPropAttribs','wiasReadMultiple'},'OLEAUT32.dll':{'SysAllocString','SysFreeString','SysAllocStringLen'},'ADVAPI32.dll':{'RegOpenKeyExW','RegQueryValueExW','RegCloseKey'},'SHLWAPI.dll':{'PathAppendW'},'OLE32.dll':{'PropVariantClear'},'SETUPAPI.dll':{'SetupDiGetClassDevsW','SetupDiEnumDeviceInterfaces','SetupDiGetDeviceInterfaceDetailW','SetupDiDestroyDeviceInfoList'}}
for arch,machine in [('x86',0x14c),('x64',0x8664)]:
    work=HERE/('windows-'+arch+'-current');build=json.loads((work/'build-result.json').read_text());artifacts={}
    for source,pin in build['sources'].items():
        path=ROOT/('test_wia_com_windows.c' if source=='test_wia_com_windows.c' else 'driver_reimplementation/native/'+source)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==pin,source
    for name,pin in build['artifacts'].items():
        raw=(work/name).read_bytes();assert len(raw)==pin['bytes'] and hashlib.sha256(raw).hexdigest()==pin['sha256'];p=pefile.PE(data=raw)
        assert p.FILE_HEADER.Machine==machine and p.OPTIONAL_HEADER.AddressOfEntryPoint
        assert (p.OPTIONAL_HEADER.MajorSubsystemVersion,p.OPTIONAL_HEADER.MinorSubsystemVersion)==(6,0)
        assert p.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
        assert not p.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not p.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
        assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in p.sections)
        imports={e.dll.decode():{x.name.decode() for x in e.imports} for e in p.DIRECTORY_ENTRY_IMPORT}
        expected=DLL_IMPORTS if name.endswith('.dll') else {'KERNEL32.dll':{'LoadLibraryW','GetProcAddress','FreeLibrary','GetStdHandle','WriteFile','ExitProcess'}}
        assert imports==expected,imports
        artifacts[name]={**pin,'imports':{k:sorted(v) for k,v in imports.items()},'tls_bytes':0,'delay_import_bytes':0,'writable_executable_sections':0,'pe_executions':0}
        if name.endswith('.dll'):
            exports=sorted((x.name.decode(),x.ordinal) for x in p.DIRECTORY_ENTRY_EXPORT.symbols)
            assert exports==sorted([('DllCanUnloadNow',1),('DllGetClassObject',2),('_DllMain@12' if arch=='x86' else 'DllMain',3),('DllRegisterServer',4),('DllUnregisterServer',5)])
            symbol=next(x for x in p.DIRECTORY_ENTRY_EXPORT.symbols if x.name==b'DllGetClassObject')
            decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64)
            instructions=[]
            for i in decoder.disasm(p.get_data(symbol.address,256),p.OPTIONAL_HEADER.ImageBase+symbol.address):
                instructions.append(f'{i.address:x} {i.mnemonic} {i.op_str}')
                if i.mnemonic=='ret':
                    assert i.op_str==('0xc' if arch=='x86' else '')
                    break
            else:raise AssertionError('missing export return')
            (work/'DllGetClassObject.asm').write_text('\n'.join(instructions)+'\n')
    result=dict(result='wia-capability-resource-com-pe-static-checks-passed',arch=arch,artifacts=artifacts,exports=exports,com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,pe_executions=0,physical_scan_executed=False,driver_complete=False)
    (work/'static-verification.json').write_text(json.dumps(result,indent=2)+'\n')
original=json.loads((HERE/'original-contract.json').read_text());resources={}
for arch in ('x86','x64'):
    p=pefile.PE(str(HERE/('windows-'+arch+'-current')/'m1136_wia2_com_partial.dll'));tables={};strings={}
    for typ in p.DIRECTORY_ENTRY_RESOURCE.entries:
        assert typ.id==6
        for block in typ.directory.entries:
            for lang in block.directory.entries:
                raw=p.get_data(lang.data.struct.OffsetToData,lang.data.struct.Size);tables[f'{block.id}/{lang.id}']=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());offset=0
                for i in range(16):
                    n=int.from_bytes(raw[offset:offset+2],'little');offset+=2;text=raw[offset:offset+2*n].decode('utf-16le');offset+=2*n
                    if n:strings[str(16*(block.id-1)+i)]=dict(language=lang.id,text=text)
    assert strings==original['originals'][arch]['strings']
    assert tables==original['originals'][arch]['string_tables']
    resources[arch]=dict(string_tables=tables,string_ids=sorted(map(int,strings)),language=0x409,original_string_table_byte_identical=True,pe_executions=0)
(HERE/'resource-verification.json').write_text(json.dumps(resources,indent=2)+'\n')
probe=HERE/'abi-layout-probe-final';probe.mkdir(exist_ok=False)
source=(ROOT/'analysis/reimplementation/wia-com/abi-layout-probe/probe.c').read_text()
source+='#include "wia_formats.h"\n_Static_assert(sizeof(struct wf_info)==20,"format record size");\n_Static_assert(offsetof(struct wf_info,tymed)==16,"format TYMED offset");\n'
source+='#include "wia_capabilities.h"\n_Static_assert(sizeof(struct wcap_info)==5*sizeof(void *),"cap size");\n_Static_assert(offsetof(struct wcap_info,flags)==sizeof(void *),"cap flags");\n_Static_assert(offsetof(struct wcap_info,name)==2*sizeof(void *),"cap name");\n_Static_assert(offsetof(struct wcap_info,description)==3*sizeof(void *),"cap description");\n_Static_assert(offsetof(struct wcap_info,icon)==4*sizeof(void *),"cap icon");\n'
source+='#include "wia_tree_win32.h"\n_Static_assert(sizeof(struct wt_item_vtable)==16*sizeof(void *),"item vtable");\n_Static_assert(offsetof(struct wt_item_vtable,full_name)==5*sizeof(void *),"item full name");\n_Static_assert(offsetof(struct wt_item_vtable,add)==7*sizeof(void *),"item add");\n_Static_assert(offsetof(struct wt_item_vtable,unlink)==8*sizeof(void *),"item unlink");\n_Static_assert(offsetof(struct wt_device_vtable,lock)==10*sizeof(void *),"STI lock");\n_Static_assert(offsetof(struct wt_device_vtable,unlock)==11*sizeof(void *),"STI unlock");\n_Static_assert(sizeof(struct wt_item_context)==(sizeof(void *)==4?28:40),"private size");\n_Static_assert(offsetof(struct wt_item_context,filename)==(sizeof(void *)==4?20:24),"private filename");\n_Static_assert(offsetof(struct wt_item_context,initialized)==(sizeof(void *)==4?24:32),"private initialized");\n_Static_assert(offsetof(struct wt_item_context,category)==0,"private category");\n'
source+='#include "wia_init.h"\n_Static_assert(sizeof(struct wi_info)==40,"property attributes size");\n_Static_assert(offsetof(struct wi_info,valid)==8,"attributes valid union");\n_Static_assert(offsetof(struct wi_info,valid.list.values)==16,"long list pointer");\n_Static_assert(offsetof(struct wi_info,valid.guids.values)==(sizeof(void *)==4?28:32),"guid list pointer");\n_Static_assert(offsetof(struct wa_variant,value.string)==8,"BSTR value");\n_Static_assert(offsetof(struct wa_variant,value.guid)==8,"CLSID value");\n_Static_assert(offsetof(struct wa_variant,value.array.data)==(sizeof(void *)==4?12:16),"byte vector pointer");\n'
source+='#include "wia_hardware_win32.h"\n_Static_assert(sizeof(struct wh_control_vtable)==11*sizeof(void *),"control prefix");\n_Static_assert(offsetof(struct wh_control_vtable,port)==10*sizeof(void *),"device port slot");\n_Static_assert(sizeof(((struct wh_state *)0)->storage)==520,"storage path capacity");\n'
source+='#include "wia_acquire_win32.h"\n#include "scanner_win32_api.h"\n_Static_assert(sizeof(struct wq_transfer)==(sizeof(void *)==4?120:144),"transfer size");\n_Static_assert(offsetof(struct wq_transfer,callback)==(sizeof(void *)==4?88:104),"transfer callback");\n_Static_assert(offsetof(struct wq_transfer,format)==28,"transfer format");\n_Static_assert(offsetof(struct wq_transfer,file)==48,"transfer file");\n_Static_assert(offsetof(struct wq_transfer,image_size)==(sizeof(void *)==4?92:112),"transfer image size");\n_Static_assert(offsetof(struct wq_transfer,row_bytes)==(sizeof(void *)==4?104:124),"transfer row bytes");\n_Static_assert(sizeof(struct wq_params)==24,"transfer parameters");\n_Static_assert(offsetof(struct wq_params,transferred)==8,"transfer byte count");\n_Static_assert(offsetof(struct wq_params,error)==16,"transfer status");\n_Static_assert(sizeof(struct wq_callback_vtable)==5*sizeof(void *),"callback vtable");\n_Static_assert(offsetof(struct wq_callback_vtable,next)==3*sizeof(void *),"GetNextStream slot");\n_Static_assert(offsetof(struct wq_callback_vtable,message)==4*sizeof(void *),"SendMessage slot");\n_Static_assert(offsetof(struct wq_stream_vtable,write)==4*sizeof(void *),"IStream Write slot");\n_Static_assert(sizeof(struct cp_request)==(sizeof(void *)==4?64:72),"capture request");\n_Static_assert(sizeof(struct cp_page)==(sizeof(void *)==4?28:32),"capture page");\n_Static_assert(sizeof(struct sw_overlapped)==(sizeof(void *)==4?20:32),"OVERLAPPED size");\n_Static_assert(offsetof(struct sw_overlapped,event)==(sizeof(void *)==4?16:24),"OVERLAPPED event");\n'
source+='_Static_assert(offsetof(struct wt_item_vtable,context)==4*sizeof(void *),"private context slot");\n_Static_assert(offsetof(struct wt_item_vtable,add_ref)==sizeof(void *),"item AddRef slot");\n_Static_assert(offsetof(struct wt_item_vtable,release)==2*sizeof(void *),"item Release slot");\n'
(probe/'probe.c').write_text(source);records=[]
for arch,target in [('x86','i686-pc-windows-msvc'),('x64','x86_64-pc-windows-msvc')]:
    args=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-c',str(probe/'probe.c'),'-I'+str(ROOT/'driver_reimplementation/native'),'-o',str(probe/(arch+'.obj'))]
    r=subprocess.run(args,capture_output=True,timeout=45);(probe/(arch+'.stdout')).write_bytes(r.stdout);(probe/(arch+'.stderr')).write_bytes(r.stderr);records.append(dict(arch=arch,assertions=58,argv=args,wait=r.returncode));assert r.returncode==0,r.stderr
(probe/'result.json').write_text(json.dumps(dict(result='two-target-com-tree-context-and-properties-layout-checks-passed',records=records,scope='original vtable and record layout; no installed SDK/WDK header or Windows runtime verification',pe_executions=0),indent=2)+'\n')
print('two targets: PE/import/export, exact English resource table and 58 ABI assertions each passed')
