"""Build the partial native status UI DLL and standalone application and isolated Windows pipe probe; never run or register."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('language_monitor_base.h','language_monitor_win32.h','language_monitor_stream.h',
         'language_monitor_stream_win32.h','language_monitor_end.h','language_monitor_system.h',
         'language_monitor_reply.h','language_monitor_workers.h','language_monitor_ipc.h',
         'status_ews.h','status_ews.c','status_ews_win32.h','status_ews_win32.c','status_message.h','status_message.c','status_message_win32.h','status_message_win32.c','status_runtime.h','status_runtime.c','status_runtime_win32.h','status_runtime_win32.c','status_controller.h','status_controller.c','status_controller_win32.h','status_controller_win32.c','status_gui_win32.h','status_gui_win32.c','status_application_win32.c')
EXPORTS=(('NSMHeader','nsm_header',20),('NSMRequestHeader','nsm_request_header',12),
         ('NSMInitialize','nsm_initialize',24),('NSMFeed','nsm_feed',16),('NSMFinish','nsm_finish',4),
         ('NSMClientOpen','nsm_client_open',8),('NSMClientNext','nsm_client_next',4),
         ('NSMClientRequest','nsm_client_request',12),('NSMClientStop','nsm_client_stop',4),
         ('NSMClientSettle','nsm_client_settle',12),('NSMClientClose','nsm_client_close',4))
EXPORTS=(*EXPORTS,('NSAParseTokens','nsa_parse_tokens',12),('NSAParseLine','nsa_parse_line',12),
         ('NSAOption','nsa_option',12),('NSAMessageSize','nsa_message_size',8),('NSAMessageClone','nsa_message_clone',16),
         ('NSARuntimeOpen','nsa_runtime_open',12),('NSARuntimeTake','nsa_runtime_take',8),
         ('NSARuntimeRelease','nsa_runtime_release',8),('NSARuntimeRequest','nsa_runtime_request',12),
         ('NSARuntimeStop','nsa_runtime_stop',4),('NSARuntimeJoin','nsa_runtime_join',8),('NSARuntimeClose','nsa_runtime_close',4))
EXPORTS=(*EXPORTS,('NSCRoute','nsc_route',12),('NSCCartDecode','nsc_cart_decode',16),('NSCCartEncode','nsc_cart_encode',12),
         ('NSCInitialize','nsc_initialize',12),('NSCMessage','nsc_message',8),('NSCDismiss','nsc_dismiss',16),
         ('NSCSettings','nsc_settings',12),('NSCFinish','nsc_finish',4),('NSCWin32Initialize','nsc_win32_initialize',16),
         ('NSCWin32Close','nsc_win32_close',4),('NSGInitialize','nsg_initialize',12),('NSGShow','nsg_show',16),
         ('NSGHide','nsg_hide',8),('NSGClose','nsg_close',4),('NSCWin32EWS','nsc_win32_ews',8),('NSWRun','nsw_run',16),('NSWClose','nsw_close',4))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not q.is_absolute() for q in (a.clang,a.dlltool,a.linker)):raise ValueError('Absolute tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    probe='test_status_gui_windows.c';(work/probe).write_bytes((ROOT/probe).read_bytes());records=[]
    layout='test_status_gui_layout.c';(work/layout).write_bytes((ROOT/layout).read_bytes())
    def run(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        for stream in ('stdout','stderr'):(work/(label+'.'+stream)).write_bytes(getattr(r,stream))
        records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:3000])
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),'-mno-incremental-linker-compatible',
           '-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for name in ('status_ews','status_ews_win32','status_message','status_message_win32','status_runtime','status_runtime_win32','status_controller','status_controller_win32','status_gui_win32'):run('compile-'+name,flags+[name+'.c','-o',name+'.obj'])
    run('compile-SDK-layout',flags+[layout,'-o','layout.obj'])
    imports={
      'kernel32':('SetLastError@4','GetLastError@0','WaitNamedPipeW@8','CreateFileW@28','SetNamedPipeHandleState@16',
                  'CreateEventW@16','ResetEvent@4','SetEvent@4','CloseHandle@4','ReadFile@20','WriteFile@20',
                  'WaitForMultipleObjects@16','WaitForSingleObject@8','GetOverlappedResult@16','CancelIo@4',
                  'LocalAlloc@8','LocalFree@4','GetCurrentThreadId@0','GetModuleHandleA@4','GetProcAddress@8','InitializeCriticalSectionAndSpinCount@8','EnterCriticalSection@4','LeaveCriticalSection@4','DeleteCriticalSection@4','CreateThread@24','GetExitCodeThread@8','GetSystemTimeAsFileTime@4','MultiByteToWideChar@24','CreateMutexW@12','ReleaseMutex@4','DeviceIoControl@32'),
      'probe_kernel32':('LoadLibraryW@4','FreeLibrary@4','GetModuleFileNameW@12','GetCurrentProcessId@0',
                        'ExitProcess@4','GetStdHandle@4','GetProcAddress@8','CreateEventW@16','SetEvent@4',
                        'CloseHandle@4','CreateNamedPipeW@32','ConnectNamedPipe@8','CreateThread@24',
                        'WriteFile@20','ReadFile@20','WaitForSingleObject@8','GetExitCodeThread@8','GetLastError@0')}
    imports['user32']=('RegisterClassW@4','UnregisterClassW@8','CreateWindowExW@48','DestroyWindow@4','DefWindowProcW@16',
        ('SetWindowLongW@12' if x86 else 'SetWindowLongPtrW'),('GetWindowLongW@8' if x86 else 'GetWindowLongPtrW'),
        'SendMessageW@16','ShowWindow@8','SetForegroundWindow@4','LoadCursorW@8','MessageBoxW@16')
    imports['advapi32']=('RegOpenKeyExW@20','RegCreateKeyExW@36','RegQueryValueExW@24','RegSetValueExW@24','RegCloseKey@4')
    imports['winspool']=('OpenPrinterW@12','ClosePrinter@4','GetPrinterDataW@24','SetPrinterDataW@20','GetPrinterW@20')
    imports['setupapi']=('SetupDiGetClassDevsW@16','SetupDiEnumDeviceInterfaces@20','SetupDiGetDeviceInterfaceDetailW@24','SetupDiCreateDeviceInfoList@8','SetupDiOpenDeviceInfoW@20','SetupDiOpenDevRegKey@24','SetupDiDestroyDeviceInfoList@4')
    imports['cfgmgr32']=('CM_Get_Parent@12','CM_Get_Child@12','CM_Get_Sibling@12','CM_Get_Device_IDW@16')
    imports['app_kernel32']=(*imports['kernel32'],'GetModuleHandleW@4','GetCommandLineW@0','ExitProcess@4')
    imports['app_user32']=(*imports['user32'],'PeekMessageW@20','TranslateMessage@4','DispatchMessageW@4','IsDialogMessageW@8','MsgWaitForMultipleObjectsEx@20')
    imports['probe_kernel32']=(*imports['probe_kernel32'],'GetModuleHandleW@4')
    imports['probe_user32']=('SendMessageW@16',)
    for library,names in imports.items():
        if not x86:names=tuple(n.split('@')[0] for n in names)
        (work/(library+'.def')).write_text('LIBRARY '+('USER32.dll' if library.endswith('user32') else 'ADVAPI32.dll' if library=='advapi32' else 'WINSPOOL.DRV' if library=='winspool' else 'SETUPAPI.dll' if library=='setupapi' else 'CFGMGR32.dll' if library=='cfgmgr32' else 'KERNEL32.dll')+'\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('imports-'+library,[a.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    lines=['    '+name+'='+('_'+symbol+'@'+str(stack) if x86 else symbol)+' @'+str(i) for i,(name,symbol,stack) in enumerate(EXPORTS,1)]
    (work/'status.def').write_text('LIBRARY m1136_status_gui_partial\nEXPORTS\n'+'\n'.join(lines)+'\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:status.def','/out:m1136_status_gui_partial.dll',
                    '/implib:m1136_status_gui_partial.lib','status_ews.obj','status_ews_win32.obj','status_message.obj','status_message_win32.obj','status_runtime.obj','status_runtime_win32.obj','status_controller.obj','status_controller_win32.obj','status_gui_win32.obj','kernel32.lib','user32.lib','advapi32.lib','winspool.lib','setupapi.lib','cfgmgr32.lib'],True)
    run('compile-probe',flags+[probe,'-o','probe.obj'])
    run('link-probe',[a.linker,*link,'/subsystem:console,6.00','/entry:nsg_probe_main','/out:test-status-gui.exe','probe.obj','probe_kernel32.lib','probe_user32.lib'],True)
    run('compile-application',flags+['status_application_win32.c','-o','application.obj'])
    run('link-application',[a.linker,*link,'/entry:nsc_application_main','/out:m1136-status.exe','application.obj',
        'status_ews.obj','status_ews_win32.obj','status_message.obj','status_message_win32.obj','status_runtime.obj','status_runtime_win32.obj','status_controller.obj',
        'status_controller_win32.obj','status_gui_win32.obj','app_kernel32.lib','app_user32.lib','advapi32.lib','winspool.lib','setupapi.lib','cfgmgr32.lib'],True)
    artifacts={}
    for name in ('m1136_status_gui_partial.dll','test-status-gui.exe','m1136-status.exe'):
        blob=(work/name).read_bytes();artifacts[name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
    result=dict(result='partial-status-GUI-cross-built-not-executed',arch=a.arch,artifacts=artifacts,
                sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,probe,layout)},commands=records,
                wire_protocol='ZLMS',provisional_C_ABI=True,original_CPP_ABI=False,GUI=True,standalone_application=True,launcher=False,
                pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')}))
if __name__=='__main__':main()
