"""Current private/bound Size math, tracker and numeric parsing CPU/ABI checks."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,re,secrets,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(p):return json.loads(p.read_bytes())
def main():
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);a=p.parse_args();host=a.host.absolute();metadata=read(host/'result.json');assert metadata['result'].startswith('PASS-')
    helper=HERE.parent/'palette-quantize/cpu_indexed.py';s=importlib.util.spec_from_file_location('Size_CPU',helper);engine=importlib.util.module_from_spec(s);s.loader.exec_module(engine)
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    edits=read(HERE/'edit-cases.json');editgold=(HERE/'original-edit-vectors.bin').read_bytes();trackers=read(HERE/'tracker-cases.json');trackergold=(HERE/'original-tracker-vectors.bin').read_bytes();ratios=read(HERE/'ratio-cases.json');ratiogold=(HERE/'original-ratio-vectors.bin').read_bytes()
    numbers=read(HERE.parent/'twain-size-parser/number-cases.json');numbergold=(HERE.parent/'twain-size-parser/original-number-vectors.bin').read_bytes();dimensions=read(HERE.parent/'twain-size-edit/dimension-cases.json');dimensiongold=(HERE.parent/'twain-size-edit/original-dimension-vectors.bin').read_bytes();rows=[]
    for arch in ('x86','x64'):
        for artifact in ('math','bound'):
            folder=host/arch if artifact=='math' else HERE/'windows'/('capture-'+arch);path=folder/('dimensions_private.dll' if artifact=='math' else 'm1136_twain_capture_partial.ds');info=metadata['artifacts'][arch] if artifact=='math' else read(folder/'build-result.json');assert pin(path.read_bytes())=={k:info[k] for k in ('bytes','sha256')}
            cpu=engine.CPU(path,arch);m=cpu.mu;extra=0x123400000000 if arch=='x64' else 0;mask=(1<<(64 if extra else 32))-1
            if extra:m.mem_map(0x20000000+extra,0x800000)
            names=('tz_edit','tz_edit_physical','tz_scaled_ratio','ts_numeric_resize','ts_minimum','tn_parse','td_prepare')
            if artifact=='bound':
                table=(folder/'private-symbols.map').read_text()
                for name in names:
                    found=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert found,name;cpu.exports[name]=int(found[1],16)
            base=0x20100010+extra;source=base;physical=base+128;bounds=base+256;tracker=base+384;result=base+512;rectangle=base+640;scalar=base+768;context=base+896;text=0x20200010+extra;calls=0;wire=bytearray();numeric_calls=0;accepted=0
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,value in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,value)
                cc=cpu.call(name,[v&mask for v in args]);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return cc
            def prepare(address,raw,total):m.mem_write(address-16,b'\xa5'*(total+48));m.mem_write(address,raw)
            def unchanged(address,raw,total):assert bytes(m.mem_read(address-16,total+48))==b'\xa5'*16+raw+b'\xa5'*(total-len(raw)+32)
            for index,r in enumerate(edits):
                raw=bytes.fromhex(r['input']);expected=editgold[r['offset']:r['offset']+80];praw=struct.pack('<2d',*r['physical']);braw=struct.pack('<4i',*r['bounds']);traw=struct.pack('<4i',*r['tracker'])
                for address,data in ((source,raw),(physical,praw),(bounds,braw),(tracker,traw)):prepare(address,data,len(data))
                prepare(result,b'',64);args=[source,physical,result] if r['mode'] else [source,result];assert not call('tz_edit_physical' if r['mode'] else 'tz_edit',args);assert bytes(m.mem_read(result,64))==expected[:64],(arch,artifact,index)
                if struct.unpack_from('<I',expected,48)[0]:
                    accepted+=1;prepare(rectangle,b'',16);assert not call('ts_numeric_resize',[bounds,tracker,result+16,rectangle]);actual=bytes(m.mem_read(rectangle,16));unchanged(rectangle,expected[64:],16)
                else:actual=traw
                assert actual==expected[64:];wire.extend(expected[:64]+actual)
                for address,data in ((source,raw),(physical,praw),(bounds,braw),(tracker,traw)):unchanged(address,data,len(data))
                unchanged(result,expected[:64],64)
            for index,r in enumerate(trackers):
                braw=struct.pack('<4i',*r['bounds']);traw=struct.pack('<4i',*r['tracker']);fraw=struct.pack('<2d',*r['factors']);expected=trackergold[r['offset']:r['offset']+24]
                for address,data in ((bounds,braw),(tracker,traw),(physical,fraw)):prepare(address,data,len(data))
                prepare(rectangle,b'',16);assert not call('ts_numeric_resize',[bounds,tracker,physical,rectangle]);assert bytes(m.mem_read(rectangle,16))==expected[:16]
                if not all(r['minimum']):
                    prepare(scalar,b'',8);assert not call('ts_minimum',[bounds,scalar,scalar+4]);assert bytes(m.mem_read(scalar,8))==expected[16:];unchanged(scalar,expected[16:],8)
                else:assert struct.pack('<2I',*r['minimum'])==expected[16:]
                for address,data in ((bounds,braw),(tracker,traw),(physical,fraw)):unchanged(address,data,len(data))
                unchanged(rectangle,expected[:16],16);wire.extend(expected)
            for r in ratios:
                prepare(scalar,b'',8);assert not call('tz_scaled_ratio',[r['width'],r['height'],r['percent'],r['orientation'],scalar]);expected=ratiogold[r['offset']:r['offset']+8];unchanged(scalar,expected,8);wire.extend(expected)
            callback=cpu.exports['tn_test_space'] if artifact=='math' else 0
            for index,r in enumerate(numbers):
                if r['callback_calls'] and not callback:continue
                raw=r['text'].encode('utf-16-le',errors='surrogatepass');expected=numbergold[r['offset']:r['offset']+8];prepare(text,raw,len(raw));prepare(scalar,b'',8);prepare(context,struct.pack('<2I',0x1136abcd,0),8)
                assert not call('tn_parse',[text,len(raw)//2,callback,context,scalar]);unchanged(scalar,expected,8);unchanged(text,raw,len(raw));unchanged(context,struct.pack('<2I',0x1136abcd,r['callback_calls']),8);wire.extend(expected);numeric_calls+=1
            for r in dimensions[::257]:
                prepare(result,b'',232);args=[r[n] for n in ('width','height','dpi','percent','unit','rotated','legal')]+[result];assert not call('td_prepare',args);raw=bytes(m.mem_read(result,232));expected=dimensiongold[r['offset']:r['offset']+228];assert raw[:36]+raw[40:]==expected and raw[36:40]==bytes(4);unchanged(result,raw,232);wire.extend(expected)
            for name,args in (('tz_edit',[0,result]),('tz_edit_physical',[source,0,result]),('tz_edit_physical',[source,mask-2,result]),('tz_scaled_ratio',[1,1,1,0,scalar]),('ts_numeric_resize',[0,tracker,physical,rectangle]),('tn_parse',[0,1,0,0,scalar])):
                prepare(result,b'',64);prepare(rectangle,b'',16);prepare(scalar,b'',8);assert call(name,args)==10;unchanged(result,b'',64);unchanged(rectangle,b'',16);unchanged(scalar,b'',8)
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),calls=calls,edit_cases=len(edits),accepted_tracker_calls=accepted,standalone_tracker_cases=len(trackers),ratio_cases=len(ratios),numeric_text_cases=numeric_calls,dimension_integration_samples=len(dimensions[::257]),vectors=pin(wire),full_width_pointers_callback_context_stack_nonvolatile_integer_XMM_FP_control_and_buffer_guards_checked=True,OS_imports_executed=False))
    result=dict(result='PASS-connected-Size-current-private-and-bound-PE-core-ABI',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),original_full_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2));print(str(work))
if __name__=='__main__':main()
