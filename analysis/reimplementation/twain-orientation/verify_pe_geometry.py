"""Execute current bound DS orientation, mapping and constraint instructions."""
from pathlib import Path
import hashlib,json,struct
from verify_pe_progress import PE
HERE=Path(__file__).resolve().parent
def main():
 cases=json.loads((HERE/'cases.json').read_bytes());golden=(HERE/'original-vectors.bin').read_bytes();assert len(cases)==8000 and all(c['input'].get('valid',True) for c in cases);rows=[]
 for bits in (32,64):
  pe=PE(bits,0);m=pe.mu;symbols={}
  for line in (pe.path.parent/'private-symbols.map').read_text().splitlines():
   a=line.split()
   if len(a)>2 and a[1].lstrip('_').startswith(('ts_','so_')):symbols[a[1].lstrip('_')]=int(a[2],16)
  def call(name,args):return pe.call([v&((1<<bits)-1) for v in args],symbols[name],cdecl=True)
  def put(p,a):m.mem_write(p,struct.pack('<'+'I'*len(a),*(v&0xffffffff for v in a)))
  b=pe.data+0x1000;r=b+32;prior=b+64;q=b+96;out=b+128;page=pe.data+0x10000;plan=page+64;source=pe.data+0x20000;dest=pe.data+0x40000;wire=bytearray()
  for c in cases:
   a=c['input'];kind=c['kind'];gold=golden[c['offset']:c['offset']+c['bytes']];assert hashlib.sha256(gold).hexdigest()==c['sha256'];m.mem_write(out,b'\x78\x56\x34\x12'*4)
   if kind=='pixels':
    w,h,pixel,flag=a['w'],a['h'],a['pixel'],a['flag'];packed=bytes.fromhex(a['source']);line=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);stride=line+5;raw=b''.join(packed[y*line:(y+1)*line]+b'\xe7'*5 for y in range(h));m.mem_write(source,raw+bytes(32));fmt='<II6IH2x' if bits==32 else '<QQ6IH6x';m.mem_write(page,struct.pack(fmt,source,0,len(raw),w,h,stride,150,150,pixel));assert not call('so_plan',[w,h,pixel,flag,plan]);ow,oh,os,n=struct.unpack('<4I',m.mem_read(plan,16));expected_w,expected_h=(h,w) if flag&1 else (w,h);assert (ow,oh)==(expected_w,expected_h);expected_stride=(((ow+7)//8+3)&~3) if pixel==0 else ow*(3 if pixel==2 else 1);assert (os,n)==(expected_stride,expected_stride*oh);m.mem_write(dest,b'\xa5'*(n+32));assert not call('so_apply',[page,flag,dest,n]);logical=(ow+7)//8 if pixel==0 else ow*(3 if pixel==2 else 1);raw_out=bytes(m.mem_read(dest,n));actual=b''.join(raw_out[y*os:y*os+logical] for y in range(oh));assert bytes(m.mem_read(source,len(raw)))==raw and bytes(m.mem_read(dest+n,32))==b'\xa5'*32
    for y in range(oh):assert not any(raw_out[y*os+logical:(y+1)*os])
   elif kind=='to':
    put(b,a['bounds']);put(q,a['roi']);assert not call('ts_to_oriented',[b,a['w'],a['h'],q,a['flag'],out]);actual=bytes(m.mem_read(out,16))
   elif kind in ('from','move'):
    put(b,a['bounds']);put(r,a['rect']);put(prior,a.get('prior',[0]*4));put(q,a.get('roi',[0]*4));assert not call('ts_from_oriented',[b,a['w'],a['h'],r,prior if kind=='move' else 0,q if kind=='move' else 0,a['flag'],out]);actual=bytes(m.mem_read(out,16))
   else:
    assert kind=='ratio';put(b,a['clip']);put(out,a['rect']);assert not call('ts_adjust_constrained',[b,*a['minimum'],a['handle'],a['rw'],a['rh'],out]);actual=bytes(m.mem_read(out,16))
   assert actual==gold,(bits,kind,a,actual.hex(),gold.hex());wire.extend(actual)
  assert wire==golden;rows.append(dict(bits=bits,cases=len(cases),calls=pe.calls,bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),PE_sha256=pe.sha,full_width_pointers=True,nonvolatile_registers_and_stack_guards=True,Windows_execution=False,USB_opened=False))
 result=dict(result='PASS-current-x86-x64-DS-orientation-and-constraint-instructions',rows=rows,cases_per_arch=len(cases),calls=sum(r['calls'] for r in rows),driver_complete=False);(HERE/'PE-geometry-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
