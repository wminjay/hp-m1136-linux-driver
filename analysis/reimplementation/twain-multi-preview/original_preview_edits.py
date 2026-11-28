"""Original image constructor and actual selected-record/control read path.

Bitmap constructors, storage/OS and UI setters are recording fixtures. The
original CScannedImageData/CImageEdits constructor and getter instructions run.
No original SDK allocation, GUI notifications, Windows or device execution.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('multi_preview_original',HERE.parent/'selected-image-region/original_selected.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
GETTERS={0x10007680,0x100076a0,0x10007690,0x100076c0,0x100076d0,0x100076e0,0x100076f0,0x10007700,0x100076b0,0x10007710}
SETTERS={0x1000d770:6,0x100091a0:2,0x100092b0:4,0x10016be0:3,0x10005f90:7,
         0x100060a0:8,0x100061b0:9,0x100062c0:10,0x1000c280:5,0x1000c2c0:1}
class Original(old.Original):
    def __init__(self):
        self.contract=False;self.bitmap_constructors=0;super().__init__()
    def hook(self,m,a,n,ctx):
        if self.mode=='constructor':
            if a==0x1001bd10:self.returned();return
            if a in self.imports and self.imports[a][1].startswith('??0LBitmap@@'):
                p=m.reg_read(X.UC_X86_REG_ECX);m.mem_write(p,bytes(4));self.bitmap_constructors+=1;self.returned(p);return
        if self.mode=='selected' and self.contract:
            if a in GETTERS:
                # Bypass the older getter-return fixture at this address.
                old.base.DSCrop.hook(self,m,a,n,ctx);return
            if a in SETTERS:
                sp=m.reg_read(X.UC_X86_REG_ESP)
                self.control_values.append((SETTERS[a],struct.unpack('<i',m.mem_read(sp+4,4))[0]))
        super().hook(m,a,n,ctx)
    def construct(self,region):
        self.reset();self.mode='constructor';self.bitmap_constructors=0
        m=self.mu;image=0x20050000;sp=0x20008000
        m.mem_write(image,b'\xa5'*0x800);m.mem_write(0x1007d9cc,struct.pack('<4i',*region))
        m.mem_write(sp,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,image)
        m.emu_start(0x1001c680,0x30000000,count=200000,timeout=2000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4
        assert m.reg_read(X.UC_X86_REG_EAX)==image and self.bitmap_constructors==2
        fields=struct.unpack('<5I',m.mem_read(image+0x790,20));actual=struct.unpack('<4i',m.mem_read(image+0x7a4,16))
        assert fields[1:]==(0,0,0,0) and actual==region
        return dict(region=actual,records_pointer=fields[1],records_count=fields[2],capacity=fields[3],grow=fields[4],bitmap_constructor_fixtures=2)
    def selected_controls(self,defaults,records,mode):
        self.initialize(3,2,1,150,(0,0,20,13),flag=1)
        m=self.mu
        for obj,storage,rows in ((0x1007e00c,0x20047000,defaults),(0x20040790,0x20046000,records)):
            m.mem_write(obj,struct.pack('<5I',0,storage,len(rows),32,0))
            m.mem_write(storage,b''.join(struct.pack('<Ii',*r) for r in rows))
        m.mem_write(0x1007dde6,bytes([mode]));self.control_values=[];self.contract=True
        self.select(0);self.contract=False
        assert len(self.control_values)==10
        assert m.mem_read(0x20047000,len(defaults)*8)==b''.join(struct.pack('<Ii',*r) for r in defaults)
        return dict(defaults=defaults,image_records=records,source_mode_flag=mode,controls=self.control_values)
def main():
    assert not (HERE/'original-preview-edits.json').exists()
    o=Original();constructors=[o.construct(v) for v in ((0,0,8500,11690),(1000,2000,3000,5000),(-1,17,8501,11700))]
    patterns=([],[(2,317),(4,-500),(5,9000),(1,1),(6,200)],[(0,1),(3,683),(7,-91),(8,317),(9,-17),(10,500)],[(2,0),(2,71),(6,100),(6,150)])
    rows=[o.selected_controls(d,r,mode) for d in patterns for r in patterns for mode in (0,1)]
    for row in rows:
        if not row['image_records']:assert all(value==(100 if kind==6 else 0) for kind,value in row['controls'])
    source=HERE.parents[2]/'extracted/catalog/English/ScanDriver/M1130.ds'
    result=dict(result='PASS-original-empty-image-edit-constructor-and-selected-controls',constructor_cases=constructors,selection_cases=rows,
                DS_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),original_selected_getters_executed=True,
                SDK_bitmap_constructors_storage_OS_UI_setters_are_fixtures=True,Windows_execution=False,driver_complete=False)
    (HERE/'original-preview-edits.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS',len(constructors),'original constructors and',len(rows),'original selected-control cases')
if __name__=='__main__':main()
