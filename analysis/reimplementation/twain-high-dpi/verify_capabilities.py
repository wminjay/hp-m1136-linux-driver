"""Compare all eleven DPI choices and unit caches with acquired x86 handlers.
Allocator/container constructors are substituted by the inherited read-only
reference harness. No Windows OS execution, USB or original SDK loading.
"""
from pathlib import Path
import ctypes as C,hashlib,importlib.util,json,struct,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 path=ROOT/'analysis/reimplementation/twain-cap-negotiation/verify_original.py'
 spec=importlib.util.spec_from_file_location('acquired_capability_reference',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 original=mod.Original();native=ROOT/'driver_reimplementation/native';binary=HERE/'cap-contract.dylib'
 args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_cap_negotiation.c'),'-o',str(binary)]
 r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('cap-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(binary));lib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p]
 out=(C.c_ubyte*64)();state=(C.c_uint32*9)();vectors=bytearray();sessions=[];calls=0
 def setcap(cap,value):return [cap,6,5,struct.pack('<HI',7 if cap in (0x1118,0x1119) else 4,value).hex()]
 def get(cap,msg=1):return [cap,msg,5,'']
 for dpi in (75,100,150,200,300,600,1200,2400,4800,9600,19200):
  for units in range(6):
   actions=[setcap(0x1118,dpi),get(0x1118),get(0x1119,2),get(0x1118,3),setcap(0x102,units),get(0x1111),get(0x1112),setcap(0x1119,19200),get(0x1118,2),get(0x1118,7),get(0x1119),get(0x1111),get(0x1119,7),setcap(0x102,units),get(0x1112)]
   original.open();lib.cap_neg_open()
   for cap,msg,preferred,encoded in actions:
    raw=bytes.fromhex(encoded);buffer=C.create_string_buffer(raw) if raw else None
    rc=lib.cap_neg_step(cap,msg,preferred,buffer,out);lib.cap_neg_state(state);got=(rc,bytes(out),list(state));expected=original.step(cap,msg,preferred,raw)
    assert got==expected,(dpi,units,hex(cap),msg,got,expected)
    vectors.extend(struct.pack('<I',rc)+bytes(out)+struct.pack('<9I',*state));calls+=1
   sessions.append(actions)
 (HERE/'capability-cases.json').write_text(json.dumps(sessions,indent=2)+'\n');(HERE/'capability-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-full-eleven-DPI-capability-and-high-DPI-unit-cache-reference',sessions=len(sessions),operations=calls,actual_original_function_calls=original.calls,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),inherited_harness=str(path.relative_to(ROOT)),harness_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),substitutions=original.substitutions,Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'capability-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
