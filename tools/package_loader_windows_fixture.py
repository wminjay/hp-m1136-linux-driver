"""Package private synthetic Windows tests plus their complete build sources."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import zipfile
from tools.build_loader_win32 import ROOT,SOURCES
from tools.verify_loader_native_pe import verify


def package(fixture,native,output):
    fixture=Path(fixture);native=Path(native);files={}
    built=json.loads((native/'build-result.json').read_bytes());prepared=json.loads((fixture/'fixture-result.json').read_bytes())
    if built['result']!='cross-built-not-executed' or prepared['result']!='windows-fixture-built-not-run':raise ValueError('Build receipts required')
    if not all(c['returncode']==0 for c in built['commands']+prepared['commands']):raise ValueError('Failed build')
    for name,fact in prepared['artifacts'].items():
        if '/' in name or '\\' in name:raise ValueError('Flat artifact inventory')
        data=(fixture/name).read_bytes()
        if len(data)!=fact['bytes'] or hashlib.sha256(data).hexdigest()!=fact['sha256']:raise ValueError('Changed fixture artifact')
        files[name]=data
    if len(prepared['artifacts'])!=40 or files['m1136_loader_compat.dll']!=(native/'m1136_loader_compat.dll').read_bytes():
        raise ValueError('38 fixtures, client and matching partial DLL required')
    if verify(native/'m1136_loader_compat.dll')['dll_sha256']!=built['dll_sha256']:raise ValueError('Partial DLL receipt')
    for name in SOURCES:
        current=(ROOT/'driver_reimplementation/native'/name).read_bytes()
        if current!=(native/name).read_bytes() or hashlib.sha256(current).hexdigest()!=built['sources'][name]:raise ValueError('Compiled native source changed')
        files['source/driver_reimplementation/native/'+name]=current
    source_names=('test_loader_windows.c','test_loader_windows_fixture.c','driver_reimplementation/__init__.py',
        'driver_reimplementation/loader.py','driver_reimplementation/data/loader_manifest.json','driver_reimplementation/data/loader_unload_manifest.json',
        'tools/generate_loader_native.py','tools/build_loader_win32.py','tools/build_loader_windows_fixture.py','tools/verify_loader_native_pe.py')
    for name in source_names:files['source/'+name]=(ROOT/name).read_bytes()
    for name in ('test_loader_windows.c','test_loader_windows_fixture.c'):
        if files['source/'+name]!=(fixture/name).read_bytes():raise ValueError('Compiled client/fixture source changed')
    for path in sorted(fixture.glob('fixture-*.def')):files['source/generated/'+path.name]=path.read_bytes()
    files['source/generated/fixture_kernel32.def']=(fixture/'fixture_kernel32.def').read_bytes()
    files['source/build-native.json']=(native/'build-result.json').read_bytes()
    files['source/build-fixture.json']=(fixture/'fixture-result.json').read_bytes()
    files['source/requirements-dev.txt']=('pefile=='+version('pefile')+'\ncapstone=='+version('capstone')+'\n').encode()
    files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['READ-ME-FIRST.txt']=(fixture/'READ-ME-FIRST.txt').read_bytes()
    files['source/BUILD.md']=b'''# Independent loader fixture sources

The implementation and synthetic fixture sources are GPL-2.0-or-later. See ../COPYING.
No vendor DLL, SDK algorithm, Windows SDK, compiler or Python dependency binary is included.

Use Python 3, Clang targeting i686-pc-windows-msvc, llvm-dlltool and lld-link.
Run from this source directory; every output argument must name a fresh directory.

```text
python -m tools.build_loader_win32 --output /new/native --clang /tool/clang --dlltool /tool/llvm-dlltool --linker /tool/lld-link
python -m tools.build_loader_windows_fixture --output /new/fixtures --compat /new/native/m1136_loader_compat.dll --clang /tool/clang --dlltool /tool/llvm-dlltool --linker /tool/lld-link
```

Install requirements-dev.txt in a private Python environment for the fixture builder/PE inspection.
On macOS, --linker-library-path optionally sets DYLD_LIBRARY_PATH only for the linker subprocess.
The native DLL build uses only the standard Python library and recorded interface facts.
The fixture builder checks the product against recorded export facts without needing the proprietary DLL.
The separate PE verifier's default acquired-source audit requires the original source DLL;
--without-original performs the explicitly labelled recorded-surface check instead.

generated/ and build-*.json preserve the exact definitions and compiler/linker invocations used here.
These compile commands do not execute PE. Runtime Windows validation remains pending.
'''
    files['WINDOWS-RUN.md']=b'''# Synthetic lifecycle runtime test

Extract this whole archive into a separate Windows test directory. From that directory run:

```text
.\\test-loader-x86.exe
```

Expected: exit code 0 and JSON with result "passed", profile "synthetic-windows-x86-lifecycle".
The client checks named/ordinal entry aliases, repeated load/unload requests, report omissions,
OS module-reference release and the 908-byte vector scratch pair. It performs no device,
driver installation, service, registry, network or vendor SDK operation.

The 38 SDK-named DLLs are synthetic test fixtures. Keep them in this test directory;
they contain fake SDK functions and cannot replace the real SDK or a working driver.
The compatibility DLL implements only three lifecycle entry points. Windows execution has
not yet been performed; this archive is a prepared validation artifact, not a completed driver.
'''
    facts={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()) for name,data in files.items()}
    files['package-manifest.json']=(json.dumps(dict(schema='m1136-synthetic-loader-tests-v1',files=facts,
        pe_executions=0,windows_runtime_verified=False,driver_complete=False),indent=2)+'\n').encode()
    output=Path(output)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,data)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None or set(archive.namelist())!=set(files):raise ValueError('Archive content/CRC')
        if any(archive.read(name)!=data for name,data in files.items()):raise ValueError('Archive readback')
    result=dict(result='synthetic-windows-test-package-ready',path=str(output),files=len(files),
        bytes=output.stat().st_size,sha256=hashlib.sha256(output.read_bytes()).hexdigest(),pe_executions=0,driver_complete=False)
    with output.with_suffix('.json').open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('fixture','native','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();print(json.dumps(package(a.fixture,a.native,a.output),indent=2))


if __name__=='__main__':main()
