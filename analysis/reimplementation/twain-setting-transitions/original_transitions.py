"""Execute original format/resolution guards, panel reset and flush control flow.

Original scalar edit wrappers and vector flush run with reserved resident
storage. SDK bitmap queries, CString/resource storage, modal return, OS/MFC
widgets, display/size refresh and worker-free UI pumping are explicit fixtures.
"""
from pathlib import Path
import importlib.util,itertools,json,struct,sys
from unicorn import x86_const as X
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('settings_transition_edits',HERE.parent/'scan-image-edits/original_image_edits.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
IDS={2:0x8016,3:0x8017,1:0x801a,0:0x801b}
RECORDS=[(0,1),(2,17),(4,-31),(3,37),(7,41),(8,-43),(9,47),(10,53),(6,150)]
class Original(base.Original):
    def __init__(self):self.transition=False;super().__init__()
    def hook(self,m,a,n,c):
        if self.transition:
            sp=m.reg_read(X.UC_X86_REG_ESP);ecx=m.reg_read(X.UC_X86_REG_ECX)
            arg=lambda i=1:struct.unpack('<I',m.mem_read(sp+4*i,4))[0]
            if a in (0x10014dde,0x10015411):self.mode='image-edits'
            if a==0x1001e250:self.effects.append('flush');self.mode='images'
            if a==0x1003300a:self.returned(0x20084000);return
            if a==0x30000b00:self.returned(0x20084200);return
            if a==0x10032fff:self.returned(0,4);return
            if a in (0x100014b0,0x10001520):
                if a==0x10001520:m.mem_write(ecx,struct.pack('<I',0x20084210))
                self.returned(ecx);return
            if a in (0x10001900,0x100142b0):self.returned(0,4);return
            if a==0x100125b0:self.returned(0,8);return
            if a==0x1002d325:self.effects.append('prompt');assert arg(3)==0x31;self.returned(self.reply,12);return
            if a==0x30000a00:self.returned(int(self.image=='gray'));return
            if a==0x30000a10:self.effects.append('clear-display');self.returned(0,4);return
            if a==0x1003192f:
                index=self.panels.index(ecx);was=self.enabled[index];self.enabled[index]=bool(arg());self.effects.append(['panel',index,int(self.enabled[index])]);self.returned(int(not was),4);return
            if a in (0x10005f90,0x100060a0,0x100061b0,0x100062c0,0x100091a0,0x100092b0,0x10016be0,0x100043a0):self.returned(0,4);return
            if a in (0x10012640,0x10022290,0x1000d950,0x1000ea90):
                if a==0x1000ea90:self.effects.append('restore-dpi')
                self.returned();return
            if a in (0x1000c2e0,0x10010a40,0x10011ad0):self.returned(0,4);return
            if a==0x10031771:self.returned(0,4);return
            if a==0x100318f3:self.returned(0,4);return
            if a==0x100170e0:
                value=arg();self.effects.append(['dpi',value]);self.returned(self.resolutions.index(value) if value in self.resolutions else -1,4);return
            if a in self.imports:
                name=self.imports[a][1]
                if 'GetBitsPerPixel@LBitmapBase' in name:self.returned(8 if self.image=='indexed' else 24);return
                if 'GetXResolution@LBitmapBase' in name:self.returned(self.dpi);return
                if name in ('LoadCursorW','SetCursor'):self.returned(0,8 if name=='LoadCursorW' else 4);return
        super().hook(m,a,n,c)
    def seed(self,old,image,source,paper,reply,dpi):
        self.initialize_edits([RECORDS[:],RECORDS[:],RECORDS[:]],0,int(paper));m=self.mu
        self.image=image;self.reply=reply;self.dpi=dpi;self.effects=[];self.transition=True
        self.panels=[0x20070000+i*0x1000 for i in range(4)]
        # color, tone, sharpen, threshold: the settled old mode's panel facts.
        self.enabled=[old>=2,old!=0,old!=0,old==0]
        for address,value,size in ((0x1007dbce,source,1),(0x1007dde6,paper,1),(0x20050114,0,4)):
            m.mem_write(address,value.to_bytes(size,'little'))
        if image=='none':m.mem_write(0x1007ecf0,struct.pack('<I',0x20020000));m.mem_write(0x1007e004,bytes(4));m.mem_write(0x1007a55c,struct.pack('<i',-1))
        m.mem_write(0x20030114,struct.pack('<I',0x30000a00))
        for offset,panel in zip((0x184,0x17c,0x180,0x18c),self.panels):m.mem_write(0x20040000+offset,struct.pack('<I',panel))
        m.mem_write(0x20040178,struct.pack('<I',0x20074000));m.mem_write(0x200401a0,struct.pack('<I',0x20075000));m.mem_write(0x20075000,struct.pack('<I',0x20076000));m.mem_write(0x200761c4,struct.pack('<I',0x30000a10))
        m.mem_write(0x20084000,struct.pack('<I',0x20084100));m.mem_write(0x2008410c,struct.pack('<I',0x30000b00));m.mem_write(0x20084200,bytes(32))
        self.resolutions=(75,100,150,200,300,600,1200,2400,4800,9600,19200)
        for a in (0x1007d954,0x1007d928):m.mem_write(a,struct.pack('<11H',*self.resolutions))
    def format(self,old,target,image,source,paper,reply=1):
        self.seed(old,image,source,paper,reply,150)
        rc=self.invoke(0x10014990,(IDS[target],),this=0x20040000,pop=4)
        return dict(old=old,target=target,image=image,source=source,paper=paper,reply=reply,accepted=bool(rc&255),enabled=list(map(int,self.enabled)),effects=self.effects,records=self.records(),remaining=self.state()[0])
    def resolution(self,current,target,source,paper,reply=1):
        self.seed(2,'rgb' if current else 'none',source,paper,reply,current)
        self.invoke(0x10015250,(target,),this=0x20040074,pop=4)
        return dict(current=current,target=target,source=source,paper=paper,reply=reply,effects=self.effects,remaining=self.state()[0])
def main():
    assert not (HERE/'original-transitions.json').exists();o=Original()
    formats=[]
    for values in itertools.product(range(4),range(4),('rgb','gray','indexed','none'),(0,1),(0,1),(0,1,2)):
        row=o.format(*values);prompt=row['source'] and row['paper'] and IDS[row['target']]<dict(rgb=0x8016,gray=0x801a,indexed=0x8017,none=0x8016)[row['image']]
        assert ('prompt' in row['effects'])==bool(prompt),row
        assert row['accepted']==(not prompt or row['reply']!=2),row
        assert ('flush' in row['effects'])==bool(prompt and row['reply']!=2),row
        formats.append(row)
    resolutions=[]
    for values in itertools.product((0,75,150,300,600,1200,2400),o.resolutions,(0,1),(0,1),(0,1,2)):
        row=o.resolution(*values);current=row['current'] or 19200;prompt=row['source'] and row['paper'] and current<1200 and row['target']>2*current
        assert ('prompt' in row['effects'])==bool(prompt),row
        assert ('flush' in row['effects'])==bool(prompt and row['reply']!=2),row
        assert ('restore-dpi' in row['effects'])==bool(prompt and row['reply']==2),row
        resolutions.append(row)
    v=dict(result='PASS-original-format-DPI-transition-control-flow-with-explicit-boundaries',DS_sha256=o.sha,formats=formats,resolutions=resolutions,format_cases=len(formats),resolution_cases=len(resolutions),actual_scalar_edits_and_vector_flush=True,SDK_OS_MFC_CString_resource_dialog_and_display_boundaries_are_fixtures=True,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'original-transitions.json').write_text(json.dumps(v,indent=2)+'\n');print(json.dumps({k:v for k,v in v.items() if k not in ('formats','resolutions')},indent=2))
if __name__=='__main__':main()
