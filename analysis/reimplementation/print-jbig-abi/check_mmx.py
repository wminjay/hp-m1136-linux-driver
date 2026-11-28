"""Check executed MMX steps against explicit integer lane semantics."""
import json
from pathlib import Path
import struct
import capstone
import pefile
from unicorn import x86_const as X
from original_codec import Original,ROOT,SHA


class Checked(Original):
    def __init__(self,simd=True):
        super().__init__(simd)
        p=pefile.PE(str(ROOT/'extracted/drv32/HPM1210GC.dll'))
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32);md.detail=True
        self.instructions={i.address:i for i in md.disasm(p.get_data(0x8fa10,0x90eed-0x8fa10),0x1008fa10)}
        self.pending=None;self.checked=0;self.mismatch=None
    def value(self,i,o):
        if o.type==capstone.x86.X86_OP_IMM:return o.imm
        if o.type==capstone.x86.X86_OP_REG:
            name=i.reg_name(o.reg)
            if name.startswith('mm'):return self.mu.reg_read(X.UC_X86_REG_FP0+int(name[2:]))[0]
            return self.mu.reg_read(getattr(X,'UC_X86_REG_'+name.upper()))
        addr=o.mem.disp
        for r,scale in ((o.mem.base,1),(o.mem.index,o.mem.scale)):
            if r:addr+=self.mu.reg_read(getattr(X,'UC_X86_REG_'+i.reg_name(r).upper()))*scale
        return int.from_bytes(self.mu.mem_read(addr&0xffffffff,o.size),'little')
    @staticmethod
    def lanes(n,bits):return [(n>>(i*bits))&((1<<bits)-1) for i in range(64//bits)]
    @staticmethod
    def packed(v,bits):return sum((x&((1<<bits)-1))<<(i*bits) for i,x in enumerate(v))
    def expected(self,i):
        a,b=(self.value(i,o) for o in i.operands);op=i.mnemonic
        if op in ('movq','movd'):return b&((1<<(8*i.operands[0].size))-1)
        if op=='pand':return a&b
        if op=='pandn':return ~a&b&0xffffffffffffffff
        if op=='por':return a|b
        if op=='pxor':return a^b
        if op.startswith(('psll','psrl')):
            bits={'w':16,'d':32,'q':64}[op[-1]]
            return self.packed([0 if b>=bits else v<<b if op.startswith('psll') else v>>b for v in self.lanes(a,bits)],bits)
        if op in ('pcmpgtd','pcmpeqd','pcmpeqw','paddd'):
            bits=16 if op.endswith('w') else 32;mask=(1<<bits)-1;result=[]
            for x,y in zip(self.lanes(a,bits),self.lanes(b,bits)):
                if op=='paddd':v=(x+y)&mask
                elif op.startswith('pcmpeq'):v=mask if x==y else 0
                else:
                    signed=lambda n:n-(1<<bits) if n&(1<<(bits-1)) else n
                    v=mask if signed(x)>signed(y) else 0
                result.append(v)
            return self.packed(result,bits)
        if op.startswith('punpckl'):
            bits={'bw':8,'wd':16,'dq':32}[op[-2:]];v=[]
            for x,y in zip(self.lanes(a,bits)[:32//bits],self.lanes(b,bits)[:32//bits]):v.extend((x,y))
            return self.packed(v,bits)
        if op=='packsswb':
            words=self.lanes(a,16)+self.lanes(b,16)
            return self.packed([max(-128,min(127,w-65536 if w&32768 else w)) for w in words],8)
        raise ValueError((hex(i.address),op,i.op_str))
    def hook(self,m,address,size,data):
        if self.pending:
            i,expected,values=self.pending;actual=self.value(i,i.operands[0]);self.pending=None;self.checked+=1
            if actual!=expected:
                self.mismatch=dict(address=hex(i.address),instruction=i.mnemonic+' '+i.op_str,bytes=i.bytes.hex(),
                                   operands=values,expected=expected,actual=actual,checked=self.checked)
                m.emu_stop();return
        super().hook(m,address,size,data)
        i=self.instructions.get(address)
        if i and 'mm' in i.op_str:
            self.pending=(i,self.expected(i),[self.value(i,o) for o in i.operands])


def main():
    import random
    results=[]
    for options,tx,simd in ((64,0,True),(92,0,True),(64,-5,False),(0,0,False)):
        w,h,l=128,3,3;raw=random.Random(1136).randbytes(w//8*h);bih=struct.pack('>4B3I4B',0,0,1,0,w,h,l,16,0,3,options)
        model=Checked(simd)
        try:model.encode(bih,raw,w//8,(3,),tx=tx)
        except AssertionError:
            if not model.mismatch:raise
        results.append(dict(options=options,tx=tx,simd=simd,checked=model.checked,mismatch=model.mismatch))
    result=dict(original_sha256=SHA,rows=results)
    (Path(__file__).parent/'MMX-integer-step-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
