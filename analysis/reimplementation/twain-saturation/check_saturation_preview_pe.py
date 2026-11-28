"""Exercise saturation records through current DS preview entry points."""
from pathlib import Path
import argparse,datetime,json,secrets,struct
from check_color_pe import module,pin,record_bytes
HERE=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);a=p.parse_args();work=HERE/('preview-saturation-PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    engine=module('saturation_preview_entry_PE',HERE.parent/'twain-live-preview/verify_pe_progress.py');engine.HERE=work;cases=[r for r in json.loads((HERE/'ordered-cases.json').read_bytes()) if r['mode']=='rgb'];gold=(HERE/'original-ordered-vectors.bin').read_bytes();rows=[]
    for bits in (32,64):
        arch='x86' if bits==32 else 'x64';target=work/'windows'/('capture-'+arch);target.mkdir(parents=True)
        for n in ('m1136_twain_capture_partial.ds','private-symbols.map'):(target/n).write_bytes((a.host/('capture-'+arch)/n).read_bytes())
        pe=engine.PE(bits,0);m=pe.mu;symbols={}
        for line in (target/'private-symbols.map').read_text().splitlines():
            f=line.split()
            if len(f)>2 and f[1].lstrip('_') in ('spe_plan','spe_prepare'):symbols[f[1].lstrip('_')]=int(f[2],16)
        assert len(symbols)==2;page=pe.data+0x1000;options=page+128;plan=page+192;palette=page+256;result=page+1400;edits=page+1600;source=pe.data+0x10000;dest=pe.data+0x20000;fmt='<II6IH2x' if bits==32 else '<QQ6IH6x';wire=bytearray()
        for row in cases:
            raw=bytes.fromhex(row['input']);expected=gold[row['offset']+row['bytes']-len(raw):row['offset']+row['bytes']];expected=b''.join(expected[y*row['stride']:y*row['stride']+3*row['w']] for y in range(row['h']));records=record_bytes(row['records']);n=len(expected);stride=3*row['w'];metadata=struct.pack(fmt,source,0,len(raw),row['w'],row['h'],row['stride'],150,150,2);m.mem_write(page,metadata);m.mem_write(source,raw+b'\xa5'*32);m.mem_write(edits,records);m.mem_write(options,struct.pack('<HHh2xiI' if bits==32 else '<HHh2xi4xQ',2,0,0,row['scalar_contrast'],edits));m.mem_write(dest,b'\xa5'*(n+32))
            assert not pe.call([page,options,plan],symbols['spe_plan'],cdecl=True) and bytes(m.mem_read(plan,12))==struct.pack('<IIH2x',stride,n,2)
            assert not pe.call([page,options,dest,n,palette,result],symbols['spe_prepare'],cdecl=True)
            actual=bytes(m.mem_read(dest,n));assert actual==expected;wire.extend(actual);assert bytes(m.mem_read(palette,1028))==bytes(1028) and bytes(m.mem_read(result,36 if bits==32 else 48))==struct.pack(fmt,dest,0,n,row['w'],row['h'],stride,150,150,2)
            assert bytes(m.mem_read(source,len(raw)+32))==raw+b'\xa5'*32 and bytes(m.mem_read(dest+n,32))==b'\xa5'*32 and bytes(m.mem_read(edits,260))==records and bytes(m.mem_read(page,len(metadata)))==metadata
        rows.append(dict(arch=arch,cases=len(cases),calls=pe.calls,vectors=pin(wire),PE_sha256=pe.sha,stack_and_nonvolatile_registers_checked=True,full_width_pointers=True))
    result=dict(result='PASS-current-DS-preview-entry-saturation-and-ordered-contrast',rows=rows,calls=sum(r['calls'] for r in rows),Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
