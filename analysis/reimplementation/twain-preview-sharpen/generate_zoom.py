"""SDK fit destination decisions with documented Win32 MulDiv fixtures."""
import itertools,json,random,struct
from original_window import HERE,Zoom
from reference_common import pin
def main():
    z=Zoom();rng=random.Random(0x1136f8);shapes=[(sw,sh,cw,ch) for sw,sh in itertools.product((1,2,3,13,21,32,1275,1754,16384,65535),repeat=2) for cw,ch in ((32,24),(320,240),(1,1),(65535,65535),(2,38))]+[tuple(rng.randrange(1,65536) for _ in range(4)) for _ in range(1000)];rows=[];wire=bytearray()
    for shape in shapes:
        w,h,calls=z.fit(*shape);cc=10 if not w or not h or w>0x7fffffff or h>0x7fffffff else 0;gold=struct.pack('<3I',cc,0xa5a5a5a5 if cc else w,0xa5a5a5a5 if cc else h);rows.append(dict(shape=shape,muldiv=calls,offset=len(wire),**pin(gold)));wire.extend(gold)
    (HERE/'zoom-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-zoom-vectors.bin').write_bytes(wire);(HERE/'zoom-reference.json').write_text(json.dumps(dict(result='ACQUIRED-SDK-viewport-fit-decisions',cases=len(rows),vectors=pin(wire),SDK_sha256=z.sha,MulDiv_is_OS_fixture=True,MulDiv_documentation='https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-muldiv',Windows_execution=False,USB_opened=False,driver_complete=False),indent=2)+'\n');print('acquired',len(rows),'viewport cases')
if __name__=='__main__':main()
