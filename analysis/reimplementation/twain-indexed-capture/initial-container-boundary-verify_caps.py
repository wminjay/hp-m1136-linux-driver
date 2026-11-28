"""Restore original four pixel choices without the earlier palette projection."""
from pathlib import Path
import ctypes as C,hashlib,importlib.util,json,struct,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 s=importlib.util.spec_from_file_location('indexed_cap_original',HERE.parent/'twain-cap-negotiation/verify_original.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);original=m.Original();native=ROOT/'driver_reimplementation/native';path=HERE/'caps-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_cap_negotiation.c'),'-o',str(path)];r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('caps-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(path));lib.cap_neg_step.argtypes=[C.c_uint16,C.c_uint16,C.c_uint16,C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p];cases=[];vectors=bytearray();original.open();lib.cap_neg_open()
 actions=[]
 for preferred in (0,4,5):
  for msg in (1,2,3):actions.append((0x101,msg,preferred,b''))
 for value in (3,0xdead0003,0,1,2,3,4,0xffffffff):
  actions.append((0x101,6,5,struct.pack('<HI',65535,value)))
  for msg in (1,2,3):
   for preferred in (0,4,5):actions.append((0x101,msg,preferred,b''))
  actions.append((0x112b,2,5,b''))
 for value in (1,8,24):
  actions.extend([(0x101,6,5,struct.pack('<HI',4,3)),(0x112b,6,5,struct.pack('<HI',4,value)),(0x101,2,5,b''),(0x112b,2,5,b''),(0x101,7,5,b''),(0x112b,7,5,b'')])
 for kind in (0,1,3,4):
  for index in (0,1,2,3,4):
   raw=struct.pack('<HIII',kind,4,index,2)+(bytes([0,1,2,3]) if kind in (0,3) else struct.pack('<4H',0,1,2,3));actions.append((0x101,6,4,raw));actions.append((0x101,1,4,b''))
 for cap,msg,preferred,raw in actions:
  expected_rc,descriptor,state=original.step(cap,msg,preferred,raw);source=C.create_string_buffer(raw) if raw else None;out=(C.c_ubyte*64)();current=(C.c_uint32*9)();rc=lib.cap_neg_step(cap,msg,preferred,source,out);lib.cap_neg_state(current);assert (rc,bytes(out),list(current))==(expected_rc,descriptor,state),(cap,msg,preferred,raw.hex(),rc,expected_rc,bytes(out).hex(),descriptor.hex(),list(current),state)
  body=struct.pack('<I',rc)+bytes(out)+bytes(current);cases.append(dict(cap=cap,msg=msg,preferred=preferred,input=raw.hex(),offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest()));vectors.extend(body)
 (HERE/'cap-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-cap-vectors.bin').write_bytes(vectors);result=dict(result='PASS-original-four-pixel-enumeration-and-palette-selection-without-palette-projection',cases=len(cases),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),original_calls=original.calls,fixtures=original.substitutions,palette_projection=False,Windows_execution=False,USB=False,driver_complete=False);(HERE/'cap-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
