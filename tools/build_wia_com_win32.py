"""Cross-build x86/x64 WIA COM modules and ABI clients; never execute/install."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCES=('wia_properties.h','wia_properties.c','wia_services_win32.h','wia_services_win32.c','wia_formats.h','wia_formats.c','wia_capabilities.h','wia_capabilities.c','wia_capabilities.rc','wia_tree.h','wia_tree.c','wia_tree_win32.h','wia_tree_win32.c','wia_init.h','wia_init.c','wia_init_win32.h','wia_init_win32.c','wia_hardware.h','wia_hardware.c','wia_hardware_win32.h','wia_hardware_win32.c','wia_acquire.h','wia_acquire.c','wia_acquire_win32.h','wia_acquire_win32.c','wia_item_actions.h','wia_item_actions.c','wia_item_actions_win32.h','wia_item_actions_win32.c','scanner_acquire.h','scanner_acquire.c','scanner_usb_win32.h','scanner_usb_win32.c','scanner_win32_api.h','scanner_capture_port_win32.h','scanner_capture_port_win32.c','wia_com.h','wia_com.c','wia_com_win32.h','wia_com_win32.c')
IMPORTS={'wiaservc':('wiasGetItemType@8','wiasReadPropGuid@20','wiasReadPropLong@20','wiasCreatePropContext@20','wiasFreePropContext@4',
                   'wiasGetChangedValueLong@20','wiasWritePropLong@12','wiasWriteMultiple@16','wiasSetPropChanged@12','wiasSetValidListLong@20',
                   'wiasUpdateValidFormat@12','wiasUpdateScanRect@16','wiasReadPropStr@20','wiasWritePropStr@12','wiasValidateItemProperties@12',
                   'wiasCreateDrvItem@28','wiasGetRootItem@8','wiasQueueEvent@12','wiasGetDrvItem@8','wiasGetContextFromName@16',
                   'wiasSetItemPropNames@16','wiasSetItemPropAttribs@16','wiasReadMultiple@20'),
         'oleaut32':('SysAllocString@4','SysFreeString@4','SysAllocStringLen@8')}
CLIENT_IMPORTS=('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','GetStdHandle@4','WriteFile@20','ExitProcess@4')


SOURCES += ('wia_identity.h',)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--arch',choices=('x86','x64'),required=True)
    parser.add_argument('--resource-compiler',type=Path)
    parser.add_argument('--linker-library-path');args=parser.parse_args()
    resource_compiler=args.resource_compiler or args.clang.with_name('llvm-rc')
    assert all(path.is_absolute() for path in (args.clang,args.dlltool,args.linker,resource_compiler))
    work=args.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    (work/'test_wia_com_windows.c').write_bytes((ROOT/'test_wia_com_windows.c').read_bytes())
    records=[]

    def command(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and args.linker_library_path:env['DYLD_LIBRARY_PATH']=args.linker_library_path
        result=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(result.stdout);(work/(label+'.stderr')).write_bytes(result.stderr)
        records.append(dict(label=label,argv=argv,wait=result.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if result.returncode:raise RuntimeError(label+': '+result.stderr.decode(errors='replace')[:1800])

    x86=args.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc';machine='i386' if x86 else 'i386:x86-64'
    # Freestanding disables unwind tables; Windows x64 non-leaf code needs them.
    flags=[args.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),
           '-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for stem in ('wia_properties','wia_services_win32','wia_formats','wia_capabilities','wia_tree','wia_tree_win32','wia_init','wia_init_win32','wia_hardware','wia_hardware_win32','wia_acquire','wia_acquire_win32','wia_item_actions','wia_item_actions_win32','scanner_acquire','scanner_usb_win32','scanner_capture_port_win32','wia_com','wia_com_win32'):command('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    command('compile-resources',[resource_compiler,'/no-preprocess','/FO','wia_capabilities.res','wia_capabilities.rc'])
    imports={**IMPORTS,'kernel32':('GetProcessHeap@0','HeapAlloc@12','HeapFree@12','DisableThreadLibraryCalls@4','GetModuleHandleW@4','GetWindowsDirectoryW@8','CreateFileW@28','CreateEventW@16','GetLastError@0','SetLastError@4','LocalFree@4','CreateMutexExW@16','CloseHandle@4','GetCurrentThreadId@0','ResetEvent@4','ReadFile@20','WriteFile@20','DeviceIoControl@32','WaitForSingleObject@8','GetOverlappedResult@16','CancelIo@4','GetTickCount@0','DeleteFileW@4'),'user32':('LoadStringW@16','CharUpperBuffW@8'),'advapi32':('RegOpenKeyExW@20','RegQueryValueExW@24','RegCloseKey@4','ConvertStringSecurityDescriptorToSecurityDescriptorW@16'),'shlwapi':('PathAppendW@8',),'ole32':('PropVariantClear@4',),'setupapi':('SetupDiGetClassDevsW@16','SetupDiEnumDeviceInterfaces@20','SetupDiGetDeviceInterfaceDetailW@24','SetupDiDestroyDeviceInfoList@4'),'client_kernel32':CLIENT_IMPORTS}
    for library,functions in imports.items():
        names=functions if x86 else tuple(name.split('@')[0] for name in functions)
        (work/(library+'.def')).write_text('LIBRARY '+('KERNEL32' if library=='client_kernel32' else library.upper())+'.dll\nEXPORTS\n'+''.join('    '+name+'\n' for name in names))
        command('imports-'+library,[args.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    exports=['DllCanUnloadNow'+('=_DllCanUnloadNow@0' if x86 else '')+' @1',
             'DllGetClassObject'+('=_DllGetClassObject@12' if x86 else '')+' @2',
             ('_DllMain@12=_wc_dll_entry@12' if x86 else 'DllMain=wc_dll_entry')+' @3',
             'DllRegisterServer'+('=_DllRegisterServer@0' if x86 else '')+' @4',
             'DllUnregisterServer'+('=_DllUnregisterServer@0' if x86 else '')+' @5']
    (work/'wia-com.def').write_text('LIBRARY m1136_wia2_com_partial\nEXPORTS\n'+''.join('    '+line+'\n' for line in exports))
    link_flags=['/nodefaultlib','/machine:'+args.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    command('link-dll',[args.linker,*link_flags,'/dll','/entry:wc_dll_entry','/opt:ref','/opt:icf','/def:wia-com.def','/out:m1136_wia2_com_partial.dll','/implib:m1136_wia2_com_partial.lib','wia_properties.obj','wia_services_win32.obj','wia_formats.obj','wia_capabilities.obj','wia_tree.obj','wia_tree_win32.obj','wia_init.obj','wia_init_win32.obj','wia_hardware.obj','wia_hardware_win32.obj','wia_acquire.obj','wia_acquire_win32.obj','wia_item_actions.obj','wia_item_actions_win32.obj','scanner_acquire.obj','scanner_usb_win32.obj','scanner_capture_port_win32.obj','wia_com.obj','wia_com_win32.obj','wia_capabilities.res','wiaservc.lib','oleaut32.lib','kernel32.lib','user32.lib','advapi32.lib','shlwapi.lib','ole32.lib','setupapi.lib'],link=True)
    command('compile-client',flags+['test_wia_com_windows.c','-o','client.obj'])
    command('link-client',[args.linker,*link_flags,'/subsystem:console,6.00','/entry:m1136_wia_com_probe_main','/out:test-wia-com.exe','client.obj','client_kernel32.lib'],link=True)
    artifacts={}
    for name in ('m1136_wia2_com_partial.dll','test-wia-com.exe'):
        data=(work/name).read_bytes();artifacts[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    result=dict(result='partial-wia-com-cross-built-not-executed',arch=args.arch,artifacts=artifacts,
                sources={name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in (*SOURCES,'test_wia_com_windows.c')},commands=records,
                com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,item_property_writes_connected=True,item_deletion_connected=True,windows_service_executions=0,pe_executions=0,physical_scan_executed=False,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')},indent=2))


if __name__=='__main__':main()
