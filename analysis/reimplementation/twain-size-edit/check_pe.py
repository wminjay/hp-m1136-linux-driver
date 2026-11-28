"""Current dimensions/formatting in import-free helpers and actual bound PEs."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,re,secrets,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);a=p.parse_args();host=a.host.absolute();metadata=json.loads((host/'result.json').read_bytes());assert metadata['result'].startswith('PASS-')
    helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('dimension_CPU',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    dimensions=json.loads((HERE/'dimension-cases.json').read_bytes());gold=(HERE/'original-dimension-vectors.bin').read_bytes();formats=json.loads((HERE.parent/'twain-output-dimensions/format-cases.json').read_bytes());formatgold=(HERE.parent/'twain-output-dimensions/original-format-vectors.bin').read_bytes();edits=json.loads((HERE/'edit-cases.json').read_bytes());editgold=(HERE/'original-edit-vectors.bin').read_bytes();rows=[]
    for arch in ('x86','x64'):
        for artifact in ('math','bound'):
            folder=host/arch if artifact=='math' else HERE/'windows'/('capture-'+arch);path=folder/('dimensions_private.dll' if artifact=='math' else 'm1136_twain_capture_partial.ds')
            info=metadata['artifacts'][arch] if artifact=='math' else json.loads((folder/'build-result.json').read_bytes());assert pin(path.read_bytes())=={k:info[k] for k in ('bytes','sha256')}
            cpu=engine.CPU(path,arch);m=cpu.mu;extra=0x123400000000 if arch=='x64' else 0;mask=(1<<(64 if extra else 32))-1
            if extra:m.mem_map(0x20000000+extra,0x800000)
            if artifact=='bound':
                table=(folder/'private-symbols.map').read_text()
                for name in ('td_plan','td_format2','td_prepare'):
                    match=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,name;cpu.exports[name]=int(match[1],16)
            dest=0x20100010+extra;values=dest+1024;scalar=values+1024;calls=0;wire=bytearray()
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,n in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,n)
                cc=cpu.call(name,[v&mask for v in args]);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return cc
            def formatted(raw,capacity=24,target=None):
                target=scalar if target is None else target
                if extra:m.reg_write(X.UC_X86_REG_XMM0,struct.unpack('<Q',raw)[0]);args=[0,target,capacity]
                else:args=[*struct.unpack('<2I',raw),target,capacity]
                return call('td_format2',args)
            for r in dimensions:
                args=[r['width'],r['height'],r['dpi'],r['percent'],r['unit'],r['rotated'],r['legal']];expected=gold[r['offset']:r['offset']+r['bytes']]
                m.mem_write(values-16,b'\xa5'*88);assert not call('td_plan',args+[values]);assert bytes(m.mem_read(values-16,88))==b'\xa5'*16+expected[:36]+bytes(4)+b'\xa5'*32
                m.mem_write(dest-16,b'\xa5'*280);assert not call('td_prepare',args+[dest]);raw=bytes(m.mem_read(dest,232));actual=raw[:36]+raw[40:];assert actual==expected,(arch,artifact,r)
                assert raw[36:40]==bytes(4) and bytes(m.mem_read(dest-16,16))==b'\xa5'*16 and bytes(m.mem_read(dest+232,32))==b'\xa5'*32;wire.extend(actual)
            if artifact=='math':
                for r in edits:
                    raw=bytes.fromhex(r['input']);m.mem_write(values-16,b'\xa5'*112);m.mem_write(values,raw);m.mem_write(dest-16,b'\xa5'*112)
                    assert not call('tz_edit',[values,dest]);actual=bytes(m.mem_read(dest,64));expected=editgold[r['offset']:r['offset']+64];assert actual==expected,(arch,r)
                    assert bytes(m.mem_read(values-16,112))==b'\xa5'*16+raw+b'\xa5'*32
                    assert bytes(m.mem_read(dest-16,16))==b'\xa5'*16 and bytes(m.mem_read(dest+64,32))==b'\xa5'*32;wire.extend(actual)
                for first,second in ((0,dest),(mask-10,dest),(values,0),(values,mask-10)):
                    m.mem_write(dest-16,b'\xa5'*112);assert call('tz_edit',[first,second])==10 and bytes(m.mem_read(dest-16,112))==b'\xa5'*112
                # Exact alias is safe: the input is read completely before output publication.
                raw=bytes.fromhex(edits[0]['input']);m.mem_write(dest,raw);assert not call('tz_edit',[dest,dest]);assert bytes(m.mem_read(dest,64))==editgold[:64]
            for r in formats:
                m.mem_write(scalar-16,b'\xa5'*96);assert not formatted(bytes.fromhex(r['bits']));raw=bytes(m.mem_read(scalar,48));units=struct.unpack('<24H',raw);end=units.index(0)+1;assert raw[2*end:]==b'\xa5'*(48-2*end)
                actual=raw[:2*end]+bytes(48-2*end);expected=formatgold[r['offset']:r['offset']+48];assert actual==expected,(arch,artifact,r)
                assert bytes(m.mem_read(scalar-16,16))==b'\xa5'*16 and bytes(m.mem_read(scalar+48,32))==b'\xa5'*32;wire.extend(actual)
            for args in ((0,1,150,100,0,0,0),(1,15001,150,100,0,0,0),(1,1,0,100,0,0,0),(1,1,150,0,0,0,0),(1,1,150,601,0,0,0),(1,1,150,100,4,0,0),(1,1,150,100,0,8,0),(1,1,150,100,0,0,2)):
                m.mem_write(dest-16,b'\xa5'*280);assert call('td_prepare',[*args,dest])==10 and bytes(m.mem_read(dest-16,280))==b'\xa5'*280
            for bits in (0xbff0000000000000,0x7ff0000000000000,0x7ff8000000000000):
                m.mem_write(scalar-16,b'\xa5'*96);assert formatted(struct.pack('<Q',bits))==10 and bytes(m.mem_read(scalar-16,96))==b'\xa5'*96
            assert call('td_prepare',[1,1,150,100,0,0,0,0])==10 and call('td_prepare',[1,1,150,100,0,0,0,mask-10])==10
            m.mem_write(scalar-16,b'\xa5'*96);assert formatted(struct.pack('<d',8.5),4)==10 and bytes(m.mem_read(scalar-16,96))==b'\xa5'*96
            assert formatted(struct.pack('<d',8.5),24,0)==10 and formatted(struct.pack('<d',8.5),24,mask-10)==10
            m.mem_write(scalar-16,b'\xa5'*96);assert not formatted(struct.pack('<Q',0x8000000000000000));expected='-0.00\0'.encode('utf-16-le');assert bytes(m.mem_read(scalar,48))==expected+b'\xa5'*(48-len(expected))
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),calls=calls,dimension_cases=len(dimensions),format_cases=len(formats),edit_cases=len(edits) if artifact=='math' else 0,vectors=pin(wire),full_width_pointers=True,stack_nonvolatile_integer_XMM_FP_control_and_output_guards_checked=True,OS_imports_executed=False))
    result=dict(result='PASS-corrected-dimensions-and-independent-Size-focus-current-PEs',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),original_full_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
