"""Original fit-before-edit preview, exact compensation, host regression and math PEs."""
from pathlib import Path
import datetime,json,os,secrets,subprocess,sys
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_scan_preview_pipeline import STEMS as EDIT_STEMS
STEMS=tuple(dict.fromkeys((*EDIT_STEMS,'twain_preview','scan_shrink','scan_indexed_frame','scan_adaptive','twain_resample','twain_color')))
from tools.build_capture_win32 import SOURCES
from test_capture_win32 import CASES
from reference_common import pin
TESTS=('test_scan_preview_sharpen','test_scan_preview_pipeline','test_scan_preview_edit','test_scan_color_edit','test_scan_preview','test_scan_edit_pipeline','test_capture_win32')
EXPORTS=('ps_level','spe_master_plan','spe_master_prepare','spe_full_plan','spe_full_prepare','tp_zoom_fit')
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def main():
    work=HERE/('host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+[n+ext for n in TESTS for ext in ('.c','.py')]+['test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','tools/build_capture_win32.py']
    names += [str((HERE/n).relative_to(ROOT)) for n in ('level-cases.json','original-level-vectors.bin','preview-cases.json','original-preview-vectors.bin','UI-cases.json','original-UI-vectors.bin','zoom-cases.json','original-zoom-vectors.bin')]
    pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[];artifacts={}
    for n in names:p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    def run(label,argv,cwd=ROOT,env=None):
        r=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,capture_output=True,timeout=360)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,argv)),wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
        assert not r.returncode,(label,r.stderr[-4000:]);return r
    tests=run('tests',[sys.executable,'-m','unittest','-v',*TESTS]);assert b'Ran 21 tests' in tests.stderr and b'\nOK\n' in tests.stderr
    for arch in ('x86','x64'):
        output=work/arch;output.mkdir(mode=0o700);x86=arch=='x86'
        for n in SOURCES:(output/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in STEMS:assert not run(arch+'-compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],output).stderr
        (output/'pipeline.def').write_text('LIBRARY m1136_preview_edit_partial\nEXPORTS\n'+''.join('    '+n+'\n' for n in EXPORTS));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS}
        assert not run(arch+'-link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:pipeline.def','/out:m1136_preview_edit_partial.dll','/implib:m1136_preview_edit_partial.lib',*[s+'.obj' for s in STEMS]],output,env).stderr
        raw=(output/'m1136_preview_edit_partial.dll').read_bytes();p=pefile.PE(data=raw);assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in p.DIRECTORY_ENTRY_EXPORT.symbols}==set(EXPORTS);artifacts[arch]=dict(**pin(raw),exports=list(EXPORTS),imports=[],machine=hex(p.FILE_HEADER.Machine))
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());result=dict(result='PASS-fit-before-edit-preview-host-and-two-private-math-PEs',source_pins=pins,commands=commands,artifacts=artifacts,host_methods=21,bound_cases_per_optimization=len(CASES),compensation_cases_per_optimization=37710,master_preview_cases_per_optimization=1920,legacy_preview_cases_per_optimization=768,new_UI_reference_images=240,viewport_cases_per_optimization=1500,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work))
if __name__=='__main__':main()
