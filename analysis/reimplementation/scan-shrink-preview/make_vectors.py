"""Encode original observations for the portable C/ARM and own-PE checks."""
from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent
def records():
 result=[]
 for name,kind in (('rows',1),('frames',2),('fit',3),('preview',4)):
  wire=(HERE/('original-'+name+'.bin')).read_bytes()
  for c in json.loads((HERE/(name+'-cases.json')).read_bytes()):
   if 'offset' not in c:continue
   source=bytes.fromhex(c.get('input',''));palette=bytes.fromhex(c.get('palette') or '');length=c.get('bytes',8);expected=wire[c['offset']:c['offset']+length]
   result.append(dict(kind=kind,sw=c['sw'],sh=c.get('sh',0),dw=c['cw'] if kind in (3,4) else c['dw'],dh=c.get('ch',0) if kind in (3,4) else c.get('dh',0),pixel=c.get('pixel',c.get('channels',0)),source=source,palette=palette,expected=expected))
 for c in json.loads((HERE/'overflow-cases.json').read_bytes()):
  horizontal=c['kind']=='horizontal';sw=c['sw'] if horizontal else 1;sh=0 if horizontal else c['sh'];pixel=c.get('channels',1);result.append(dict(kind=1 if horizontal else 2,sw=sw,sh=sh,dw=1,dh=0 if horizontal else 1,pixel=pixel,source=b'\xff'*(sw*pixel if horizontal else sh),palette=b'',expected=bytes.fromhex(c['result'])))
 return result
def main():
 cases=records();wire=bytearray(b'M1136PV1'+struct.pack('<I',len(cases)))
 for c in cases:
  wire.extend(struct.pack('<9I',c['kind'],c['sw'],c['sh'],c['dw'],c['dh'],c['pixel'],len(c['palette'])//4,len(c['source']),len(c['expected'])));wire.extend(c['palette']);wire.extend(c['source']);wire.extend(c['expected'])
 (HERE/'original-corpus.bin').write_bytes(wire);result=dict(records=len(cases),bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),output_bytes=sum(len(c['expected']) for c in cases));(HERE/'corpus-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
