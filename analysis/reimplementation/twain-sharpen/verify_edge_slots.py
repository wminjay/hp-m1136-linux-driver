"""Actual SDK handling of indices outside a short palette's declared count."""
import ctypes as C,json
from verify_indexed import HERE,ROOT,Probe,Page,Palette,pin
def main():
    reference=HERE/'indexed-reference-20261128-024955-651e01';saved=json.loads((reference/'result.json').read_bytes())
    for n,wanted in saved['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    lib=C.CDLL(str(reference/'reference.dylib'));lib.shi_workspace.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_int32,C.POINTER(C.c_uint32)];lib.shi_apply.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_int32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];rows=[]
    for name,colors in [('gray3',[(v,v,v,0) for v in (0,85,170)]),('color5',[(i*43,i*29,i*61,0) for i in range(5)]),('gray16',[(i*17,)*3+(0,) for i in range(16)])]:
        pal=b''.join(bytes(c) for c in colors);raw=bytes((0,len(colors)-1,len(colors),255,1,2))
        for level in (-1000,1000):
            model=Probe();o=model.frame(raw,3,2,8,pal,level);original=bytes.fromhex(o['pixels']);p=Palette();p.count=len(colors);C.memmove(p.colors,pal,len(pal));source=C.create_string_buffer(raw);page=Page(C.addressof(source),None,6,3,2,3,150,150,3);need=C.c_uint32();assert not lib.shi_workspace(C.byref(page),C.byref(p),level,C.byref(need));scratch=C.create_string_buffer(need.value);out=C.create_string_buffer(6);assert not lib.shi_apply(C.byref(page),C.byref(p),level,out,6,scratch,need.value) and out.raw==original;rows.append(dict(family=name,palette=pal.hex(),input=raw.hex(),level=level,original=original.hex(),independent=out.raw.hex()))
    result=dict(result='PASS-original-SDK-outside-short-palette-slots',cases=len(rows),rows=rows,actual_SDK_conversion_filter_and_dither=True,unused_palette_context_slots_are_zero=True,heap_TLS_locks_clip_and_status_are_fixtures=True,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'edge-slot-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
