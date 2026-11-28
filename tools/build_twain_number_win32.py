"""Cross-build the independent legacy numeric core; never execute or install it."""
from pathlib import Path
import argparse,hashlib,json,subprocess
import pefile
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('twain_core.h','twain_number.h','twain_number.c','twain_number_powers.h')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','linker'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--arch',choices=('x86','x64'),default='x86');parser.add_argument('--linker-library-path');parser.add_argument('--test-fixture',action='store_true');a=parser.parse_args()
    assert a.clang.is_absolute() and a.linker.is_absolute();work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False);sources={};commands=[];x86=a.arch=='x86'
    for name in SOURCES:
        path=ROOT/'driver_reimplementation/native'/name;raw=path.read_bytes();(work/name).write_bytes(raw);sources[str(path.relative_to(ROOT))]=pin(raw)['sha256']
    if a.test_fixture:
        path=ROOT/'test_twain_number_fixture.h';raw=path.read_bytes();(work/path.name).write_bytes(raw);sources[path.name]=pin(raw)['sha256']
        (work/'fixture.c').write_text('#include "twain_number.h"\n#define TN_FIXTURE_EXPORT\n#include "test_twain_number_fixture.h"\n')
    def run(label,args,link=False):
        args=list(map(str,args));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(args,cwd=work,env=env,capture_output=True,timeout=90)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=args,wait=r.returncode));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    flags=[a.clang,'--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    run('compile',flags+['twain_number.c','-o','number.obj']);objects=['number.obj'];exports=['tn_parse']
    if a.test_fixture:run('compile-fixture',flags+['fixture.c','-o','fixture.obj']);objects.append('fixture.obj');exports.append('tn_test_space')
    (work/'number.def').write_text('LIBRARY m1136_number_partial\nEXPORTS\n'+''.join('    '+n+'\n' for n in exports))
    run('link',[a.linker,'/dll','/noentry','/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:number.def','/out:m1136_number_partial.dll','/implib:number.lib',*objects],True)
    raw=(work/'m1136_number_partial.dll').read_bytes();p=pefile.PE(data=raw);assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in p.DIRECTORY_ENTRY_EXPORT.symbols}==set(exports)
    result=dict(result='PASS-independent-legacy-number-core-cross-build',arch=a.arch,**pin(raw),sources=sources,commands=commands,exports=exports,imports=[],machine=hex(p.FILE_HEADER.Machine),test_fixture=a.test_fixture,full_driver_ABI=False,Windows_execution=False,driver_complete=False);(work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')}))
if __name__=='__main__':main()
