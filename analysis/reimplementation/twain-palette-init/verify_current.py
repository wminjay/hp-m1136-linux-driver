"""Compare independent initializer and GDI adapter against acquired vectors."""
from pathlib import Path
import ctypes as C,hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 n=ROOT/'driver_reimplementation/native';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-DSW_TEST_API','-I'+str(n),*[str(n/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_palette_win32')],str(ROOT/'test_twain_palette_init.c'),'-o',str(HERE/'initializer-reference.dylib')];r=subprocess.run(args,capture_output=True,timeout=45)
 for name in ('stdout','stderr'):(HERE/('current-compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(HERE/'initializer-reference.dylib'));lib.palette_init_reference.argtypes=[C.c_uint32]*4+[C.c_void_p];lib.palette_init_reference.restype=C.c_uint16;out=(C.c_ubyte*4112)();raw=(HERE/'original-initializer-vectors.bin').read_bytes();cases=json.loads((HERE/'original-initializer-cases.json').read_bytes());vectors=bytearray()
 for i,c in enumerate(cases):
  assert not lib.palette_init_reference(c['reserved'],int(c['dc']),int(c['palette_device']),c['seed'],out);expected=raw[c['offset']:c['offset']+c['bytes']];assert bytes(out)==expected,(i,c,next((i for i,(a,b) in enumerate(zip(out,expected)) if a!=b),None));vectors.extend(out)
 assert vectors==raw;(HERE/'current-initializer-vectors.bin').write_bytes(vectors);result=dict(result='PASS-independent-EnableDS-initializer-and-GDI-adapter-vectors',cases=len(cases),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),compile_argv=args,Windows_execution=False,driver_complete=False);(HERE/'current-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='compile_argv'},indent=2))
if __name__=='__main__':main()
