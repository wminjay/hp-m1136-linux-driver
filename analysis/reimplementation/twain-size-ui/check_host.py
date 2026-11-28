"""Current corrected display, independent Size focus arithmetic and bound UI regressions."""
from pathlib import Path
import argparse,datetime,hashlib,json,secrets,subprocess,sys
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_capture_win32 import SOURCES
from test_capture_win32 import CASES,UI_CASES
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resume-host',type=Path);option=parser.parse_args()
    work=option.resume_host.absolute() if option.resume_host else HERE/('host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3))
    if option.resume_host:assert work.is_dir() and not (work/'result.json').exists()
    else:work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_twain_size_ui.c','test_twain_size_ui.py','test_twain_selection.c','test_twain_selection.py','test_twain_number.c','test_twain_number.py','test_twain_number_fixture.h','test_capture_size_vectors.h','test_twain_size_edit.c','test_twain_size_edit.py','test_twain_dimensions.c','test_twain_dimensions.py','test_capture_win32.c','test_capture_win32.py','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','tools/build_capture_win32.py']
    names += [str((HERE/n).relative_to(ROOT)) for n in ('edit-cases.json','original-edit-vectors.bin','tracker-cases.json','original-tracker-vectors.bin','ratio-cases.json','original-ratio-vectors.bin','UI-cases.json','original-UI-vectors.bin')]
    names += ['driver_reimplementation/native/twain_size_edit.c','driver_reimplementation/native/twain_size_edit.h']+[str((HERE.parent/'twain-output-dimensions'/n).relative_to(ROOT)) for n in ('format-cases.json','original-format-vectors.bin')]
    names += ['analysis/reimplementation/twain-size-edit/'+n for n in ('dimension-cases.json','original-dimension-vectors.bin','edit-cases.json','original-edit-vectors.bin','UI-cases.json','original-UI-vectors.bin')]
    names += ['analysis/reimplementation/twain-size-parser/'+n for n in ('number-cases.json','original-number-vectors.bin')]
    pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[];artifacts={}
    for n in names:
        p=work/'sources'/n
        if option.resume_host:assert pin(p.read_bytes())==pins[n],n
        else:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    def run(label,args,cwd=ROOT,env=None):
        r=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=420)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,args)),wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
        assert not r.returncode,(label,r.stderr[-6000:]);return r
    if option.resume_host:
        assert b'Ran 21 tests' in (work/'tests.stderr').read_bytes() and b'\nOK\n' in (work/'tests.stderr').read_bytes()
        commands.append(dict(label='tests',argv=list(map(str,[sys.executable,'-m','unittest','-v','test_twain_size_ui','test_twain_size_edit','test_twain_selection','test_twain_number','test_twain_dimensions','test_capture_win32'])),wait=0,reused_finished_test_log=True))
    else:
        tests=run('tests',[sys.executable,'-m','unittest','-v','test_twain_size_ui','test_twain_size_edit','test_twain_selection','test_twain_number','test_twain_dimensions','test_capture_win32']);assert b'Ran 21 tests' in tests.stderr and b'\nOK\n' in tests.stderr
    for arch in ('x86','x64'):
        output=work/arch;output.mkdir(mode=0o700);x86=arch=='x86'
        for n in ('twain_core.h','twain_selection.h','twain_selection.c','twain_dimensions.h','twain_dimensions.c','twain_size_edit.h','twain_size_edit.c','twain_number.h','twain_number.c','twain_number_powers.h'):(output/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        assert not run(arch+'-compile',flags+['twain_dimensions.c','-o','dimensions.obj'],output).stderr
        assert not run(arch+'-compile-size',flags+['twain_size_edit.c','-o','size.obj'],output).stderr
        assert not run(arch+'-compile-selection',flags+['twain_selection.c','-o','selection.obj'],output).stderr
        assert not run(arch+'-compile-number',flags+['twain_number.c','-o','number.obj'],output).stderr
        (output/'test_twain_number_fixture.h').write_bytes((ROOT/'test_twain_number_fixture.h').read_bytes());(output/'fixture.c').write_text('#include "twain_number.h"\n#define TN_FIXTURE_EXPORT\n#include "test_twain_number_fixture.h"\n')
        assert not run(arch+'-compile-fixture',flags+['fixture.c','-o','fixture.obj'],output).stderr
        exports=('td_plan','td_format2','td_prepare','tz_edit','tz_edit_physical','tz_scaled_ratio','ts_numeric_resize','ts_minimum','tn_parse','tn_test_space');(output/'dimensions.def').write_text('LIBRARY m1136_dimensions_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in exports))
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS}
        assert not run(arch+'-link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:dimensions.def','/out:dimensions_private.dll','/implib:dimensions_private.lib','dimensions.obj','size.obj','selection.obj','number.obj','fixture.obj'],output,env).stderr
        raw=(output/'dimensions_private.dll').read_bytes();p=pefile.PE(data=raw);assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {e.name.decode() for e in p.DIRECTORY_ENTRY_EXPORT.symbols}==set(exports);artifacts[arch]=dict(**pin(raw),imports=[],machine=hex(p.FILE_HEADER.Machine))
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items())
    result=dict(result='PASS-connected-Size-window-host-and-private-core-PEs',source_pins=pins,commands=commands,artifacts=artifacts,host_methods=21,bound_cases_per_optimization=len(CASES),UI_cases=len(UI_CASES),dimension_cases=14848,edit_cases=22624,tracker_cases=2300,ratio_cases=336,Size_UI_cases=512,Size_UI_special_cases=15,format_cases=6013,readout_snapshots=19712,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work))
if __name__=='__main__':main()
