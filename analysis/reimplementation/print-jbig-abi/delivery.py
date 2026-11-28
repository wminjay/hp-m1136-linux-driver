"""Deliver C sources/synthetic fixtures and rebuild eight PEs in isolation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    sys.path.insert(0,str(ROOT))
    from tools.build_print_job_win32 import NATIVE,TEST,JBIG_NATIVE,JBIG_TEST
    work=HERE/'delivery-01';work.mkdir(exist_ok=False)
    names={'driver_reimplementation/native/'+n for n in (*NATIVE,*JBIG_NATIVE)}
    names.update((*TEST,*JBIG_TEST,'test_print_jbig_memory.c','test_print_jbig_native.c',
                  'test_print_jbig_lifecycle.c','test_print_job_native.c','tools/build_print_job_win32.py',
                  'driver_reimplementation/licenses/JBIG-GPL-2.0.txt','analysis/reimplementation/print-jbig-abi/BUILD.md'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['fixtures/stream.bin']=(HERE/'host-05/cases.bin').read_bytes()
    files['fixtures/job.bin']=(HERE/'job-regression-02/cases.bin').read_bytes()
    files['COPYING']=files['driver_reimplementation/licenses/JBIG-GPL-2.0.txt']
    files['README.md']=b'Partial M1136 two-line GC streaming boundary and native mono job core. C sources and synthetic fixtures only; no HP DLL or executable. Read analysis/reimplementation/print-jbig-abi/BUILD.md. No full GC/DDI/spooler/device acceptance. The stream fixture reflects67 original CPU-observation cases plus8 bounded rejections; it is not a complete original-mode oracle.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-jbig-stream-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(files.items()):
            info=zipfile.ZipInfo(n,(2026,11,28,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;z.writestr(info,b)
    source=work/'source-only';source.mkdir()
    with zipfile.ZipFile(archive) as z:
        for n in z.namelist():
            p=source/n;assert p.resolve().is_relative_to(source.resolve())
            assert not n.lower().endswith(('.dll','.exe','.obj','.lib','.sys','.ds'))
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(n))
    records=[]
    def run(label,argv):
        argv=list(map(str,argv));r=subprocess.run(argv,cwd=source,capture_output=True,stdin=subprocess.DEVNULL,timeout=180)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        records.append(dict(label=label,argv=argv,exit=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode(errors='replace')[:1000]);return r.stdout
    host={}
    for profile,tests in (('stream',['driver_reimplementation/native/print_jbig_abi.c','test_print_jbig_cases.c','test_print_jbig_memory.c','test_print_jbig_native.c']),
                          ('job',['test_print_job_cases.c','test_print_job_native.c']),
                          ('lifecycle',['driver_reimplementation/native/print_jbig_abi.c','test_print_jbig_lifecycle.c'])):
        for variant,opt in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
            label=profile+'-'+variant;exe=work/label
            run('build-'+label,['cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin','-Idriver_reimplementation/native',
                *opt,'driver_reimplementation/native/print_job.c',*tests,'-o',exe])
            got=json.loads(run('run-'+label,[exe,*([] if profile=='lifecycle' else ['fixtures/'+profile+'.bin'])]))
            expected=json.loads((HERE/('host-05' if profile=='stream' else 'job-regression-02' if profile=='job' else 'lifecycle-01')/'validation.json').read_text())['native'][variant]
            assert got==expected;host[label]=got
    options=['--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
        '--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
        '--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
        '--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']
    builds={}
    for profile in ('stream','job'):
        for arch in ('x86','x64'):
            label=profile+'-'+arch;dest=work/label
            run('rebuild-'+label,[sys.executable,'tools/build_print_job_win32.py',*(['--jbig-abi'] if profile=='stream' else []),
                '--arch',arch,'--output',dest,*options])
            original=json.loads((HERE/(label+'-final')/'build-result.json').read_text())
            rebuilt=json.loads((dest/'build-result.json').read_text());assert rebuilt==original
            for n,wanted in original['artifacts'].items():assert pin((dest/n).read_bytes())==wanted
            builds[label]=original['artifacts']
    for n in names:assert (ROOT/n).read_bytes()==files[n]==(source/n).read_bytes()
    result=dict(result='passed-isolated-source-and-fixtures-rebuild',source_archive=str(archive.relative_to(ROOT)),
        source_pin=pin(archive.read_bytes()),source_files=len(files),host=host,builds=builds,rebuilt_PEs=8,
        original_DLL_included=False,original_oracle_regenerated=False,PE_executions_by_delivery=0,driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
