"""Actual SDK reverse/sharpen order, without assuming the operators commute."""
from pathlib import Path
import hashlib,json,struct
from unicorn import x86_const as X
from probe_image_process import Probe,HERE
class Ordered(Probe):
    def __init__(self):super().__init__();self.arena=0x20100000
    def allocate(self,n,zero=False,runtime=False):
        assert 0<n<=0x80000;address=self.arena;self.arena+=(n+32+4095)&~4095;assert self.arena<0x201f0000
        (self.runtime_allocations if runtime else self.allocations)[address]=n;self.mu.mem_write(address,(bytes(n) if zero else b'\xa5'*n)+b'\xa5'*32);return address
    def call(self,address,args):
        m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*(v&0xffffffff for v in args)));m.reg_write(X.UC_X86_REG_ESP,sp);registers=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in registers:m.reg_write(r,0x51515151)
        m.emu_start(address,0x30000000,timeout=20000000,count=20000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4*(len(args)+1) and m.reg_read(X.UC_X86_REG_EAX)==1 and all(m.reg_read(r)==0x51515151 for r in registers)
    def run_order(self,row,records):
        raw=bytes.fromhex(row['input']);palette=bytes.fromhex(row['palette']);self.frame(raw,row['w'],row['h'],row['bits'],palette,0)
        for kind,value in records:
            if kind=='sharp':self.call(0x10026150,[0x20010000,value])
            elif kind=='mirror':self.call(self.krn_exports['L_ReverseBitmap'],[0x20010000])
            else:raise AssertionError(kind)
        fields=struct.unpack('<42I',self.mu.mem_read(0x20010000,168));packed=(row['w']*row['bits']+7)//8;assert fields[3:6]==(row['w'],row['h'],row['bits']);assert self.freed==set(self.allocations) and not self.global_handles;return b''.join(bytes(self.mu.mem_read(fields[2]+y*fields[6],packed)) for y in range(row['h']))
def main():
    cases=json.loads((HERE/'indexed-cases.json').read_bytes());selected=[r for r in cases if r['family'] in ('random-5','random-256','gray-permutation','bw-color') and r['order']==1 and (r['w'],r['h']) in ((5,4),(9,4)) and r['level'] in (-1000,683)];rows=[]
    for row in selected:
        first=Ordered();before=first.run_order(row,[('mirror',1),('sharp',row['level'])]);second=Ordered();after=second.run_order(row,[('sharp',row['level']),('mirror',1)]);rows.append(dict(family=row['family'],w=row['w'],h=row['h'],bits=row['bits'],level=row['level'],input=row['input'],palette=row['palette'],mirror_then_sharpen=before.hex(),sharpen_then_mirror=after.hex(),different=before!=after))
    result=dict(result='OBSERVED-original-SDK-mirror-sharpen-order',cases=len(rows),counterexamples=sum(r['different'] for r in rows),rows=rows,actual_public_reverse_and_sharpen_executed=True,heap_TLS_single_thread_locks_clip_and_no_status_are_fixtures=True,ntdll_and_unicows_absent=True,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'geometry-order-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
