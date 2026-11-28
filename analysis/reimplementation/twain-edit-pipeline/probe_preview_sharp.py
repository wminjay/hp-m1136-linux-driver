"""Execute the acquired Apply preview-sharpen parameter branch and CRT math.
GetHeight is a dimension fixture. No image operation, OS/SDK loading or USB.
"""
from pathlib import Path
import hashlib,json,math,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main(levels=None,profiles=None,output="preview-sharp-compensation.json"):
    path=ROOT/'extracted/catalog/English/ScanDriver/M1130.ds';raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253';p=pefile.PE(data=raw);m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);base=0x10000000;m.mem_map(base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,p.get_memory_mapped_image());m.mem_map(0x20000000,0x20000);m.mem_map(0x30000000,4096);callback=0x30000100;m.mem_write(0x10055348,struct.pack('<I',callback));current={};calls=0
    def hook(mu,a,size,_):
        nonlocal calls
        if a==callback:
            calls+=1;ptr=mu.reg_read(X.UC_X86_REG_ECX);assert ptr in (0x20012000,0x20013000);value=current['target'] if ptr==0x20012000 else current['master'];sp=mu.reg_read(X.UC_X86_REG_ESP);ret=struct.unpack('<I',mu.mem_read(sp,4))[0];mu.reg_write(X.UC_X86_REG_EAX,value);mu.reg_write(X.UC_X86_REG_ESP,sp+4);mu.reg_write(X.UC_X86_REG_EIP,ret);return
        assert base<=a<base+p.OPTIONAL_HEADER.SizeOfImage,hex(a)
    m.hook_add(unicorn.UC_HOOK_CODE,hook);rows=[]
    for level in (levels if levels is not None else (-1000,-999,-683,-1,0,1,683,999,1000)):
        for target,master in (profiles if profiles is not None else ((1,4),(2,8),(3,4),(3,2),(4,4),(5,4),(1,65535),(1275,1754),(1754,1754))):
            for pixel,preview,has_master in ((0,1,1),(1,1,1),(2,1,1),(3,1,1),(2,0,1),(2,1,0)):
                current.update(target=target,master=master);sp=0x20008000;m.mem_write(sp-256,bytes(512));m.mem_write(sp+0x24,struct.pack('<2I',preview,0x20013000 if has_master else 0));m.mem_write(0x20011000,struct.pack('<Ii',3,level));m.mem_write(0x1007a514,struct.pack('<H',pixel));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ESI,0x20012000);m.reg_write(X.UC_X86_REG_EDI,0x20011000);m.reg_write(X.UC_X86_REG_EBX,callback);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_EFLAGS,2)
                m.emu_start(0x10007aa0,0x10007b10,timeout=3000000,count=100000);assert m.reg_read(X.UC_X86_REG_EIP)==0x10007b10 and m.reg_read(X.UC_X86_REG_ESP)==sp and m.reg_read(X.UC_X86_REG_ESI)==0x20012000
                observed=m.reg_read(X.UC_X86_REG_EDI);observed=observed-(1<<32) if observed>=1<<31 else observed;scaled=preview==1 and has_master and target<master and pixel!=3;expected=int(level*math.sqrt(target/master)) if scaled else level
                assert observed==expected,(level,target,master,pixel,preview,has_master,observed,expected);rows.append(dict(level=level,target_height=target,master_height=master,pixel=pixel,preview=preview,has_master=has_master,effective=observed,scaled=bool(scaled)))
    result=dict(result='OBSERVED-original-Apply-preview-sharpen-height-compensation',cases=len(rows),GetHeight_fixture_calls=calls,formula='truncate_toward_zero(level * sqrt(target_height / master_height)) when preview && master && target_height < master_height && requested_pixel != 3; otherwise level',actual_branch_and_sqrt_and_ftol_instructions_executed=True,FPU_control_word='0x027f',whole_Apply_executed=False,full_original_UI_sequence_verified=False,current_full_preview_compensation_implemented=False,Windows_execution=False,USB_opened=False,driver_complete=False,rows=rows);(HERE/output).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
