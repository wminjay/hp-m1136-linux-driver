"""Prepare 38 synthetic DLLs and a Windows x86 lifecycle client; never run PE.

These private test files are not SDK algorithms, an installable driver or a
replacement vendor package. All files go into a fresh exclusive directory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from driver_reimplementation.loader import load_manifest
from tools.build_loader_win32 import ROOT
from tools.verify_loader_native_pe import verify


def build(output,compat,clang,dlltool,linker,linker_library_path=None):
    # Interface facts and product structure suffice for independent fixture
    # builds. Re-auditing the acquired binary is a separate optional tool action.
    checked=verify(compat,acquired_source=False);manifest=load_manifest();output=Path(output).absolute();output.mkdir(mode=0o700,parents=False,exist_ok=False)
    commands=[];env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
    def command(label,args,link=False):
        child_env=dict(env)
        if link and linker_library_path:child_env['DYLD_LIBRARY_PATH']=linker_library_path
        args=list(map(str,args));r=subprocess.run(args,cwd=output,env=child_env,stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,timeout=90)
        (output/(label+'.stdout')).write_bytes(r.stdout);(output/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,args=args,returncode=r.returncode))
        (output/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+' failed: '+r.stderr.decode('ascii','replace')[:1000])
    for name in ('test_loader_windows.c','test_loader_windows_fixture.c'):(output/name).write_bytes((ROOT/name).read_bytes())
    shutil.copyfile(compat,output/'m1136_loader_compat.dll')
    flags=[clang,'--target=i686-pc-windows-msvc','-std=c11','-Wall','-Wextra','-Werror','-O2',
        '-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    expected=0
    for library in manifest.libraries:expected|=library.reported_mask
    command('compile-fixture',flags+['test_loader_windows_fixture.c','-o','fixture.obj'])
    command('compile-client',flags+['-DM1136_EXPECTED_MASK=0x%xu'%expected,'test_loader_windows.c','-o','client.obj'])
    kernel='LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+name+'\n' for name in
        ('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','GetModuleHandleW@4','GetStdHandle@4','WriteFile@20','ExitProcess@4'))
    (output/'fixture_kernel32.def').write_text(kernel)
    command('kernel-import',[dlltool,'-m','i386','-k','-d','fixture_kernel32.def','-l','fixture_kernel32.lib'])
    groups={row.handle_slot:{} for row in manifest.libraries}
    for row in manifest.libraries:
        for binding in row.bindings:groups[binding.source_handle][binding.export]=None
    for i,row in enumerate(manifest.libraries):
        exports=groups[row.handle_slot]
        lines=['LIBRARY '+row.name,'EXPORTS','    M1136FixtureCounters=m1136_fixture_counts']
        for export in sorted((v for v in exports if type(v) is int)):
            lines.append('    M1136Ordinal%d=m1136_fixture_stub @%d NONAME'%(export,export))
        for export in sorted((v for v in exports if type(v) is str)):
            target={'L_VecInit':'_m1136_fixture_init@4','L_VecFree':'_m1136_fixture_free@4'}.get(export,'m1136_fixture_stub')
            lines.append('    '+json.dumps(export)+'='+target)
        definition='fixture-%02d.def'%i;(output/definition).write_text('\n'.join(lines)+'\n')
        command('link-fixture-%02d'%i,[linker,'/dll','/noentry','/nodefaultlib','/machine:x86','/subsystem:windows,5.01',
            '/dynamicbase','/nxcompat','/safeseh','/Brepro','/def:'+definition,'/out:'+row.name,
            '/implib:fixture-%02d.lib'%i,'fixture.obj'],link=True)
    command('link-client',[linker,'/nodefaultlib','/machine:x86','/subsystem:console,5.01','/entry:m1136_fixture_main',
        '/dynamicbase','/nxcompat','/safeseh','/Brepro','/out:test-loader-x86.exe','client.obj','fixture_kernel32.lib'],link=True)
    note=('SYNTHETIC TEST DIRECTORY ONLY. These 38 DLLs contain fake SDK functions.\n'
          'Do not copy them into a real application, vendor directory or Windows system directory.\n'
          'No printer access, service, registry, installer or network operation is present.\n'
          'In an isolated Windows x86/x64 test environment, run test-loader-x86.exe from this directory.\n'
          'Exit 0 plus the passed JSON is the expected result. Exit 1/2 is failure.\n'
          'The lifecycle DLL has only three original entry points; no SDK algorithms are implemented.\n'
          'Windows runtime execution is still pending.\n')
    (output/'READ-ME-FIRST.txt').write_text(note)
    artifacts={name:dict(bytes=(output/name).stat().st_size,sha256=hashlib.sha256((output/name).read_bytes()).hexdigest())
        for name in [row.name for row in manifest.libraries]+['test-loader-x86.exe','m1136_loader_compat.dll']}
    result=dict(result='windows-fixture-built-not-run',fixture_dlls=38,expected_report_mask=hex(expected),
        artifacts=artifacts,compat_verification=checked,commands=commands,pe_executions=0,
        fixture_sdk_algorithms=False,windows_runtime_verified=False)
    (output/'fixture-result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','compat','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--linker-library-path');a=p.parse_args()
    r=build(a.output,a.compat,a.clang,a.dlltool,a.linker,a.linker_library_path)
    print(json.dumps({k:r[k] for k in ('result','fixture_dlls','expected_report_mask','pe_executions')},indent=2))


if __name__=='__main__':main()
