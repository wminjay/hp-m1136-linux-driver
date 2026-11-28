"""Actual acquired CPictWnd orientations and constrained tracker instructions."""
from pathlib import Path
import importlib.util,struct
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('orientation_selection_base',HERE.parent/'twain-selection/original_selection.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class Original(base.Original):
 def __init__(self):super().__init__();self.orientation=0
 def context(self,*args):
  super().context(*args);assert 0<=self.orientation<8;self.put(0x200100fc,(0,90,180,-90)[self.orientation&3]);self.mu.mem_write(0x20010100,bytes([self.orientation>>2]))
 def constrained(self,clip,minimum,handle,rect,ratio):
  self.mu.mem_write(0x20013000,bytes(0x80));self.put(0x20013008,*rect);self.put(0x2001304c,*clip);self.put(0x20013018,*minimum);self.mu.mem_write(0x2001305c,b'\x01');self.mu.mem_write(0x20013060,struct.pack('<d',ratio));self.run(0x10028f40,(handle,0x20013008),this=0x20013000);assert self.mu.reg_read(base.X.UC_X86_REG_ESP)==0x2000800c;return self.rect(0x20013008)
if __name__=='__main__':
 o=Original()
 for n in range(8):
  o.orientation=n;b=[0,19,320,459];roi=[1000,2000,3000,5000];r=o.to_tracker(b,8500,11690,roi)['tracker'];print(n,r,o.from_tracker(b,8500,11690,roi,r,r))
 for n in range(9):print('ratio',n,o.constrained([1,1,319,439],[38,38],n,[50,70,200,300],1.5))
