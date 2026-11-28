"""Package this printing increment and rebuild from source-only extraction."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    work=HERE/'delivery-01';work.mkdir(exist_ok=False)
    names={'driver_reimplementation/native/'+n for n in ('print_job.c','print_job.h','print_job_tables.h')}
    names.update(('test_print_job_cases.c','test_print_job_cases.h','test_print_job_native.c',
                  'test_print_job_native.py','test_print_job_windows.c','test_print_atmove.py'))
    names.update('tools/'+n for n in ('build_print_job_win32.py','print_job_reference.c'))
    names.update('driver_reimplementation/'+n+'.py' for n in ('__init__','print_jbig','print_jbig_tables',
        'print_jbig_tpb','print_jbig_at','print_job','print_copies','print_zjs','print_render'))
    names.update('analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig/'+n for n in ('jbig.h','jbig_ar.c','jbig_ar.h'))
    names.update(('analysis/reimplementation/print-atmove/reference-patched/jbig.c',
        'analysis/reimplementation/print-atmove/REPORT.md','driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
        'analysis/reimplementation/print-native-job/BUILD.md'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=files['driver_reimplementation/licenses/JBIG-GPL-2.0.txt']
    files['README.md']=b'Partial native mono/simplex print-job core, not a Windows printer driver. Read analysis/reimplementation/print-native-job/BUILD.md. No device submission, printer data or compiled binary is included. Synthetic source verification runs locally. Public JBIG reference retains the reviewed two boundary guards documented in print-atmove/REPORT.md. GPL2orLater adaptation, not clean-room.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-native-print-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,11,28,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            z.writestr(info,data)
    source=work/'source-only';source.mkdir()
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            path=source/name;assert path.resolve().is_relative_to(source.resolve())
            assert not name.endswith(('.dll','.exe','.obj','.lib','.bin','.sys'))
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(z.read(name))
    def run(label,argv):
        p=subprocess.run(list(map(str,argv)),cwd=source,capture_output=True,stdin=subprocess.DEVNULL,timeout=180)
        (work/(label+'.stdout')).write_bytes(p.stdout);(work/(label+'.stderr')).write_bytes(p.stderr)
        assert not p.returncode and not p.stderr,(label,p.returncode,p.stderr.decode(errors='replace')[:1500])
    run('host-isolated',[sys.executable,'-s','-E','-B','test_print_job_native.py','--output',work/'host-isolated'])
    rebuilt=json.loads((work/'host-isolated/validation.json').read_text())
    host_result=json.loads((HERE/'host-03/validation.json').read_text())
    assert rebuilt==host_result
    options=['--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
        '--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
        '--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
        '--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']
    builds={}
    for arch in ('x86','x64'):
        dest=work/('windows-'+arch)
        run('windows-'+arch,[sys.executable,'tools/build_print_job_win32.py','--arch',arch,'--output',dest,*options])
        rebuilt=json.loads((dest/'build-result.json').read_text())
        original=json.loads((HERE/('windows-'+arch+'-03/build-result.json')).read_text())
        assert rebuilt==original
        for name,wanted in original['artifacts'].items():assert pin((dest/name).read_bytes())==wanted
        builds[arch]=rebuilt['artifacts']
    for n in names:assert (ROOT/n).read_bytes()==files[n]==(source/n).read_bytes()
    result=dict(result='passed-source-only-rebuild',source_archive=str(archive.relative_to(ROOT)),
        archive_pin=pin(archive.read_bytes()),source_files=len(files),
        fixture_sha256=host_result['fixture_sha256'],
        host_cases=362,host_variants=2,reference_images=306,PEs_rebuilt=4,artifacts=builds,PE_executions_by_delivery=0)
    (HERE/'delivery-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
