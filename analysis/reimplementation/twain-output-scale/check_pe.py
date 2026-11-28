"""Current inline scale arithmetic in two private PE builds, with ABI guards."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,secrets,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',type=Path,required=True);args=parser.parse_args();host=args.host.absolute();metadata=json.loads((host/'result.json').read_bytes());assert metadata['result'].startswith('PASS-')
    helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('scale_CPU',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    cases=json.loads((HERE/'extent-cases.json').read_bytes());gold=(HERE/'original-extent-vectors.bin').read_bytes();rows=[]
    for arch in ('x86','x64'):
        path=host/arch/'output_scale_private.dll';assert pin(path.read_bytes())=={k:metadata['artifacts'][arch][k] for k in ('bytes','sha256')}
        cpu=engine.CPU(path,arch);m=cpu.mu;extra=0x123400000000 if arch=='x64' else 0
        if extra:m.mem_map(0x20000000+extra,0x800000)
        address=0x20100010+extra;mask=(1<<(64 if extra else 32))-1;calls=0;wire=bytearray()
        def call(values,out):
            nonlocal calls
            calls+=1;m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80)
            cc=cpu.call('os_probe',[v&mask for v in [*values,out]])
            assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return cc
        for r in cases:
            m.mem_write(address-16,b'\xa5'*60);resize,w,h=struct.unpack('<3I',gold[r['offset']:r['offset']+12]);cc=2 if w>65535 or h>65535 else 10 if not w or not h else 0
            actual=call((r['width'],r['height'],r['source_dpi'],r['output_dpi'],r['percent']),address)
            expected=b'\xa5'*12 if cc else struct.pack('<3I',w,h,resize)
            assert actual==cc and bytes(m.mem_read(address-16,60))==b'\xa5'*16+expected+b'\xa5'*32,(arch,r)
            wire.extend(struct.pack('<I',actual)+expected)
        for values in ((0,1,150,150,100),(65536,1,150,150,100),(1,0,150,150,100),(1,1,0,150,100),(1,1,150,0,100),(1,1,32768,150,100),(1,1,150,32768,100),(1,1,150,150,0),(1,1,150,150,-1)):
            m.mem_write(address-16,b'\xa5'*60);assert call(values,address)==10 and bytes(m.mem_read(address-16,60))==b'\xa5'*60
        assert call((1,1,150,150,100),0)==10 and call((1,1,150,150,100),mask-5)==10
        (work/(arch+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,PE=pin(path.read_bytes()),calls=calls,original_extent_cases=len(cases),vectors=pin(wire),full_width_pointers=True,stack_nonvolatile_integer_XMM_FP_control_and_guards_checked=True,OS_imports_executed=False))
    result=dict(result='PASS-current-scale-x86-x64-private-PE-CPU-and-ABI',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
