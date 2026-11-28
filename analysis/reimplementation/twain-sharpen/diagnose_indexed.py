"""Compare actual SDK indexed probes to sharpen plus existing RGB dither."""
from pathlib import Path
import ctypes as C,json,subprocess
from verify_image import HERE,ROOT,independent
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
def main():
    target=HERE/'indexed-diagnostic.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(ROOT/'driver_reimplementation/native'),str(ROOT/'driver_reimplementation/native/scan_indexed.c'),'-o',str(target)],capture_output=True,timeout=45);assert not r.returncode and not r.stderr,r.stderr;lib=C.CDLL(str(target));lib.ix_dither_size.argtypes=[C.c_uint32,C.POINTER(C.c_uint32)];lib.ix_dither_init.argtypes=[C.c_uint32,C.POINTER(Palette),C.c_void_p,C.c_uint32];lib.ix_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];rows=[]
    for kind in ('palette','gray-palette','bw'):
        original=json.loads((HERE/('image-process-sharpen-'+kind+'-probe.json')).read_bytes());o=original['observation'];raw=bytes.fromhex(o['input']);palette=bytes.fromhex(o['palette']);p=Palette();p.count=len(palette)//4;C.memmove(p.colors,palette,len(palette));indices=raw if o['bits']==8 else bytes((raw[y]>>(7-x))&1 for y in range(3) for x in range(3));expanded=b''.join(palette[4*i:4*i+3] for i in indices);filtered=independent(expanded,3,3,3,-1000);n=C.c_uint32();assert not lib.ix_dither_size(3,C.byref(n));state=C.create_string_buffer(n.value);assert not lib.ix_dither_init(3,C.byref(p),state,n.value);wire=bytearray()
        for y in range(3):
            out=C.create_string_buffer(3);assert not lib.ix_dither_row(C.create_string_buffer(filtered[9*y:9*y+9]),3,out,3,state,n.value);wire.extend(out.raw)
        if o['bits']==1:wire=bytes(sum(wire[3*y+x]<<(7-x) for x in range(3)) for y in range(3))
        rows.append(dict(kind=kind,actual=o['pixels'],independent=bytes(wire).hex(),equal=bytes(wire).hex()==o['pixels'],expanded=expanded.hex(),filtered=filtered.hex()))
    (HERE/'indexed-diagnostic.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
