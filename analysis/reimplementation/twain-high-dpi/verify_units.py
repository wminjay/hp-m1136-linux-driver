"""High-DPI coordinate/wrapped FIX32 boundary comparison to acquired x87 code."""
from pathlib import Path
import ctypes as C,hashlib,importlib.util,json,struct,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 path=ROOT/'analysis/reimplementation/twain-units/verify_units.py';spec=importlib.util.spec_from_file_location('acquired_units_reference',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);orig=mod.Original()
 native=ROOT/'driver_reimplementation/native';out=HERE/'high-dpi-units.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_units.c'),str(ROOT/'test_twain_settings_bridge.c'),'-o',str(out)]
 r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('units-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(out));lib.units_layout_item.argtypes=[C.c_uint16,C.c_uint16,C.c_uint32];lib.units_layout_item.restype=C.c_uint32
 lib.units_physical_item.argtypes=[C.c_uint16,C.c_uint16,C.c_uint16];lib.units_physical_item.restype=C.c_uint32;lib.settings_default_frame.argtypes=[C.c_uint16,C.c_void_p]
 cases=[];default=[]
 for dpi in (2400,4800,9600,19200):
  mils={0,1,125,1000,8500,11689,11690}
  for boundary in (32768,65536,131072,196608):
   m=boundary*1000//dpi;mils.update(n for n in (m-1,m,m+1) if 0<=n<=11690)
  for unit in range(6):
   for m in (range(11691) if unit==3 else sorted(mils)):
    got=lib.units_layout_item(unit,dpi,m);expected=orig.layout(unit,dpi,m);assert got==expected,(dpi,unit,m,hex(got),hex(expected));cases.append(dict(unit=unit,dpi=dpi,mils=m,raw=got))
   physical=orig.physical(unit,dpi)
   for cap,value in zip((0x1111,0x1112),physical):assert lib.units_physical_item(unit,dpi,cap)==value
  frame=(C.c_uint32*4)();assert not lib.settings_default_frame(dpi,frame)
  expected=[orig.layout(3,dpi,m) for m in (0,0,8500,11690)];assert list(frame)==expected,(dpi,list(frame),expected);default.append(dict(dpi=dpi,raw=list(frame)))
 (HERE/'unit-layout-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'default-frame-cases.json').write_text(json.dumps(default,indent=2)+'\n')
 record=dict(result='PASS-high-DPI-layout-physical-and-default-FIX32-boundaries',layout_cases=len(cases),physical_values=48,default_frames=4,harness_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'unit-reference-results.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))
if __name__=='__main__':main()
