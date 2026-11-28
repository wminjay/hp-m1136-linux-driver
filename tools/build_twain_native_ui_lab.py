"""Cross-build a synthetic Windows GUI probe; never execute or install it.

The DLL binds production core/settings/renderer modules to a finite synthetic
provider. Physical transport, production worker and DSM loader are excluded.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEMS = (
    'scanner_acquire', 'scanner_capture_win32', 'twain_core', 'twain_scan_settings',
    'twain_dib', 'twain_file', 'twain_bmp', 'twain_file_win32', 'twain_resample',
    'twain_color', 'scan_contrast', 'twain_palette_win32', 'scan_indexed_frame',
    'scan_adaptive', 'scan_indexed', 'twain_publication', 'twain_progress_win32',
    'twain_settings_win32', 'twain_preview', 'scan_shrink', 'twain_selection',
    'scan_orientation', 'scan_preview_edit', 'scan_color_edit', 'scan_saturation',
    'scan_edit_color', 'scan_edit_pipeline', 'scan_sharpen', 'scan_sharpen_indexed',
    'scan_preview_sharpen', 'twain_dimensions', 'twain_size_edit', 'twain_number',
    'scan_crop', 'scan_image_list', 'scan_image_edits',
)
LAB = ('test_twain_native_ui_lab.h', 'test_twain_native_ui_source.c',
       'test_twain_native_ui_usb.c', 'test_twain_native_ui_windows.c')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--arch', choices=('x86', 'x64'), required=True)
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
    for name in ('scanner_kernel32.def', 'twain_kernel32.def', 'twain_file_kernel32.def'):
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
    objects = [*STEMS, 'test_twain_native_ui_source', 'test_twain_native_ui_usb']
    for stem in [*objects, 'test_twain_native_ui_windows']:
        command('compile-'+stem, flags+[stem+'.c', '-o', stem+'.obj'])
    kernel = set()
    for name in ('scanner_kernel32.def', 'twain_kernel32.def', 'twain_file_kernel32.def'):
        kernel.update(line.strip() for line in (work/name).read_text().splitlines() if '@' in line)
    kernel.update(('GetTickCount@0', 'InitializeCriticalSectionAndSpinCount@8',
        'EnterCriticalSection@4', 'LeaveCriticalSection@4', 'DeleteCriticalSection@4',
        'GetStringTypeW@16', 'GetStdHandle@4', 'ExitProcess@4', 'Sleep@4', 'LoadLibraryExW@12',
        'GetCurrentProcessId@0', 'GlobalSize@4', 'CreateDirectoryW@8', 'RemoveDirectoryW@4',
        'DeleteFileW@4', 'GetFileSizeEx@8', 'ProcessIdToSessionId@8'))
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
    exports = ('DS_Entry=_DS_Entry@20', 'LabConfigure=_LabConfigure@4', 'LabObserve=_LabObserve@4') if x86 else ('DS_Entry', 'LabConfigure', 'LabObserve')
    (work/'lab.def').write_text('LIBRARY m1136_native_ui_lab\nEXPORTS\n'+''.join(
        '    '+s+' @'+str(i+1)+'\n' for i, s in enumerate(exports)))
    options = ['/nodefaultlib', '/machine:'+args.arch, '/dynamicbase', '/nxcompat',
        '/Brepro', '/opt:ref', '/opt:icf', *(['/safeseh'] if x86 else ['/highentropyva'])]
    libs = ['kernel32.lib', 'user32.lib', 'gdi32.lib', 'comctl32.lib']
    command('link-source', [args.linker, '/dll', '/noentry', '/subsystem:windows,6.00',
        *options, '/def:lab.def', '/out:m1136_native_ui_lab.ds', '/implib:lab.lib',
        '/map:source.map', *[s+'.obj' for s in objects], *libs], link=True)
    command('link-client', [args.linker, '/subsystem:console,6.00', *options,
        '/entry:lab_native_ui_main', '/out:m1136_native_ui_test.exe', '/map:client.map',
        'test_twain_native_ui_windows.obj', *libs], link=True)
    artifacts = {name: {'bytes': (work/name).stat().st_size,
        'sha256': hashlib.sha256((work/name).read_bytes()).hexdigest()}
        for name in ('m1136_native_ui_lab.ds', 'm1136_native_ui_test.exe')}
    result = {'result': 'cross-built-not-executed', 'arch': args.arch,
        'production_units': len(STEMS), 'artifacts': artifacts,
        'sources': {n: hashlib.sha256((work/n).read_bytes()).hexdigest() for n in sorted(sources)},
        'pe_executions': 0, 'physical_transport': False, 'production_async': False,
        'dsm_loader': False, 'driver_complete': False, 'commands': commands}
    (work/'build-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'arch': args.arch, 'artifacts': artifacts, 'pe_executions': 0}))


if __name__ == '__main__':
    main()
