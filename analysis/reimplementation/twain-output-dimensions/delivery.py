"""Deliver preview sources, rebuild eighteen settings PEs and run isolated regressions."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 previous=json.loads((HERE.parent/'twain-output-scale/source-rebuild-result.json').read_bytes())
 with zipfile.ZipFile(ROOT/previous['path']) as z:names=set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING','BUILD.md','README.md'}
 names.update(json.loads((HERE/'baseline.json').read_bytes())['new_sources']);assert len(names)==228;files={n:(ROOT/n).read_bytes() for n in sorted(names)}
 files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes();files['BUILD.md']=(HERE/'BUILD.md').read_bytes();files['README.md']=b'Independent partial driver source with ordered spatial/color edits and retained-original preview. Preview fits the unedited cache before edits, compensates sharpening against the master height, and uses viewport-only GDI drawing. Read BUILD.md. Combined percent/output DPI scaling runs once before final edits, and preview ignores scale. Original four-unit dimension readouts and legacy two-decimal formatting are connected. Editable output dimensions, full original UI/multi-image, native Windows/GDI/physical scans, SDK/WIA/kernel/printing/install acceptance and the full driver remain open.\n';files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
 delivery=HERE/'delivery';delivery.mkdir(mode=0o700);archive=delivery/'m1136-twain-output-dimensions-source.zip'
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,raw in sorted(files.items()):
   item=zipfile.ZipInfo(name,(2026,11,28,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
 archive.chmod(0o650);source=HERE/'source-only-rebuild';source.mkdir(mode=0o700)
 with zipfile.ZipFile(archive) as z:
  assert set(z.namelist())==set(files) and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name in z.namelist():
   raw=z.read(name);assert raw==files[name];p=source/name;assert p.resolve().is_relative_to(source.resolve());p.parent.mkdir(parents=True,exist_ok=True)
   with p.open('xb') as f:f.write(raw)
 builds=HERE/'source-rebuild-builds';builds.mkdir(mode=0o700);rows=json.loads((HERE/'windows-results.json').read_bytes())
 def rebuild(row):
  label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;args[1]=str(source/'tools'/Path(args[1]).name);work=builds/label;args[args.index('--output')+1]=str(work)
  r=subprocess.run(args,capture_output=True,timeout=90)
  for n in ('stdout','stderr'):(builds/(label+'.'+n)).write_bytes(getattr(r,n))
  assert not r.returncode and not r.stderr,(label,r.stderr.decode());original=HERE/'windows'/label
  built=json.loads((work/'build-result.json').read_bytes());before=json.loads((original/'build-result.json').read_bytes());assert built['sources']==before['sources']
  artifacts={}
  for name,item in row['artifacts'].items():
   raw=(work/name).read_bytes();assert raw==(original/name).read_bytes() and pin(raw)=={k:item[k] for k in ('bytes','sha256')};artifacts[name]=pin(raw)
  return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,source_pins_match=True,PE_byte_identical=True,artifacts=artifacts)
 with ThreadPoolExecutor(max_workers=2) as pool:built=list(pool.map(rebuild,rows))
 tests=['test_twain_dimensions','test_scan_output_scale','test_scan_preview_sharpen','test_scan_edit_pipeline','test_scan_preview_pipeline','test_scan_sharpen','test_scan_sharpen_indexed','test_scan_saturation','test_scan_edit_color','test_scan_edit_order','test_scan_color_edit','test_scan_preview_edit','test_scan_orientation','test_twain_selection','test_twain_settings_ui','test_scan_preview','test_twain_progress','test_twain_async','test_twain_events','test_twain_memory','test_twain_indexed','test_scan_indexed_frame','test_scan_adaptive','test_scan_indexed','test_twain_palette_init','test_twain_palette8','test_twain_palette','test_scan_contrast','test_twain_color','test_twain_resample','test_twain_cap_negotiation','test_twain_cap_units','test_twain_brightness','test_twain_bw','test_capture_win32','test_twain_core','test_twain_scan_settings','test_twain_native','test_twain_file','test_twain_units','test_twain_settings_reference','test_twain_dib_reference','test_twain_bmp_reference'];args=[sys.executable,'-s','-E','-B','-m','unittest','-v',*tests]
 r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=600)
 for n in ('stdout','stderr'):(HERE/('source-tests.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and b'Ran 108 tests' in r.stderr and b'\nOK\n' in r.stderr,r.stderr.decode()
 result=dict(result='PASS-source-only-eighteen-current-PE-rebuilds-and-108-isolated-tests',path=str(archive.relative_to(ROOT)),archive=pin(archive.read_bytes()),files=len(files),builds=built,isolated_test_argv=args,isolated_tests=108,Windows_executions=0,physical_scans=0,driver_complete=False)
 (HERE/'source-rebuild-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('builds','isolated_test_argv')}))
if __name__=='__main__':main()
