"""Build Windows probes for KMDF, Driver Store and isolated EWS binding."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker', 'sdk-include', 'crt-include'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--resource-compiler', type=Path)
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    args.output.mkdir()
    native = ROOT / 'driver_reimplementation/native'
    sources = [native / name for name in ('wdf_path.c', 'wdf_path_win32.c', 'wdf_version.c', 'wdf_version_win32.c',
                                         'wdf_preinstall.c', 'wdf_preinstall_win32.c', 'wdf_inf_win32.c',
                                         'wdf_selected_win32.c')]
    path_tests = [ROOT / name for name in ('test_wdf_path_win32.c', 'test_wdf_selected_win32.c')]
    store_source = native / 'wdf_store_win32.c'
    binding_source = ROOT / 'test_ews_binding_win32.c'
    usb_sources = [ROOT / 'test_ews_usb_win32.c', ROOT / 'test_ews_queue_topology_win32.c',
                   native / 'status_ews.c', native / 'status_ews_win32.c',
                   native / 'scanner_usb_win32.c', native / 'scanner_acquire.c',
                   native / 'scanner_capture_port_win32.c', ROOT / 'test_wia_usb_win32.c',
                   native / 'wia_acquire.c', native / 'wia_acquire_win32.c',
                   native / 'wia_properties.c', native / 'print_job.c',
                   native / 'language_monitor_base.c', native / 'language_monitor_stream.c',
                   native / 'language_monitor_pjl.c']
    include_flags = [part for path in (args.sdk_include / 'um', args.sdk_include / 'shared',
                                      args.crt_include, args.sdk_include / 'ucrt') for part in ('-isystem', path)]
    rc = args.resource_compiler or args.clang.with_name('llvm-rc')
    environment = os.environ.copy()
    if args.linker_library_path:
        environment['DYLD_LIBRARY_PATH'] = args.linker_library_path
    receipt = {}
    for arch, target, machine in (('x86', 'i686', 'i386'), ('x64', 'x86_64', 'i386:x86-64')):
        output = (args.output / arch).resolve()
        output.mkdir()
        imports = {'kernel32': {'GetWindowsDirectoryW': 8, 'GetLastError': 0, 'GetStdHandle': 4, 'WriteFile': 20,
                               'ExitProcess': 4, 'GetModuleFileNameW': 12, 'LoadLibraryExW': 12, 'FreeLibrary': 4,
                               'FindResourceW': 12, 'SizeofResource': 8, 'LoadResource': 8, 'LockResource': 4,
                               'CompareStringOrdinal': 20, 'VerSetConditionMask': 16, 'VerifyVersionInfoW': 16,
                               'CreateFileW': 28, 'ReadFile': 20, 'CloseHandle': 4, 'GetFileAttributesW': 4,
                               'GetCommandLineW': 0, 'LocalFree': 4, 'WideCharToMultiByte': 32,
                               'IsWow64Process': 8, 'GetCurrentProcess': 0, 'DeviceIoControl': 32,
                               'ResetEvent': 4, 'SetEvent': 4, 'CreateEventW': 16, 'GetOverlappedResultEx': 20,
                               'CancelIoEx': 8, 'WaitForSingleObject': 8, 'Sleep': 4, 'GetTickCount64': 0,
                               'LocalAlloc': 8, 'SetLastError': 4, 'CreateMutexExW': 16, 'GetCurrentThreadId': 0,
                               'CreateMutexW': 12, 'ReleaseMutex': 4,
                               'GetProcessHeap': 0, 'HeapAlloc': 12, 'HeapFree': 12,
                               'GetOverlappedResult': 16, 'CancelIo': 4, 'GetTickCount': 0},
                   'user32': {'LoadStringW': 16},
                   'ole32': {'CreateStreamOnHGlobal': 12, 'PropVariantClear': 4},
                   'oleaut32': {'SysAllocString': 4, 'SysFreeString': 4},
                   'shell32': {'CommandLineToArgvW': 8},
                   'cfgmgr32': {'CM_Locate_DevNodeW': 12, 'CM_Get_DevNode_Status': 16,
                                'CM_Get_Parent': 12, 'CM_Get_Child': 12, 'CM_Get_Sibling': 12,
                                'CM_Get_Device_IDW': 16},
                   'newdev': {'DiInstallDevice': 24},
                   'advapi32': {'OpenSCManagerW': 12, 'OpenServiceW': 12, 'QueryServiceStatusEx': 20,
                                'CloseServiceHandle': 4, 'RegGetValueW': 28, 'RegOpenKeyExW': 20,
                                'RegQueryValueExW': 24, 'RegCloseKey': 4,
                                'ConvertStringSecurityDescriptorToSecurityDescriptorW': 16},
                   'setupapi': {'SetupOpenInfFileW': 16, 'SetupCloseInfFile': 4,
                                'SetupDiGetActualSectionToInstallW': 24, 'SetupGetLineCountW': 8,
                                'SetupGetLineByIndexW': 16, 'SetupGetFieldCount': 4, 'SetupGetStringFieldW': 20,
                                'SetupDiGetSelectedDriverW': 12, 'SetupDiGetDriverInfoDetailW': 24,
                                'SetupDiCreateDeviceInfoList': 8, 'SetupDiDestroyDeviceInfoList': 4,
                                'SetupDiCreateDeviceInfoW': 28, 'SetupDiSetDeviceRegistryPropertyW': 20,
                                'SetupDiGetDeviceInstallParamsW': 12, 'SetupDiSetDeviceInstallParamsW': 12,
                                'SetupDiBuildDriverInfoList': 12, 'SetupDiDestroyDriverInfoList': 12,
                                'SetupDiEnumDriverInfoW': 20,
                                'SetupDiSetSelectedDriverW': 12, 'SetupCopyOEMInfW': 32,
                                'SetupGetInfDriverStoreLocationW': 24, 'SetupUninstallOEMInfW': 12,
                                'SetupDiGetDevicePropertyW': 32, 'SetupDiGetDeviceRegistryPropertyW': 28,
                                'SetupDiSetClassInstallParamsW': 16, 'SetupDiCallClassInstaller': 12,
                                'SetupDiGetClassDevsW': 16, 'SetupDiEnumDeviceInterfaces': 20,
                                'SetupDiGetDeviceInterfaceDetailW': 24, 'SetupDiOpenDeviceInfoW': 20,
                                'SetupDiOpenDevRegKey': 24}}
        commands, libraries = [], []
        for dll, exports in imports.items():
            definitions = output / (dll + '.def')
            definitions.write_text(f'LIBRARY {dll.upper()}.dll\nEXPORTS\n' +
                                   ''.join(f'{name}{f"@{size}" if arch == "x86" else ""}\n'
                                           for name, size in exports.items()))
            library = output / (dll + '.lib')
            libraries.append(library)
            commands.append([args.dlltool, '-m', machine, '-k', '-d', definitions, '-l', library])
        binding_tests = [binding_source] if arch == 'x86' else []
        objects = {source: output / (source.stem + '.obj')
                   for source in [*sources, *path_tests, store_source, *binding_tests, *usb_sources]}
        for source, obj in objects.items():
            commands.append([args.clang, f'--target={target}-pc-windows-msvc', '-std=c11', '-O2',
                             '-Wall', '-Wextra', '-Werror', '-ffreestanding', '-fno-builtin',
                             '-fno-stack-protector', '-I', native, *include_flags, '-c', source, '-o', obj])
        probe = output / f'wdf-path-{arch}.exe'
        store = output / f'wdf-store-{arch}.exe'
        usb = output / f'ews-usb-{arch}.exe'
        binaries = [(probe, 'mainCRTStartup', [*sources, *path_tests]),
                    (store, 'wdfStoreMain', [store_source, native / 'wdf_path.c']),
                    (usb, 'ewsUsbMain', usb_sources)]
        binding = output / 'ews-binding-x86.exe'
        if binding_tests:
            binaries.append((binding, 'ewsBindingMain', [*sources, *binding_tests]))
        links = [[args.linker, f'/machine:{arch}', '/subsystem:console', f'/entry:{entry}',
                  '/nodefaultlib', '/Brepro', f'/out:{exe}', *(objects[source] for source in inputs), *libraries]
                 for exe, entry, inputs in binaries]
        commands = [list(map(str, command)) for command in commands]
        links = [list(map(str, command)) for command in links]
        (output / 'commands.json').write_text(json.dumps([*commands, *links], indent=2) + '\n')
        for command in commands:
            subprocess.run(command, check=True, timeout=60)
        for command in links:
            subprocess.run(command, check=True, timeout=60, env=environment)
        receipt[arch] = {'probe': probe.name, 'sha256': hashlib.sha256(probe.read_bytes()).hexdigest(),
                         'store_probe': store.name, 'store_sha256': hashlib.sha256(store.read_bytes()).hexdigest(),
                         'usb_probe': usb.name, 'usb_sha256': hashlib.sha256(usb.read_bytes()).hexdigest()}
        if binding_tests:
            receipt[arch].update(binding_probe=binding.name, binding_sha256=hashlib.sha256(binding.read_bytes()).hexdigest())
    fixtures = (args.output / 'fixtures').resolve()
    fixtures.mkdir()
    receipt['fixtures'] = {}
    for name, text, binary in (('binary', 'unparseable', (1, 9, 7600)),
                                ('agree', '1.11', (1, 11, 9200)), ('text', '1.13', ()),
                                ('conflict', '1.12', (1, 9, 7600)), ('short', None, (1, 9))):
        source = fixtures / f'version-{name}.rc'
        source.write_text((f'STRINGTABLE\nBEGIN\n100 "{text}"\nEND\n' if text else '') +
                          ('KMDF_VERSION_RC RCDATA\nBEGIN\n' + ', '.join(f'{n}L' for n in binary) + '\nEND\n'
                           if binary else ''))
        resource, dll = source.with_suffix('.res'), source.with_suffix('.dll')
        subprocess.run([rc, '/fo', resource, source], check=True, timeout=60)
        subprocess.run([args.linker, '/dll', '/noentry', '/machine:x86', '/nodefaultlib', '/Brepro',
                        f'/out:{dll}', resource], check=True, timeout=60, env=environment)
        receipt['fixtures'][dll.name] = hashlib.sha256(dll.read_bytes()).hexdigest()
    base_inf = '[Version]\nSignature="$Windows NT$"\n[Demo.NT]\n'
    for name, sections in {
        'decorated': ('[Demo.NTx86]\n[Demo.NTamd64]\n'
                      '[Demo.NT.Wdf]\nKmdfService=mvusbews,Generic\n'
                      '[Demo.NTx86.Wdf]\nKmdfService=other,Unused\nKmdfService=%svc%,X86\n'
                      '[Demo.NTamd64.Wdf]\nKmdfService=%svc%,X64\n'
                      '[Generic]\nKmdfLibraryVersion=1.1\n[X86]\nKmdfLibraryVersion=1.9\n'
                      '[X64]\nKmdfLibraryVersion="1.11"\n[Strings]\nsvc="mvusbews"\n'),
        'duplicate': '[Demo.NT.Wdf]\nKmdfService=mvusbews,A\nKmdfService=MVUSBEWS,B\n',
        'ambiguous': ('[Demo.NT.Wdf]\nKmdfService=mvusbews,A\n[A]\n'
                      'KmdfLibraryVersion=1.9\nKmdfLibraryVersion=1.11\n'),
        'bad-version': '[Demo.NT.Wdf]\nKmdfService=mvusbews,A\n[A]\nKmdfLibraryVersion=1.9.7600\n',
        'wrong-service': '[Demo.NT.Wdf]\nKmdfService=other,A\n[A]\nKmdfLibraryVersion=1.9\n',
    }.items():
        path = fixtures / f'km-{name}.inf'
        path.write_bytes((base_inf + sections).replace('\n', '\r\n').encode('ascii'))
        receipt['fixtures'][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt['sources'] = {source.name: hashlib.sha256(source.read_bytes()).hexdigest()
                          for source in [*sources, *path_tests, store_source, binding_source, *usb_sources,
                                         native / 'status_ews.h',
                                         native / 'wdf_path.h', native / 'wdf_version.h',
                                         native / 'wdf_preinstall.h']}
    (args.output / 'build-result.json').write_text(json.dumps(receipt, indent=2) + '\n')


if __name__ == '__main__':
    main()
