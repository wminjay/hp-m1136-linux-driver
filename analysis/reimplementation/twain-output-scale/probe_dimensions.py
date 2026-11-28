"""Five actual metadata-dimension samples, kept separate from bitmap scaling."""
from pathlib import Path
import json,struct
from original_scale import Scale
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
def main():
    probe=Scale();probe.source_dpi=150;probe.width=3;probe.height=2;m=probe.mu;rows=[]
    for dimension,percent,dpi,units in [(13,50,150,150),(17,50,150,150),(31,150,300,1000),(47,67,2400,1000),(1001,600,19200,1000)]:
        sp=0x20008000;m.mem_write(sp-256,bytes(512));m.mem_write(sp,struct.pack('<Iiidd',0x30000000,dimension,percent,float(dpi),float(units)))
        for reg,n in ((X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_EFLAGS,2)):m.reg_write(reg,n)
        m.emu_start(0x10017160,0x30000000,count=20000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4 and m.reg_read(X.UC_X86_REG_FPCW)==0x27f
        rows.append(dict(dimension=dimension,percent=percent,resolution=dpi,units=units,output=m.reg_read(X.UC_X86_REG_EAX)))
    result=dict(result='ACQUIRED-original-separate-output-dimension-helper-followup',helper='0x10017160',code='nearest(dimension*resolution/units), then signed32 product with percent and truncating division by100',rows=rows,distinction='This metadata/display helper is distinct from final bitmap ApplyScaling rounding. Keep both paths separate when completing original output-dimension UI and earlier-state image metadata.',related={'GetCurrentWidth':'0x10017b90','GetCurrentHeight':'0x10017c10','ImageInfoBuilder':'0x100245f0'},only_five_samples=True,driver_wiring_changed=False,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'dimension-followup.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
