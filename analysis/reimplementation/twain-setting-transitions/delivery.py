"""Deliver live publication core sources; rebuild eighteen PEs and run isolated regressions."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,datetime,hashlib,json,secrets,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source-root',type=Path,default=ROOT);source_root=parser.parse_args().source_root.resolve()
 run=HERE/('source-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));run.mkdir(mode=0o700)
 previous=json.loads((HERE.parent/'twain-preview-transfer/checkpoint.json').read_bytes())['source_package']
 with zipfile.ZipFile(ROOT/previous['path']) as z:names=set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING','BUILD.md','README.md'}
 names.update(('test_twain_setting_transitions.c','test_twain_setting_transitions.py','driver_reimplementation/native/twain_settings_transition.h','analysis/reimplementation/twain-setting-transitions/original-transitions.json','analysis/reimplementation/twain-setting-transitions/original-shared-preview.json','analysis/reimplementation/twain-setting-transitions/original-retained-conversion.json','test_twain_preview_transfer.c','test_twain_preview_transfer.py','test_twain_preview_core.c','test_twain_preview_core.py','analysis/reimplementation/twain-preview-transfer/original-pending.json','driver_reimplementation/native/scan_image_edits.c','driver_reimplementation/native/scan_image_edits.h','test_scan_image_edits.c','test_scan_image_edits.py','test_twain_multi_preview.c','test_twain_multi_preview.py','analysis/reimplementation/scan-image-edits/cases.json','analysis/reimplementation/scan-image-edits/original-vectors.bin','analysis/reimplementation/scan-image-edits/selection.json','analysis/reimplementation/scan-image-edits/selection-edit-chain.json','analysis/reimplementation/scan-image-edits/reference.json','analysis/reimplementation/twain-multi-preview/original-preview-edits.json'));files={n:(source_root/n).read_bytes() for n in sorted(names)}
 files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes();files['BUILD.md']=(HERE/'BUILD.md').read_bytes();files['README.md']=b'Independent partial driver sources. Shared-source format/DPI rescan dialogs, per-mode edit resets, fixed300dpi paper preview, normal retained-page Accept and retained Gray/RGB final conversion are connected. Physical M1136 remains flatbed and does not advertise ADF. Native Windows, real scanning, full original UI/SDK/ADF and the whole driver remain open. Read BUILD.md.\n' ;files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
 delivery=run/'delivery';delivery.mkdir(mode=0o700);archive=delivery/'m1136-setting-transitions-source.zip'
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,raw in sorted(files.items()):
   item=zipfile.ZipInfo(name,(2026,11,28,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
 archive.chmod(0o650);source=run/'source-only-rebuild';source.mkdir(mode=0o700)
 with zipfile.ZipFile(archive) as z:
  assert set(z.namelist())==set(files) and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name in z.namelist():
   raw=z.read(name);assert raw==files[name];p=source/name;assert p.resolve().is_relative_to(source.resolve());p.parent.mkdir(parents=True,exist_ok=True)
   with p.open('xb') as f:f.write(raw)
 builds=run/'source-rebuild-builds';builds.mkdir(mode=0o700);rows=json.loads((HERE/'windows-results.json').read_bytes())
 def rebuild(row):
  label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;args[1]=str(source/'tools'/Path(args[1]).name);work=builds/label;args[args.index('--output')+1]=str(work)
  r=subprocess.run(args,capture_output=True,timeout=90)
  for n in ('stdout','stderr'):(builds/(label+'.'+n)).write_bytes(getattr(r,n))
  assert not r.returncode and not r.stderr,(label,r.stderr.decode());original=HERE/'windows-final'/label
  built=json.loads((work/'build-result.json').read_bytes());before=json.loads((original/'build-result.json').read_bytes());assert built['sources']==before['sources']
  artifacts={}
  for name,item in row['artifacts'].items():
   raw=(work/name).read_bytes();assert raw==(original/name).read_bytes() and pin(raw)=={k:item[k] for k in ('bytes','sha256')};artifacts[name]=pin(raw)
  return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,source_pins_match=True,PE_byte_identical=True,artifacts=artifacts)
 with ThreadPoolExecutor(max_workers=2) as pool:built=list(pool.map(rebuild,rows))
 tests=['test_twain_setting_transitions','test_twain_preview_transfer','test_twain_preview_core','test_twain_multi_preview','test_scan_image_edits','test_twain_stream_win32','test_scan_live_provider','test_twain_live','test_scanner_stream','test_scanner_acquire','test_scanner_acquire_reference','test_twain_pending','test_scan_image_list','test_twain_selected','test_scan_crop','test_twain_roi','test_twain_size_ratio_window','test_twain_size_ui','test_twain_number','test_twain_size_edit','test_twain_dimensions','test_scan_output_scale','test_scan_preview_sharpen','test_scan_edit_pipeline','test_scan_preview_pipeline','test_scan_sharpen','test_scan_sharpen_indexed','test_scan_saturation','test_scan_edit_color','test_scan_edit_order','test_scan_color_edit','test_scan_preview_edit','test_scan_orientation','test_twain_selection','test_twain_settings_ui','test_scan_preview','test_twain_progress','test_twain_async','test_twain_events','test_twain_memory','test_twain_indexed','test_scan_indexed_frame','test_scan_adaptive','test_scan_indexed','test_twain_palette_init','test_twain_palette8','test_twain_palette','test_scan_contrast','test_twain_color','test_twain_resample','test_twain_cap_negotiation','test_twain_cap_units','test_twain_brightness','test_twain_bw','test_capture_win32','test_twain_core','test_twain_scan_settings','test_twain_native','test_twain_file','test_twain_units','test_twain_settings_reference','test_twain_dib_reference','test_twain_bmp_reference'];args=[sys.executable,'-s','-E','-B','-m','unittest','-v',*tests]
 r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=600)
 for n in ('stdout','stderr'):(run/('source-tests.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and b'Ran 151 tests' in r.stderr and b'\nOK\n' in r.stderr,r.stderr.decode()
 result=dict(result='PASS-source-only-eighteen-current-PE-rebuilds-and-151-isolated-tests',path=str(archive.relative_to(ROOT)),run_directory=str(run.relative_to(ROOT)),archive=pin(archive.read_bytes()),files=len(files),builds=built,isolated_test_argv=args,isolated_tests=151,input_source_root=str(source_root),Windows_executions=0,physical_scans=0,driver_complete=False)
 assert all((source_root/n).read_bytes()==files[n] for n in names)
 (run/'source-rebuild-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('builds','isolated_test_argv')}))
if __name__=='__main__':main()
