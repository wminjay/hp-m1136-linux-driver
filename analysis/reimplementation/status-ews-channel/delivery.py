"""Package native default EWS/status sources and rebuild six Windows PEs."""
from pathlib import Path,PurePosixPath
import ast,hashlib,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.build_status_gui_win32 import SOURCES
def read(path):return json.loads(path.read_text())
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    modules=('test_status_message','test_status_message_win32','test_status_runtime','test_status_runtime_win32','test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32','test_status_ews','test_status_ews_linux','test_status_ews_win32')
    names=tuple('driver_reimplementation/native/'+n for n in (*SOURCES,'status_ews_linux.h','status_ews_linux.c','device_usb_linux.h','device_usb_linux.c'))+tuple(m+x for m in modules for x in ('.c','.py'))+('test_status_gui_windows.c','test_status_gui_layout.c','tools/build_status_gui_win32.py','test_status_controller_fakes.h','test_status_gui_fakes.h','analysis/focused/fixtures/captured-consumables-http.bin','analysis/focused/fixtures/status-ews-serial-request.bin','analysis/focused/fixtures/status-ews-cancel-request.bin','device_protocol.py','driver_reimplementation/management_protocol.py','test_status_ews_win32_fakes.h')
    payload={'source/'+n:(ROOT/n).read_bytes() for n in names}
    payload['source/BUILD.md']=(HERE/'BUILD.md').read_bytes()
    payload['source/GPL-2.0.txt']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    for arch in ('x86','x64'):
        build=read(HERE/('windows-'+arch)/'build-result.json')
        for n in build['artifacts']:payload['windows/'+arch+'/'+n]=(HERE/('windows-'+arch)/n).read_bytes()
        payload['evidence/'+arch+'-build.json']=(HERE/('windows-'+arch)/'build-result.json').read_bytes()
    for n in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json','integrity-repair.json'):
        payload['evidence/'+n]=(HERE/n).read_bytes()
    pins={n:sha((ROOT/n).read_bytes()) for n in names}
    payload['evidence/source-pins.json']=(json.dumps(pins,indent=2)+'\n').encode()
    manifest=dict(profile='status-native-EWS-channel-partial-unregistered',
        files={n:dict(bytes=len(b),sha256=sha(b)) for n,b in sorted(payload.items())},
        provisional_C_ABI=True,original_CPP_ABI=False,GUI=True,standalone_application=True,launcher=False,
        Windows_EWS_channel_binding=True,kernel_reimplementation=False,physical_cancellation=False,pe_executions=0,physical_printing=False,driver_complete=False)
    payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
    archive=HERE/'m1136-status-ews-channel-partial.zip'
    with archive.open('xb') as stream,zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(payload.items()):
            info=zipfile.ZipInfo(n,(2026,11,27,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=0o100600<<16;z.writestr(info,b,compresslevel=9)
    package=dict(path=str(archive.relative_to(ROOT)),bytes=archive.stat().st_size,
                 sha256=sha(archive.read_bytes()),files=len(payload),source_files=len(names)+2,
                 pe_files=6,pe_executions=0,driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    (HERE/'package-result.json').write_text(json.dumps(package,indent=2)+'\n')
    work=HERE/'source-only-rebuild';work.mkdir(mode=0o700);expected={}
    with zipfile.ZipFile(archive) as z:
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            path=PurePosixPath(n);assert not path.is_absolute() and '..' not in path.parts
            if n.startswith('source/'):
                p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
                if n.endswith('.py'):ast.parse(b)
            elif n.startswith('windows/'):expected[n]=b
    commands=[];artifacts=[]
    def run(label,argv):
        argv=list(map(str,argv));r=subprocess.run(argv,cwd=work/'source',stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=120)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,argv=argv,wait=r.returncode));assert not r.returncode,r.stderr.decode()
    for arch in ('x86','x64'):
        build=read(HERE/('windows-'+arch)/'build-result.json')
        clang=build['commands'][0]['argv'][0]
        dlltool=next(c['argv'][0] for c in build['commands'] if c['label']=='imports-kernel32')
        linker=next(c['argv'][0] for c in build['commands'] if c['label']=='link-dll')
        run(arch,[sys.executable,'-B',work/'source/tools/build_status_gui_win32.py',
            '--arch',arch,'--output',work/arch,'--clang',clang,'--dlltool',dlltool,'--linker',linker,
            '--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'])
        for name in build['artifacts']:
            b=(work/arch/name).read_bytes();assert b==expected['windows/'+arch+'/'+name]
            artifacts.append(dict(arch=arch,name=name,bytes=len(b),sha256=sha(b),byte_identical=True))
    run('host-status',[sys.executable,'-B','-m','unittest','-v','test_status_message','test_status_message_win32','test_status_runtime','test_status_runtime_win32','test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32','test_status_ews','test_status_ews_linux','test_status_ews_win32'])
    result=dict(result='six-status-native-EWS-PEs-byte-identical-from-packaged-source',archive_sha256=package['sha256'],
                artifacts=artifacts,commands=commands,host_status_checks=22,pe_executions=0,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(package=package,rebuilds=len(artifacts),host_status_checks=22)))
if __name__=='__main__':main()
