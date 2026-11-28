"""Current-source regressions, source snapshots and import-free scale PEs."""
from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_capture_win32 import SOURCES
from test_capture_win32 import CASES,UI_CASES
TESTS=('test_scan_output_scale','test_scan_edit_order','test_scan_edit_pipeline','test_scan_preview_pipeline','test_scan_edit_color','test_twain_scan_settings','test_twain_settings_ui','test_twain_async','test_scan_preview_edit','test_scan_color_edit','test_capture_win32')
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    work=HERE/('host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+[n+ext for n in TESTS for ext in ('.c','.py')]+['test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','tools/build_capture_win32.py','tools/build_twain_win32.py']
    names += [str((HERE/n).relative_to(ROOT)) for n in ('extent-cases.json','original-extent-vectors.bin','capture-cases.json','original-capture-vectors.bin')]
    pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[];artifacts={}
    for n in names:p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    def run(label,argv,cwd=ROOT,env=None):
        r=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,capture_output=True,timeout=420)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,argv)),wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
        assert not r.returncode,(label,r.stderr[-6000:]);return r
    tests=run('tests',[sys.executable,'-m','unittest','-v',*TESTS]);assert b'\nOK\n' in tests.stderr
    import re
    methods=int(re.search(rb'Ran (\d+) tests',tests.stderr).group(1))
    for arch in ('x86','x64'):
        output=work/arch;output.mkdir(mode=0o700);x86=arch=='x86'
        for n in ('twain_core.h','scan_output_scale.h'):(output/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
        (output/'test_scan_output_scale.c').write_bytes((ROOT/'test_scan_output_scale.c').read_bytes())
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-DOS_EXPORT_ONLY','-c']
        assert not run(arch+'-compile',flags+['test_scan_output_scale.c','-o','scale.obj'],output).stderr
        (output/'scale.def').write_text('LIBRARY m1136_output_scale_private\nEXPORTS\n    os_probe\n');env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS}
        assert not run(arch+'-link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:scale.def','/out:output_scale_private.dll','/implib:output_scale_private.lib','scale.obj'],output,env).stderr
        raw=(output/'output_scale_private.dll').read_bytes();p=pefile.PE(data=raw);assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in p.DIRECTORY_ENTRY_EXPORT.symbols}=={'os_probe'};artifacts[arch]=dict(**pin(raw),imports=[],machine=hex(p.FILE_HEADER.Machine))
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items())
    result=dict(result='PASS-combined-output-scale-host-and-private-PE-builds',source_pins=pins,commands=commands,artifacts=artifacts,host_methods=methods,bound_cases_per_optimization=len(CASES),UI_cases=len(UI_CASES),original_extent_cases=5828,final_reference_images=336,preview_scale_metadata_cases_per_optimization=3840,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work))
if __name__=='__main__':main()
