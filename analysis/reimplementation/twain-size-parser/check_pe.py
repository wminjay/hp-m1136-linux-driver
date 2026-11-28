"""Execute current standalone and fixture PE parser functions and ABI guards."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,secrets,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);a=p.parse_args();host=a.host.absolute();metadata=json.loads((host/'result.json').read_bytes());assert metadata['result'].startswith('PASS-')
    helper=HERE.parent/'palette-quantize/cpu_indexed.py';s=importlib.util.spec_from_file_location('number_CPU',helper);engine=importlib.util.module_from_spec(s);s.loader.exec_module(engine)
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    cases=json.loads((HERE/'number-cases.json').read_bytes());gold=(HERE/'original-number-vectors.bin').read_bytes();rows=[]
    for info in metadata['builds']:
        arch=info['arch'];fixture=info['test_fixture'];label=info['label'];path=host/label/'m1136_number_partial.dll';assert pin(path.read_bytes())=={k:info[k] for k in ('bytes','sha256')}
        cpu=engine.CPU(path,arch);m=cpu.mu;extra=0x123400000000 if arch=='x64' else 0;mask=(1<<(64 if extra else 32))-1
        if extra:m.mem_map(0x20000000+extra,0x800000)
        text=0x20100010+extra;dest=0x20200010+extra;context=0x20201010+extra;callback=cpu.exports['tn_test_space'] if fixture else 0;calls=0;vectors=bytearray();case_indices=[]
        def call(args):
            nonlocal calls
            cw=0x37f if calls&1 else 0x27f;calls+=1
            for reg,value in ((X.UC_X86_REG_FPCW,cw),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,value)
            cc=cpu.call('tn_parse',[v&mask for v in args]);assert m.reg_read(X.UC_X86_REG_FPCW)==cw and m.reg_read(X.UC_X86_REG_FPSW)==0 and m.reg_read(X.UC_X86_REG_MXCSR)==0x1f80;return cc
        for index,row in enumerate(cases):
            if row['callback_calls'] and not fixture:continue
            raw=row['text'].encode('utf-16-le',errors='surrogatepass');n=len(raw);expected=gold[row['offset']:row['offset']+8]
            m.mem_write(text-16,b'\xa5'*(n+48));m.mem_write(text,raw);m.mem_write(dest-16,b'\xa5'*56);m.mem_write(context-16,b'\xa5'*56);m.mem_write(context,struct.pack('<2I',0x1136abcd,0))
            assert not call([text,n//2,callback,context,dest]);actual=bytes(m.mem_read(dest,8));assert actual==expected,(label,index,row,actual.hex(),expected.hex())
            assert bytes(m.mem_read(text-16,n+48))==b'\xa5'*16+raw+b'\xa5'*32
            assert bytes(m.mem_read(dest-16,56))==b'\xa5'*16+expected+b'\xa5'*32
            assert bytes(m.mem_read(context-16,56))==b'\xa5'*16+struct.pack('<2I',0x1136abcd,row['callback_calls'])+b'\xa5'*32
            vectors.extend(actual);case_indices.append(index)
        for first,n,output in ((0,1,dest),(mask-1,4,dest),(text,65536,dest),(text,4,0),(text,4,mask-2)):
            m.mem_write(dest-16,b'\xa5'*56);assert call([first,n,callback,context,output])==10 and bytes(m.mem_read(dest-16,56))==b'\xa5'*56
        m.mem_write(text,struct.pack('<H',0x3000));m.mem_write(dest-16,b'\xa5'*56)
        assert call([text,1,0,context,dest])==10 and bytes(m.mem_read(dest-16,56))==b'\xa5'*56
        m.mem_write(text,struct.pack('<H',0xffff));assert not call([text,1,0,0,dest]) and bytes(m.mem_read(dest,8))==bytes(8)
        m.mem_write(text,'2.5'.encode('utf-16-le'));assert not call([text,3,0,0,text]) and bytes(m.mem_read(text,8))==struct.pack('<d',2.5)
        (work/(label+'-vectors.bin')).write_bytes(vectors);rows.append(dict(label=label,arch=arch,PE=pin(path.read_bytes()),cases=len(case_indices),case_indices=case_indices,calls=calls,vectors=pin(vectors),full_width_text_output_callback_context_pointers_checked=True,stack_nonvolatile_integer_XMM_FP_control_and_buffer_guards_checked=True,OS_imports_executed=False))
    result=dict(result='PASS-current-legacy-number-PE-ABI-and-reference-vectors',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),original_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2));print(str(work))
if __name__=='__main__':main()
