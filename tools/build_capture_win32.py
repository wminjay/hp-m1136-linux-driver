"""Cross-build the bound partial x86/x64 TWAIN source; never execute/install it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('scanner_acquire.h', 'scanner_acquire.c', 'scanner_capture_win32.h', 'scanner_capture_win32.c',
           'scanner_usb_win32.h', 'scanner_usb_win32.c', 'scanner_win32_api.h',
           'twain_core.h', 'twain_core.c', 'twain_scan_settings.h', 'twain_scan_settings.c', 'twain_dib.h', 'twain_dib.c', 'twain_file.h', 'twain_file.c', 'twain_bmp.h', 'twain_bmp.c', 'twain_file_win32.h', 'twain_file_win32.c', 'twain_file_kernel32.def', 'twain_capture_win32.c', 'twain_capture_win32.def',
           'scanner_kernel32.def', 'scanner_setupapi.def','scanner_advapi32.def', 'twain_kernel32.def')
SOURCES += ('scan_indexed_frame.h','scan_indexed_frame.c','scan_adaptive.h','scan_adaptive.c','scan_indexed.h','scan_indexed.c')
SOURCES += ('twain_events_win32.h','twain_events_win32.c')
SOURCES += ('twain_async_win32.h','twain_async_win32.c')
SOURCES += ('twain_stream_win32.h','twain_stream_win32.c','twain_publication.h','twain_publication.c')
SOURCES += ('twain_progress_win32.h','twain_progress_win32_api.h','twain_progress_win32.c')
SOURCES += ('twain_settings_win32.h','twain_settings_win32_api.h','twain_settings_win32.c','twain_preview.h','twain_preview.c','scan_shrink.h','scan_shrink.c')
SOURCES += ('twain_selection.h','twain_selection.c')
SOURCES += ('scan_orientation.h','scan_orientation.c')
SOURCES += ('scan_preview_edit.h','scan_preview_edit.c')
SOURCES += ('scan_edit_order.h',)
SOURCES += ('scan_color_edit.h','scan_color_edit.c')
SOURCES += ('scan_saturation.h','scan_saturation.c','scan_edit_color.h','scan_edit_color.c')
SOURCES += ('scan_edit_pipeline.h','scan_edit_pipeline.c','scan_sharpen.h','scan_sharpen.c','scan_sharpen_indexed.h','scan_sharpen_indexed.c')
SOURCES += ('scan_preview_sharpen.h','scan_preview_sharpen.c')
SOURCES += ('scan_output_scale.h',)
SOURCES += ('twain_dimensions.h','twain_dimensions.c')
SOURCES += ('twain_size_edit.h','twain_size_edit.c','twain_number.h','twain_number.c','twain_number_powers.h')
SOURCES += ('scan_crop.h','scan_crop.c')
SOURCES += ('scan_image_list.h','scan_image_list.c')
SOURCES += ('scan_image_edits.h','scan_image_edits.c')
SOURCES += ('twain_settings_transition.h',)
SOURCES += ('twain_resample.h', 'twain_resample.c', 'twain_color.h', 'twain_color.c', 'scan_contrast.h', 'scan_contrast.c', 'twain_palette.h', 'twain_palette_win32.h', 'twain_palette_win32.c', 'twain_palette_gdi32.def')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--arch', choices=('x86', 'x64'), default='x86')
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    if any(not p.is_absolute() for p in (args.clang, args.dlltool, args.linker)):
        raise ValueError('Explicit absolute tool paths required')
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name in SOURCES:
        (work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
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
            raise RuntimeError(label+': '+result.stderr.decode(errors='replace')[:1800])

    x86 = args.arch == 'x86'
    target = 'i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    machine = 'i386' if x86 else 'i386:x86-64'
    flags = [args.clang, '--target='+target, '-std=c11', '-Wall', '-Wextra', '-Werror',
             '-O2', '-ffp-contract=off', '-ffreestanding', *(['-mno-sse', '-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),
             '-fno-builtin', '-fno-stack-protector', '-fno-ident', '-c']
    stems = ('scanner_acquire', 'scanner_capture_win32', 'scanner_usb_win32', 'twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file', 'twain_bmp', 'twain_file_win32', 'twain_capture_win32')
    stems += ('scan_indexed_frame','scan_adaptive','scan_indexed')
    stems += ('twain_events_win32',)
    stems += ('twain_async_win32',)
    stems += ('twain_stream_win32','twain_publication')
    stems += ('twain_progress_win32',)
    stems += ('twain_settings_win32','twain_preview','scan_shrink')
    stems += ('twain_selection',)
    stems += ('scan_orientation',)
    stems += ('scan_color_edit',)
    stems += ('scan_saturation','scan_edit_color')
    stems += ('scan_preview_edit',)
    stems += ('scan_edit_pipeline','scan_sharpen','scan_sharpen_indexed')
    stems += ('scan_preview_sharpen',)
    stems += ('twain_dimensions',)
    stems += ('twain_size_edit','twain_number')
    stems += ('scan_crop',)
    stems += ('scan_image_list',)
    stems += ('scan_image_edits',)
    stems += ('twain_resample', 'twain_color', 'scan_contrast', 'twain_palette_win32')
    for stem in stems:
        command('compile-'+stem, flags+[stem+'.c', '-o', stem+'.obj'])
    kernel = set()
    for name in ('scanner_kernel32.def', 'twain_kernel32.def', 'twain_file_kernel32.def'):
        kernel.update(line.strip() for line in (work/name).read_text().splitlines() if '@' in line)
    kernel.add('GetTickCount@0')
    kernel.update(('InitializeCriticalSectionAndSpinCount@8','EnterCriticalSection@4','LeaveCriticalSection@4','DeleteCriticalSection@4'))
    kernel.add('GetStringTypeW@16')
    if not x86:
        kernel = {name.split('@')[0] for name in kernel}
    (work/'capture-kernel.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+name+'\n' for name in sorted(kernel)))
    user = ('IsWindow@4','PostMessageW@16','GetDC@4','ReleaseDC@8','CreateDialogIndirectParamW@20','DestroyWindow@4','ShowWindow@8','IsWindowVisible@4','SetActiveWindow@4','IsDialogMessageW@8','SendDlgItemMessageW@20','SetDlgItemTextW@12','PeekMessageW@20','TranslateMessage@4','DispatchMessageW@4')
    user += ('GetDlgItem@8','GetClientRect@8','EnableWindow@8','SetTimer@16','KillTimer@8','GetKeyState@4','InvalidateRect@12','GetDlgItemInt@16','SetDlgItemInt@16','FillRect@12')
    user += ('SetCapture@4','GetCapture@0','ReleaseCapture@0','GetDlgItemTextW@16','DrawFocusRect@8','LoadCursorW@8','SetCursor@4','SetFocus@4')
    user += ('GetWindowTextLengthW@4',)
    user += ('MessageBoxW@16',)
    user += (('SetWindowLongW@12' if x86 else 'SetWindowLongPtrW@12'),)
    if not x86:user=tuple(name.split('@')[0] for name in user)
    (work/'capture-user.def').write_text('LIBRARY USER32.dll\nEXPORTS\n'+''.join('    '+name+'\n' for name in user))
    common=('InitCommonControlsEx@4','SetWindowSubclass@16','RemoveWindowSubclass@12','DefSubclassProc@16')
    (work/'capture-comctl.def').write_text('LIBRARY COMCTL32.dll\nEXPORTS\n'+''.join('    '+(n if x86 else n.split('@')[0])+'\n' for n in common))
    gdi32 = 'capture-gdi32.def'
    setupapi = 'scanner_setupapi.def'
    advapi32 = 'scanner_advapi32.def'
    gdi_lines=(work/'twain_palette_gdi32.def').read_text().splitlines();gdi_lines.extend(('    GetStockObject@4','    StretchDIBits@52'));(work/gdi32).write_text('\n'.join(gdi_lines)+'\n')
    exports = 'twain_capture_win32.def'
    if not x86:
        gdi32 = 'active-capture-gdi32.def'
        (work/gdi32).write_text('\n'.join(line.split('@')[0] for line in (work/'capture-gdi32.def').read_text().splitlines())+'\n')
        setupapi = 'active-scanner_setupapi.def'
        (work/setupapi).write_text('\n'.join(line.split('@')[0] for line in (work/'scanner_setupapi.def').read_text().splitlines())+'\n')
        advapi32 = 'active-scanner_advapi32.def'
        (work/advapi32).write_text('\n'.join(line.split('@')[0] for line in (work/'scanner_advapi32.def').read_text().splitlines())+'\n')
        exports = 'active-twain_capture_win32.def'
        (work/exports).write_text((work/'twain_capture_win32.def').read_text().replace('DS_Entry=_DS_Entry@20', 'DS_Entry'))
    for name, definition in [('kernel32', 'capture-kernel.def'), ('user32', 'capture-user.def'), ('setupapi', setupapi), ('advapi32', advapi32), ('gdi32', gdi32),('comctl32','capture-comctl.def')]:
        command('import-'+name, [args.dlltool, '-m', machine, *(['-k'] if x86 else []), '-d', definition, '-l', name+'.lib'])
    command('link', [args.linker, '/dll', '/noentry', '/nodefaultlib', '/machine:'+args.arch,
            '/subsystem:windows,'+('5.01' if x86 else '6.00'), *(['/safeseh'] if x86 else ['/highentropyva']), '/dynamicbase', '/nxcompat', '/Brepro', '/opt:ref', '/opt:icf',
            '/def:'+exports, '/out:m1136_twain_capture_partial.ds', '/implib:m1136_twain_capture_partial.lib', '/map:private-symbols.map',
            *[stem+'.obj' for stem in stems], 'kernel32.lib', 'user32.lib', 'setupapi.lib', 'advapi32.lib', 'gdi32.lib','comctl32.lib'], link=True)
    binary = (work/'m1136_twain_capture_partial.ds').read_bytes()
    result = {'result': 'bound-partial-twain-'+args.arch+'-cross-built-not-executed', 'arch': args.arch, 'bytes': len(binary),
              'sha256': hashlib.sha256(binary).hexdigest(),
              'sources': {name: hashlib.sha256((work/name).read_bytes()).hexdigest() for name in SOURCES},
              'commands': commands, 'acquisition_callback_connected': True,
              'dsm_notification_connected': True, 'acquisition_is_synchronous': False, 'real_UI_connected': True,
              'settings_UI_connected': True, 'preview_UI_connected': True,
              'preview_selection_connected': True, 'physical_selection_controls_connected': True,
              'selection_geometry_scope': 'eight quarter-turn/mirror orientations and original aspect constraints; source X DPI for both axes; original one-pixel inset and signed rounding; only original zero-angle path preserves translated physical width/height',
              'quarter_turn_mirror_capture_connected': True, 'aspect_constraint_connected': True,
              'independent_compact_settings_layout': True, 'original_tabs_complete': False,
              'unedited_preview_snapshot': True, 'live_preview_brightness_contrast_type': True,
              'preview_BW_palette_and_indexed_RGB_branch': True, 'full_ordered_edits_complete': False,
              'counted_async_module_reference_guard': True,
              'native_modeless_progress_dialog_connected': True,
              'windows_profile': '11 choices 75..19200dpi BW1/Gray8/RGB24/Palette8 flatbed; physical <=1200dpi, higher DPI uses observed-dimension enlargement with conversion/brightness before enlargement and contrast after; default 150dpi RGB24; bounded ROI/transfer budgets',
              'pe_executions': 0, 'physical_scan_executed': False, 'driver_complete': False}
    (work/'build-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('sources', 'commands')}, indent=2))


if __name__ == '__main__':
    main()
