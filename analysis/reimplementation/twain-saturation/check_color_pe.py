"""Execute current DS saturation and ordered-color functions with guarded ABI."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,secrets,struct
HERE=Path(__file__).resolve().parent
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def record_bytes(records):return struct.pack('<I',len(records))+b''.join(struct.pack('<Ii',k,v) for k,v in records)+bytes(8*(32-len(records)))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',type=Path,required=True);a=parser.parse_args();host=a.host.absolute();work=HERE/('saturation-PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    engine=module('saturation_current_PE_engine',HERE.parent/'twain-live-preview/verify_pe_progress.py');engine.HERE=work;rows=[]
    sat=json.loads((HERE/'saturation-cases.json').read_bytes());satgold=(HERE/'original-saturation-vectors.bin').read_bytes();ordered=json.loads((HERE/'ordered-cases.json').read_bytes());ordergold=(HERE/'original-ordered-vectors.bin').read_bytes()
    for bits in (32,64):
        arch='x86' if bits==32 else 'x64';target=work/'windows'/('capture-'+arch);target.mkdir(parents=True)
        for name in ('m1136_twain_capture_partial.ds','private-symbols.map'):(target/name).write_bytes((host/('capture-'+arch)/name).read_bytes())
        pe=engine.PE(bits,0);m=pe.mu;symbols={};wanted=('ss_rgb8','ss_palette4','ec_records','ec_rgb','ec_palette')
        for line in (target/'private-symbols.map').read_text().splitlines():
            f=line.split()
            if len(f)>2 and f[1].lstrip('_') in wanted:symbols[f[1].lstrip('_')]=int(f[2],16)
        assert set(symbols)==set(wanted),symbols
        source=pe.data+0x10000;dest=pe.data+0x20000;page=pe.data+0x1000;edits=page+128;normalized=page+512;palette=page+1024;fmt='<II6IH2x' if bits==32 else '<QQ6IH6x';start=pe.calls;wire=bytearray()
        for row in sat:
            raw=bytes.fromhex(row['input']);m.mem_write(source,raw+b'\xa5'*32);m.mem_write(dest,b'\xa5'*(len(raw)+32));mode=row['mode'];count=len(raw)//(4 if mode=='palette' else 3)
            assert not pe.call([source,count,row['level']&0xffffffff,dest,len(raw)],symbols['ss_palette4' if mode=='palette' else 'ss_rgb8'],cdecl=True)
            actual=bytes(m.mem_read(dest,len(raw)));assert actual==satgold[row['offset']:row['offset']+row['bytes']] and pin(actual)['sha256']==row['sha256'];wire.extend(actual);assert bytes(m.mem_read(source,len(raw)))==raw and bytes(m.mem_read(dest+len(raw),32))==b'\xa5'*32
        assert wire==satgold;rows.append(dict(arch=arch,suite='saturation',cases=len(sat),calls=pe.calls-start,vectors=pin(wire),PE_sha256=pe.sha))
        start=pe.calls;wire=bytearray()
        for row in ordered:
            raw=bytes.fromhex(row['input']);records=record_bytes(row['records']);norm=record_bytes(row['normalized']);m.mem_write(edits,records);m.mem_write(normalized,b'\xa5'*292)
            assert not pe.call([edits,row['scalar_contrast']&0xffffffff,normalized],symbols['ec_records'],cdecl=True)
            assert bytes(m.mem_read(normalized,260))==norm and bytes(m.mem_read(normalized+260,32))==b'\xa5'*32 and bytes(m.mem_read(edits,260))==records
            if row['mode']=='rgb':
                m.mem_write(source,raw+b'\xa5'*32);m.mem_write(dest,b'\xa5'*(len(raw)+32));metadata=struct.pack(fmt,source,0,len(raw),row['w'],row['h'],row['stride'],150,150,2);m.mem_write(page,metadata)
                assert not pe.call([page,normalized,dest,len(raw)],symbols['ec_rgb'],cdecl=True)
                result=bytes(m.mem_read(dest,len(raw)));assert bytes(m.mem_read(source,len(raw)))==raw and bytes(m.mem_read(dest+len(raw),32))==b'\xa5'*32 and bytes(m.mem_read(page,len(metadata)))==metadata
            else:
                m.mem_write(palette,struct.pack('<I',row['count'])+raw+bytes(1024-len(raw))+b'\xa5'*32)
                assert not pe.call([palette,normalized],symbols['ec_palette'],cdecl=True)
                result=bytes(m.mem_read(palette+4,len(raw)));assert bytes(m.mem_read(palette,4))==struct.pack('<I',row['count']) and bytes(m.mem_read(palette+4+len(raw),1024-len(raw)))==bytes(1024-len(raw)) and bytes(m.mem_read(palette+1028,32))==b'\xa5'*32
            assert bytes(m.mem_read(normalized,260))==norm;actual=norm[:4+8*len(row['normalized'])]+struct.pack('<I',len(result))+result;assert actual==ordergold[row['offset']:row['offset']+row['bytes']] and pin(actual)['sha256']==row['sha256'];wire.extend(actual)
        assert wire==ordergold;rows.append(dict(arch=arch,suite='ordered-color',cases=len(ordered),calls=pe.calls-start,vectors=pin(wire),PE_sha256=pe.sha))
    result=dict(result='PASS-current-DS-saturation-and-ordered-color-instructions',rows=rows,calls=sum(r['calls'] for r in rows),full_width_pointers=True,stack_and_nonvolatile_registers_checked=True,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
