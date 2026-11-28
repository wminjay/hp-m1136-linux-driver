"""Execute the original ScanToLeadBitmap paper branch that forces300dpi.

Only this bounded instruction region executes. ADF paper query and logging
are fixtures; no scanner, USB, complete acquisition function or OS runs.
"""
from pathlib import Path
import importlib.util,itertools,json,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('transition_original',HERE/'original_transitions.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Original(base.Original):
    def hook(self,m,a,n,c):
        if self.transition and a==0x100027d0:self.queries+=1;self.returned(self.paper_present);return
        super().hook(m,a,n,c)
    def observe(self,shared,paper,dpi):
        self.seed(2,'rgb',shared,0,1,dpi);self.reset();self.queries=0;self.paper_present=paper;m=self.mu
        for a,v in ((0x1007a538,0xa5a50000|dpi),(0x1007a540,0x5a5a0000|dpi)):
            m.mem_write(a,struct.pack('<I',v))
        m.mem_write(0x1007dde1,b'\0');m.reg_write(X.UC_X86_REG_ESI,300);m.reg_write(X.UC_X86_REG_EBP,0x20070000);m.reg_write(X.UC_X86_REG_ESP,0x20008000)
        m.emu_start(0x1001fe40,0x1001fe75,count=20000,timeout=2000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x1001fe75 and m.reg_read(X.UC_X86_REG_ESP)==0x20008000
        x,y=[int.from_bytes(m.mem_read(a,4),'little') for a in (0x1007a538,0x1007a540)]
        actual=300 if shared and paper else dpi
        assert (x,y)==(0xa5a50000|actual,0x5a5a0000|actual)
        assert m.mem_read(0x1007dde6,1)==bytes([int(bool(shared and paper))])
        assert m.mem_read(0x1007dde1,1)==bytes([int(bool(shared and paper))]) and self.queries==shared
        return dict(shared=shared,paper_query_fixture=paper,input_dpi=dpi,x_dpi=x&65535,y_dpi=y&65535,paper_flag=int(bool(shared and paper)),paper_queries=self.queries)
def main():
    path=HERE/'original-shared-preview.json';assert not path.exists();o=Original();rows=[o.observe(*v) for v in itertools.product((0,1),(0,1),(75,150,300,600,2400,19200))]
    result=dict(result='PASS-original-shared-paper-300dpi-instruction-region',cases=len(rows),DS_sha256=o.sha,rows=rows,complete_acquisition_executed=False,paper_query_and_logging_are_fixtures=True,USB_opened=False,Windows_execution=False,driver_complete=False)
    path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
