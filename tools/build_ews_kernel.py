"""Cross-build an unvalidated x86/x64 KMDF EWS candidate; never install/run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'wdk', 'sdk', 'clang', 'linker'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--linker-library-path')
    p.add_argument('--arch', choices=('x86', 'x64'), default='x64')
    p.add_argument('--minimum-windows', choices=('7', '10'), default='10')
    p.add_argument('--kit-version', default='10.0.26100.0')
    p.add_argument('--sdk-version', help='Defaults to --kit-version')
    a = p.parse_args()
    for name in ('wdk', 'sdk', 'clang', 'linker'):
        if not getattr(a, name).is_absolute():
            raise ValueError('Absolute input paths required: ' + name)
    work = a.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    source = ROOT / 'driver_reimplementation/kernel/ews.c'
    inf_source = source.with_name('m1136ews.inf')
    (work / 'ews.c').write_bytes(source.read_bytes())
    w = a.wdk / 'c'
    sdk = a.sdk / 'c/Include' / (a.sdk_version or a.kit_version)
    km = w / 'Include' / a.kit_version / 'km'
    legacy = a.minimum_windows == '7'
    minor = 9 if legacy else 15
    wdf = w / ('Include/wdf/kmdf/1.' + str(minor))
    platform_libs = 'win7' if legacy else a.kit_version
    libraries = [w / ('Lib/' + n) for n in (
        f'wdf/kmdf/{a.arch}/1.{minor}/wdfdriverentry.lib',
        f'wdf/kmdf/{a.arch}/1.{minor}/wdfldr.lib',
        f'{platform_libs}/km/{a.arch}/ntoskrnl.lib',
        f'{platform_libs}/km/{a.arch}/BufferOverflowK.lib')]
    if a.arch == 'x86':
        libraries.append(w / f'Lib/{platform_libs}/km/x86/hal.lib')
    for path in (km, sdk/'shared', sdk/'ucrt', wdf, *libraries):
        if not path.exists():
            raise ValueError('Missing target-kit input: ' + str(path))
    records = []

    def run(label, args, link=False):
        args = list(map(str, args))
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
        if link and a.linker_library_path:
            env['DYLD_LIBRARY_PATH'] = a.linker_library_path
        r = subprocess.run(args, cwd=work, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, close_fds=True, timeout=120)
        for stream in ('stdout', 'stderr'):
            (work / (label + '.' + stream)).write_bytes(getattr(r, stream))
        records.append(dict(label=label, argv=args, wait=r.returncode))
        (work / 'commands.json').write_text(json.dumps(records, indent=2) + '\n')
        if r.returncode:
            raise RuntimeError(label + ': ' + r.stderr.decode(errors='replace')[:3000])

    target = 'x86_64' if a.arch == 'x64' else 'i686'
    flags = [a.clang, '--target=' + target + '-pc-windows-msvc', '-std=c11',
             '-fms-extensions', '-fms-compatibility', '-Wall', '-Wextra', '-Werror',
             '-Wno-unknown-pragmas', '-Wno-deprecated-declarations', '-Wno-pragma-pack',
             '-O2', '-ffreestanding', '-fno-ident', '-fno-builtin',
             '-fstack-protector-strong']
    if a.arch == 'x64':
        flags += ['-mno-red-zone']
        if a.kit_version == '10.0.19041.0':
            # The older header inlines __readcr8, which clang 20 does not lower.
            flags += ['-DEWS_CLANG_LEGACY_IRQL=1']
    else:
        # Match the WDK x86 /Gz ABI for kernel APIs, DriverEntry and callbacks.
        flags += ['-Xclang', '-fdefault-calling-conv=stdcall']
    flags += ['-mno-sse', '-mno-sse2', '-funwind-tables', '-D_KERNEL_MODE=1',
              '-D_AMD64_=1' if a.arch == 'x64' else '-D_X86_=1',
              '-DNTDDI_VERSION=0x06010000' if legacy else '-DNTDDI_VERSION=0x0A000000',
              '-D_WIN32_WINNT=0x0601' if legacy else '-D_WIN32_WINNT=0x0A00',
              '-DKMDF_VERSION_MAJOR=1', '-DKMDF_VERSION_MINOR=' + str(minor)]
    for path in (km, km / 'crt', sdk / 'shared', sdk / 'ucrt', wdf):
        flags += ['-isystem', path]
    run('compile', [*flags, '-MD', '-MF', 'compile.d', '-c', 'ews.c', '-o', 'ews.obj'])
    run('analyze', [*flags, '--analyze', '-Xanalyzer', '-analyzer-output=text', 'ews.c'])
    subsystem = '6.01' if legacy else '10.00'
    os_version = '6.1' if legacy else '10.0'
    run('link', [a.linker, '/driver', '/subsystem:native,' + subsystem, '/osversion:' + os_version,
                 '/entry:FxDriverEntry', '/nodefaultlib', '/machine:' + a.arch,
                 '/dynamicbase', '/nxcompat',
                 '/highentropyva' if a.arch == 'x64' else '/safeseh', '/tsaware:no',
                 '/Brepro', '/release', '/incremental:no', '/opt:ref', '/opt:icf',
                 '/map:driver.map', '/out:m1136_ews_candidate.sys', 'ews.obj', *libraries], True)
    binary = (work / 'm1136_ews_candidate.sys').read_bytes()
    inf = inf_source.read_text()
    decoration = ('NTamd64' if a.arch == 'x64' else 'NTx86') + ('.6.1' if legacy else '.10.0')
    assert inf.count('Models,NTamd64.10.0') == 1 and inf.count('[Models.NTamd64.10.0]') == 1
    assert inf.count('KmdfLibraryVersion=1.15') == 1
    inf = inf.replace('Models,NTamd64.10.0', 'Models,' + decoration)
    inf = inf.replace('[Models.NTamd64.10.0]', '[Models.' + decoration + ']')
    inf = inf.replace('KmdfLibraryVersion=1.15', 'KmdfLibraryVersion=1.' + str(minor))
    (work/'m1136ews.inf').write_text(inf)
    dependencies = shlex.split((work/'compile.d').read_text().replace('\\\n', ' '))[1:]
    headers = [Path(name) for name in dependencies if name != 'ews.c']
    inputs = [source, inf_source, Path(__file__).resolve(), *libraries, *headers]
    manifest = dict(
        status='cross-built-unvalidated-kernel-candidate', architecture=a.arch,
        minimum_windows=a.minimum_windows, kmdf='1.' + str(minor),
        kit_version=a.kit_version, sdk_version=a.sdk_version or a.kit_version,
        compiled_headers=len(headers), original_binary_kmdf='1.5.6000',
        original_installer_kmdf='1.9', kernel_loads=0, windows_executions=0,
        usb_transfers=0, signed=False, driver_complete=False,
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        binary=dict(bytes=len(binary), sha256=hashlib.sha256(binary).hexdigest()),
        inf=dict(bytes=(work/'m1136ews.inf').stat().st_size,
                 sha256=hashlib.sha256((work/'m1136ews.inf').read_bytes()).hexdigest(),
                 decoration=decoration, catalog_created=False, installed=False),
        inputs={str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs},
        commands=records)
    (work / 'build-result.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k: v for k, v in manifest.items() if k not in ('commands', 'inputs')}))


if __name__ == '__main__':
    main()
