"""Actual CopyBitmapToPreview and preview Apply prefix, storage/GUI fixtures."""
import json,struct
import pefile
from unicorn import x86_const as X
from reference_common import HERE,ROOT,fit_module,pin
class Copy(fit_module.Fit):
    def __init__(self):
        super().__init__();p=pefile.PE(str(ROOT/'extracted/catalog/English/ScanDriver/M1130.ds'));m=self.mu
        callbacks={'GetBitmapWnd':0x30000140,'GetClientRect':0x30000150,'IsAutoPaintEnabled':0x30000160,'EnableAutoPaint':0x30000170,'SetZoomMode':0x30000180,'LoadCursorW':0x30000190,'SetCursor':0x300001a0}
        for group in p.DIRECTORY_ENTRY_IMPORT:
            for s in group.imports:
                if not s.name:continue
                for name,callback in callbacks.items():
                    if name in s.name.decode():m.mem_write(s.address,struct.pack('<I',callback));break
        self.cache=0x200103c8;self.window=0x1007e048;m.mem_write(self.cache,struct.pack('<I',0x20012000));m.mem_write(self.window,struct.pack('<I',0x20013000));m.mem_write(0x200130c0,struct.pack('<I',0x30000120));m.mem_write(0x1007a61c,struct.pack('<I',1));self.events=[]
    def guard(self,m,a,size,ctx):
        sp=m.reg_read(X.UC_X86_REG_ESP);args=lambda n:struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n));this=m.reg_read(X.UC_X86_REG_ECX)
        if a==0x1001bd10:self.ret(0)
        elif a==0x1001cd20:self.ret(0x20010000)
        elif a==0x30000120:
            source=args(1)[0]
            if this==self.cache:assert source==0x20010000;self.cache_shape=(self.sw,self.sh);self.events.append(dict(call='cache.Copy',source='master',shape=self.cache_shape))
            else:assert this==self.window and source==self.cache;self.window_shape=self.cache_shape;self.events.append(dict(call='window.Copy',source='unedited-cache',shape=self.window_shape))
            self.ret(1,4)
        elif a==0x30000130:
            assert this==self.cache;w,h,flags=args(3);assert flags==4;self.cache_shape=(w,h);self.events.append(dict(call='cache.Size',shape=self.cache_shape,flags=flags));self.ret(1,12)
        elif a==0x30000140:assert this==self.window;self.ret(0x1136)
        elif a==0x30000150:
            window,out=args(2);assert window==0x1136;m.mem_write(out,struct.pack('<4I',0,0,self.cw,self.ch));self.ret(1,8)
        elif a==0x30000160:self.ret(1)
        elif a==0x30000170:self.events.append(dict(call='AutoPaint',value=args(1)[0]));self.ret(1,4)
        elif a==0x30000180:self.events.append(dict(call='ZoomMode',args=args(2)));self.ret(1,8)
        elif a==0x30000190:self.ret(0x7f02,8)
        elif a==0x300001a0:self.ret(0x7f00,4)
        elif a==0x10007720:
            target,source,preview,master=args(4);assert this==0x20010790 and target==self.window and preview==1 and master==0x20010000;self.events.append(dict(call='Apply-entry',source_is_cache=source==self.cache,master_shape=(self.sw,self.sh),target_shape=self.window_shape))
        elif 0x10027500<=a<=0x10027677 or 0x10007ce0<=a<0x10007d40 or 0x10007720<=a<0x10007800:return
        else:super().guard(m,a,size,ctx)
    def trace(self,sw,sh,cw,ch,copy_cache):
        self.sw,self.sh,self.cw,self.ch=sw,sh,cw,ch;self.events=[];self.calls=[];m=self.mu;sp=0x20008000;m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.mem_write(sp,struct.pack('<2I',0x30000000,0x20010000));m.emu_start(0x10027500,0x30000000,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4
        m.reg_write(X.UC_X86_REG_ESP,sp);m.mem_write(sp,struct.pack('<3I',0x30000000,self.window,self.cache if copy_cache else 0));m.emu_start(0x10007ce0,0x10007640,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x10007640
        assert self.events[0]['call']=='cache.Copy' and self.events[1]['call']=='cache.Size';return list(self.events)
def main():
    model=Copy();rows=[]
    for shape in ((3,2,32,24),(31,47,32,24),(1275,1754,320,240),(17,1,32,24)):
        for update in (False,True):rows.append(dict(source_shape=shape,update=update,events=model.trace(*shape,update)))
    result=dict(result='OBSERVED-original-fit-cache-copy-before-preview-edits',cases=len(rows),actual_CopyBitmapToPreview_and_Apply_copy_prefix_executed=True,SDK_Copy_Size_and_GUI_are_fixtures=True,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,rows=rows);(HERE/'copy-order-trace.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
