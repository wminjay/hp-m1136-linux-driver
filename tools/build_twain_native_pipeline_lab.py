"""Cross-build the production TWAIN pipeline with a finite test-only USB peer.

Production frontend, protocol, async/stream and DSM loader are unchanged.
The transport and adjacent DSM are explicit fixtures, never installed.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from tools.build_capture_win32 import SOURCES as PRODUCTION_SOURCES
STEMS = tuple(n[:-2] for n in PRODUCTION_SOURCES if n.endswith('.c') and
              n not in ('scanner_usb_win32.c','twain_capture_win32.c'))
LAB = ('test_twain_native_ui_lab.h','test_twain_native_pipeline.h',
       'test_twain_native_pipeline_source.c','test_twain_native_pipeline_wire.c',
       'test_twain_native_pipeline_dsm.c','test_twain_native_pipeline_windows.c')



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--arch', choices=('x86', 'x64'), required=True)
    parser.add_argument('--real-dsm-client', action='store_true')
    parser.add_argument('--one-page-probe-source', action='store_true',
                        help='prepare one 150 dpi synthetic page for the standalone probe')
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    if any(not p.is_absolute() for p in (args.clang, args.dlltool, args.linker)):
        raise ValueError('Explicit absolute tool paths required')
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    native = ROOT/'driver_reimplementation/native'
    sources = {p.name: p for p in native.glob('*.h')}
    sources.update({name+'.c': native/(name+'.c') for name in STEMS})
    sources.update({name: ROOT/name for name in LAB})
    client='test_twain_real_dsm_windows' if args.real_dsm_client else 'test_twain_native_pipeline_windows'
    if args.real_dsm_client:sources[client+'.c']=ROOT/(client+'.c')
    for name in PRODUCTION_SOURCES:
        sources[name] = native/name
    for name, path in sources.items():
        (work/name).write_bytes(path.read_bytes())
    commands = []

    def command(label, argv, link=False):
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
        if link and args.linker_library_path:
            env['DYLD_LIBRARY_PATH'] = args.linker_library_path
        argv = list(map(str, argv))
        result = subprocess.run(argv, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, close_fds=True, timeout=90)
        (work/(label+'.stdout')).write_bytes(result.stdout)
        (work/(label+'.stderr')).write_bytes(result.stderr)
        commands.append({'label': label, 'args': argv, 'returncode': result.returncode})
        (work/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
        if result.returncode:
            raise RuntimeError(label+': '+result.stderr.decode(errors='replace')[:4000])

    x86 = args.arch == 'x86'
    flags = [args.clang, '--target='+('i686' if x86 else 'x86_64')+'-pc-windows-msvc',
             '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-ffp-contract=off',
             '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-fno-ident',
             *(['-mno-sse', '-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']), '-c']
    objects = [*STEMS, 'test_twain_native_pipeline_source', 'test_twain_native_pipeline_wire']
    for stem in [*objects, client, *([] if args.real_dsm_client else ['test_twain_native_pipeline_dsm'])]:
        fixture = ['-DM1136_ONE_PAGE_PROBE_FIXTURE'] if args.one_page_probe_source and stem in (
            'test_twain_native_pipeline_source', 'test_twain_native_pipeline_wire') else []
        command('compile-'+stem, flags+fixture+[stem+'.c', '-o', stem+'.obj'])
    kernel = set()
    for name in ('scanner_kernel32.def', 'twain_kernel32.def', 'twain_file_kernel32.def'):
        kernel.update(line.strip() for line in (work/name).read_text().splitlines() if '@' in line)
    kernel.update(('GetTickCount@0', 'InitializeCriticalSectionAndSpinCount@8',
        'EnterCriticalSection@4', 'LeaveCriticalSection@4', 'DeleteCriticalSection@4',
        'GetStringTypeW@16', 'GetStdHandle@4', 'ExitProcess@4', 'Sleep@4', 'LoadLibraryExW@12',
        'GetCurrentProcessId@0', 'GlobalSize@4', 'CreateDirectoryW@8', 'RemoveDirectoryW@4',
        'DeleteFileW@4', 'GetFileSizeEx@8', 'ProcessIdToSessionId@8', 'GetEnvironmentVariableW@12'))
    if args.real_dsm_client:
        kernel.add('GlobalFlags@4')
    user = ('IsWindow@4', 'PostMessageW@16', 'GetDC@4', 'ReleaseDC@8',
        'CreateDialogIndirectParamW@20', 'DestroyWindow@4', 'ShowWindow@8',
        'IsWindowVisible@4', 'SetActiveWindow@4', 'IsDialogMessageW@8',
        'SendDlgItemMessageW@20', 'SetDlgItemTextW@12', 'PeekMessageW@20',
        'TranslateMessage@4', 'DispatchMessageW@4', 'GetDlgItem@8', 'GetClientRect@8',
        'EnableWindow@8', 'SetTimer@16', 'KillTimer@8', 'GetKeyState@4',
        'InvalidateRect@12', 'GetDlgItemInt@16', 'SetDlgItemInt@16', 'FillRect@12',
        'SetCapture@4', 'GetCapture@0', 'ReleaseCapture@0', 'GetDlgItemTextW@16',
        'DrawFocusRect@8', 'LoadCursorW@8', 'SetCursor@4', 'SetFocus@4',
        'GetWindowTextLengthW@4', 'MessageBoxW@16', 'CreateWindowExW@48',
        'EnumThreadWindows@12', 'GetWindow@8', 'SendMessageW@16', 'UpdateWindow@4',
        'GetProcessWindowStation@0', 'GetUserObjectInformationW@20',
        'SetWindowLongW@12' if x86 else 'SetWindowLongPtrW@12')
    gdi = ('GetDeviceCaps@8', 'GetSystemPaletteEntries@16', 'GetStockObject@4',
        'StretchDIBits@52', 'GetPixel@12', 'SetPixel@16', 'CreateCompatibleDC@4',
        'CreateCompatibleBitmap@12', 'SelectObject@8', 'DeleteObject@4', 'DeleteDC@4')
    comctl = ('InitCommonControlsEx@4', 'SetWindowSubclass@16',
              'RemoveWindowSubclass@12', 'DefSubclassProc@16')
    for name, symbols in (('kernel32', kernel), ('user32', user), ('gdi32', gdi), ('comctl32', comctl)):
        definition = name+'.def'
        (work/definition).write_text('LIBRARY '+name.upper()+'.dll\nEXPORTS\n'+''.join(
            '    '+(s if x86 else s.split('@')[0])+'\n' for s in sorted(symbols)))
        command('import-'+name, [args.dlltool, '-m', 'i386' if x86 else 'i386:x86-64',
            *(['-k'] if x86 else []), '-d', definition, '-l', name+'.lib'])
    exports = ('DS_Entry=_DS_Entry@20', 'LabPrepare=_LabPrepare@12', 'LabObserve=_LabObserve@4', 'LabRetire=_LabRetire@0') if x86 else ('DS_Entry', 'LabPrepare', 'LabObserve', 'LabRetire')
    (work/'lab.def').write_text('LIBRARY m1136_native_pipeline_lab\nEXPORTS\n'+''.join(
        '    '+s+' @'+str(i+1)+'\n' for i, s in enumerate(exports)))
    options = ['/nodefaultlib', '/machine:'+args.arch, '/dynamicbase', '/nxcompat',
        '/Brepro', '/opt:ref', '/opt:icf', *(['/safeseh'] if x86 else ['/highentropyva'])]
    libs = ['kernel32.lib', 'user32.lib', 'gdi32.lib', 'comctl32.lib']
    command('link-source', [args.linker, '/dll', '/noentry', '/subsystem:windows,6.00',
        *options, '/def:lab.def', '/out:m1136_native_pipeline_lab.ds', '/implib:lab.lib',
        '/map:source.map', *[s+'.obj' for s in objects], *libs], link=True)
    command('link-client', [args.linker, '/subsystem:console,6.00', *options,
        '/entry:'+('lab_real_dsm_main' if args.real_dsm_client else 'lab_native_pipeline_main'), '/out:'+('m1136_real_dsm_test.exe' if args.real_dsm_client else 'm1136_native_pipeline_test.exe'), '/map:client.map',
        client+'.obj', *libs], link=True)
    if not args.real_dsm_client:
        dsm_exports=('DSM_Entry=_DSM_Entry@24','LabDsmConfigure=_LabDsmConfigure@4','LabDsmObserve=_LabDsmObserve@0') if x86 else ('DSM_Entry','LabDsmConfigure','LabDsmObserve')
        (work/'dsm.def').write_text('LIBRARY TWAIN_32\nEXPORTS\n'+''.join('    '+s+'\n' for s in dsm_exports))
        command('link-test-dsm',[args.linker,'/dll','/noentry','/subsystem:windows,6.00',*options,
            '/def:dsm.def','/out:TWAIN_32.DLL','/implib:dsm.lib','test_twain_native_pipeline_dsm.obj',*libs],link=True)
    artifacts = {name: {'bytes': (work/name).stat().st_size,
        'sha256': hashlib.sha256((work/name).read_bytes()).hexdigest()}
        for name in (('m1136_native_pipeline_lab.ds','m1136_real_dsm_test.exe') if args.real_dsm_client else ('m1136_native_pipeline_lab.ds', 'm1136_native_pipeline_test.exe', 'TWAIN_32.DLL'))}
    result = {'result': 'cross-built-not-executed', 'arch': args.arch,
        'production_units': len(STEMS), 'artifacts': artifacts,
        'sources': {n: hashlib.sha256((work/n).read_bytes()).hexdigest() for n in sorted(sources)},
        'pe_executions': 0, 'physical_transport': False, 'one_page_probe_source': args.one_page_probe_source,
        'production_async': True, 'production_protocol': True,
        'dsm_loader': True, 'DSM_implementation': 'external-official-DSM-required' if args.real_dsm_client else 'test-not-real-DSM', 'driver_complete': False, 'commands': commands}
    (work/'build-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'arch': args.arch, 'artifacts': artifacts, 'pe_executions': 0}))


if __name__ == '__main__':
    main()
