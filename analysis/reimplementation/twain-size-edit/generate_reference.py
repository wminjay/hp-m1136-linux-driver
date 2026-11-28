"""Freeze original four-unit dimension slice plus original C-locale strings."""
from pathlib import Path
import hashlib,json,random,struct,time
from original_size import Original
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def payload(values,mask,text):return struct.pack('<4dI',*values,mask)+b''.join(s.encode('utf-16-le')+bytes(48-2*len(s)) for s in text)
def main():
    start=time.monotonic();original=Original();rows=[];wire=bytearray();formats=[];fmtwire=bytearray();cache={};rng=random.Random(1136)
    shapes=((1,1),(13,17),(31,47),(1001,2009),(8470,11660),(8471,11661),(8500,11690),(14999,15000))
    inputs=[(w,h,dpi,percent,unit,rotated,legal) for w,h in shapes for dpi in (75,150,1200,19200) for percent in (50,100,150,200,300,400,600) for unit in range(4) for rotated in range(8) for legal in range(2)]
    inputs += [(rng.randint(1,15000),rng.randint(1,15000),rng.choice((75,100,150,200,300,600,1200,2400,4800,9600,19200)),rng.randint(1,600),rng.randrange(4),rng.randrange(8),rng.randrange(2)) for _ in range(512)]
    for values in inputs:
        fields=original.logical_dimensions(*values);numbers=[];mask=0;text=[]
        for i,(kind,raw) in enumerate(fields):
            numbers.append(struct.unpack('<d' if kind=='float' else '<I',raw)[0]);mask|=(kind=='uint')<<i
            key=(kind,raw)
            if key not in cache:cache[key]=original.format(kind,raw)
            text.append(cache[key])
        raw=payload(numbers,mask,text);rows.append(dict(width=values[0],height=values[1],dpi=values[2],percent=values[3],unit=values[4],rotated=values[5],legal=values[6],numbers=numbers,integral_mask=mask,text=text,offset=len(wire),**pin(raw)));wire.extend(raw)
    (HERE/'dimension-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-dimension-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-original-dimension-slice-and-default-C-CRT-format',original_sha256=original.sha,dimension_cases=len(rows),format_cases_reused=6013,vectors=pin(wire),original_CRT_float_table_initializer_executed=True,original_CRT_formatting_executed=True,C_locale=True,x87_control_word='0x027f',fixtures=['actual DDX map and SetRotation entry; source selection/preset getters','CString destination assignment','OS last-error and TLS/FLS storage','CRT locks and unencoded pointer runtime','default C locale thread pointers copied from original globals'],original_full_UI_executed=False,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
