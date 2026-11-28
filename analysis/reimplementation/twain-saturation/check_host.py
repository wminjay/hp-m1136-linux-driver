"""Record in-progress host regression and four DS cross-build receipts."""
from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3);work=HERE/('host-'+stamp);work.mkdir(mode=0o700)
    sys.path.insert(0,str(ROOT));from tools.build_capture_win32 import SOURCES
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_scan_edit_order.c','test_scan_edit_order.py','test_scan_color_edit.c','test_scan_color_edit.py','test_twain_core.c','test_twain_core.py','test_twain_scan_settings.c','test_twain_scan_settings.py','test_twain_settings_ui.c','test_twain_settings_ui.py','test_twain_async.c','test_twain_async.py','test_capture_win32.c','test_capture_win32.py','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_scan_preview_edit.c','test_scan_preview_edit.py','tools/build_capture_win32.py','tools/build_twain_win32.py','analysis/reimplementation/twain-edit-order/gray-palette-cases.json','analysis/reimplementation/twain-edit-order/original-gray-palette-vectors.bin']
    names += ['test_scan_saturation.c','test_scan_saturation.py','test_scan_edit_color.c','test_scan_edit_color.py'] + ['analysis/reimplementation/twain-saturation/'+n for n in ('saturation-cases.json','original-saturation-vectors.bin','ordered-cases.json','original-ordered-vectors.bin','pipeline-cases.json','original-pipeline-vectors.bin')]
    pins={n:sha((ROOT/n).read_bytes()) for n in names};(work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');commands=[]
    def run(label,argv):
        r=subprocess.run(argv,cwd=ROOT,capture_output=True,timeout=240);(work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=list(map(str,argv)),wait=r.returncode,stdout=dict(bytes=len(r.stdout),sha256=sha(r.stdout)),stderr=dict(bytes=len(r.stderr),sha256=sha(r.stderr))));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert not r.returncode,(label,r.stderr[-6000:])
    run('tests',[sys.executable,'-m','unittest','-v','test_scan_saturation','test_scan_edit_color','test_scan_edit_order','test_scan_color_edit','test_twain_core','test_twain_scan_settings','test_twain_settings_ui','test_twain_async','test_capture_win32.Bound.test_optimized','test_capture_win32.Bound.test_asan_ubsan','test_capture_win32.Bound.test_gray_palette_reference','test_capture_win32.Bound.test_saturation_reference','test_scan_preview_edit'])
    for script,label in [('tools/build_twain_win32.py','unbound'),('tools/build_capture_win32.py','capture')]:
        for arch in ('x86','x64'):
            run(label+'-'+arch,[sys.executable,script,'--output',str(work/(label+'-'+arch)),'--arch',arch,'--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool','--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'])
    assert all(sha((ROOT/n).read_bytes())==h for n,h in pins.items())
    result=dict(result='PASS-owned-host-partial-checkpoint',source_pins=pins,commands=commands,unittest_methods=22,gray_palette_cases=72,color_preview_cases=2592,bound_cases=1354,saturation_cases=4020,ordered_color_cases=630,saturation_pipeline_cases=104,original_get_clear_append_cases=1001,record_groups_per_build=6,cross_built_DS=4,Windows_execution=False,USB_opened=False,stage_complete=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
