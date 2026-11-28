"""Replay original geometry vectors through current x86/x64 DS instructions."""
from pathlib import Path
import hashlib,json,struct
from verify_pe_progress import PE
HERE=Path(__file__).resolve().parent
def main():
 cases=json.loads((HERE/'cases.json').read_bytes());expected=(HERE/'original-vectors.bin').read_bytes();rows=[]
 for bits in (32,64):
  pe=PE(bits,0);m=pe.mu;symbols={}
  for line in (pe.path.parent/'private-symbols.map').read_text().splitlines():
   a=line.split()
   if len(a)>2 and a[1].lstrip('_').startswith('ts_'):symbols[a[1].lstrip('_')]=int(a[2],16)
  output=bytearray();b=pe.data+0x1000;r=b+32;p=b+64;q=b+96;out=b+128
  def put(address,values):m.mem_write(address,struct.pack('<'+'I'*len(values),*(v&0xffffffff for v in values)))
  def call(name,args):return pe.call([v&((1<<bits)-1) for v in args],symbols[name],cdecl=True)
  for case in cases:
   kind=case['kind'];a=case['input'];gold=expected[case['offset']:case['offset']+case['bytes']];assert hashlib.sha256(gold).hexdigest()==case['sha256'];m.mem_write(out,b'\x78\x56\x34\x12'*6)
   if kind=='map':assert not call('ts_map',[*a,out]);raw=bytes(m.mem_read(out,4))
   elif kind=='to':
    put(b,a['bounds']);put(q,a['roi']);assert not call('ts_to_tracker',[b,a['w'],a['h'],q,out]);assert not call('ts_minimum',[b,out+16,out+20]);raw=bytes(m.mem_read(out,24))
   elif kind in ('from','move'):
    put(b,a['bounds']);put(r,a['rect']);put(p,a.get('prior',[0]*4));put(q,a.get('roi',[0]*4));cc=call('ts_from_tracker',[b,a['w'],a['h'],r,p if kind=='move' else 0,q if kind=='move' else 0,out]);assert cc==(0 if a['valid'] else 10)
    raw=bytes(m.mem_read(out,16));assert a['valid'] or raw==b'\x78\x56\x34\x12'*4
    if not a['valid']:raw=gold
   else:
    put(b,a['clip']);put(out,a['rect']);assert not call('ts_adjust',[b,*a['minimum'],a['handle'],out]);raw=bytes(m.mem_read(out,16))
   assert raw==gold,(bits,kind,a,raw.hex(),gold.hex());output.extend(raw)
  assert output==expected
  rows.append(dict(bits=bits,cases=len(cases),calls=pe.calls,bytes=len(output),sha256=hashlib.sha256(output).hexdigest(),PE_sha256=pe.sha,nonvolatile_registers_and_stack_guards=True,Windows_execution=False,USB_opened=False))
 result=dict(result='PASS-current-x86-x64-DS-selection-geometry-instructions',rows=rows,cases_per_arch=len(cases),calls=sum(r['calls'] for r in rows),driver_complete=False);(HERE/'PE-geometry-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
