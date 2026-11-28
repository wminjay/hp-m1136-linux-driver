"""Actual original apply-thread branch selection; edit/crop and memory sinks recorded."""
from pathlib import Path
import importlib.util,json,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('crop_transfer_DS',HERE.parent/'twain-layout-roi/original_roi.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Thread(base.Original):
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if self.mode=='transfer-branch':
            if a==0x1001e510:self.returned(0x20040000 if self.has_image else 0);return
            if a==0x10007f10:
                bitmap,rect,dpi=struct.unpack('<3I',m.mem_read(sp+4,12));units=struct.unpack('<d',m.mem_read(sp+16,8))[0]
                assert bitmap==0x20040000 and dpi==150 and units==1000
                self.events.append(dict(call='CropImage',region=struct.unpack('<4i',m.mem_read(rect,16)),dpi=dpi,units=units));self.returned(1,20);return
            if a==0x10007720:
                args=struct.unpack('<4I',m.mem_read(sp+4,16));assert args==(0x20040000,0,0,0)
                self.events.append(dict(call='Apply',edit_list=hex(m.reg_read(X.UC_X86_REG_ECX)),preview=False));self.returned(1,16);return
            if a in self.imports:
                name=self.imports[a][1]
                if 'SetMemoryThresholds@LMemoryFile' in name:
                    args=struct.unpack('<6I',m.mem_read(sp+4,24));assert args==(0xffffffe7,0x10000000,0,0,0,3);self.returned(1);return
                if 'GetXResolution@LBitmapBase' in name:self.returned(150);return
        super().hook(m,a,n,context)
    def branch(self,feeder,has_image=True):
        self.reset();self.mode='transfer-branch';self.has_image=has_image;self.events=[];m=self.mu;sp=0x20008000
        m.mem_write(0x1007dde6,bytes([int(feeder)]));m.mem_write(0x200407a4,struct.pack('<4i',0,0,20,13));m.mem_write(sp,struct.pack('<2I',0x30000000,0));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x10026e20,0x30000000,count=10000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+8
        assert [r['call'] for r in self.events]==([] if not has_image else ['CropImage','Apply'] if feeder else ['Apply'])
        if has_image:assert self.events[-1]['edit_list']==('0x20040790' if feeder else '0x1007e00c')
        return self.events
def main():
    o=Thread();rows=[dict(feeder=feeder,has_image=image,events=o.branch(feeder,image)) for feeder in (False,True) for image in (False,True)]
    result=dict(result='PASS-original-final-apply-thread-flatbed-and-feeder-branches',DS_sha256=o.sha,cases=len(rows),rows=rows,actual_thread_branch_instructions_executed=True,first_image_lookup_memory_threshold_edit_and_crop_calls_are_recording_fixtures=True,whole_original_transfers_and_Windows_not_executed=True,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'transfer-branch-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
