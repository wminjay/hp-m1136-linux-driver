"""Freeze original four-unit dimension slice plus original C-locale strings."""
from pathlib import Path
import hashlib,json,random,struct,time
from original_dimensions import Original
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def payload(values,mask,text):return struct.pack('<4dI',*values,mask)+b''.join(s.encode('utf-16-le')+bytes(48-2*len(s)) for s in text)
def main():
    start=time.monotonic();original=Original();rows=[];wire=bytearray();formats=[];fmtwire=bytearray();cache={};rng=random.Random(1136)
    shapes=((1,1),(13,17),(31,47),(1001,2009),(8470,11660),(8471,11661),(8500,11690),(14999,15000))
    inputs=[(w,h,dpi,percent,unit,rotated,legal) for w,h in shapes for dpi in (75,150,1200,19200) for percent in (50,100,150,200,300,400,600) for unit in range(4) for rotated in range(2) for legal in range(2)]
    inputs += [(rng.randint(1,15000),rng.randint(1,15000),rng.choice((75,100,150,200,300,600,1200,2400,4800,9600,19200)),rng.randint(1,600),rng.randrange(4),rng.randrange(2),rng.randrange(2)) for _ in range(512)]
    for values in inputs:
        fields=original.dimensions(*values);numbers=[];mask=0;text=[]
        for i,offset in enumerate((0x120,0x11c,0x128,0x124)):
            kind,raw=fields[offset];numbers.append(struct.unpack('<d' if kind=='float' else '<I',raw)[0]);mask|=(kind=='uint')<<i
            key=(kind,raw)
            if key not in cache:cache[key]=original.format(kind,raw)
            text.append(cache[key])
        raw=payload(numbers,mask,text);rows.append(dict(width=values[0],height=values[1],dpi=values[2],percent=values[3],unit=values[4],rotated=values[5],legal=values[6],numbers=numbers,integral_mask=mask,text=text,offset=len(wire),**pin(raw)));wire.extend(raw)
    values=[0.0,0.125,0.375,1.005,2.675,5.845,10.795,2.625,2.635,0.005,0.015,1274.995,1000000.005]
    values += [i/1000 for i in range(1,10000,2)]
    values += [rng.randint(0,300000000)/100+rng.choice((-1,1))*2**rng.randint(-50,-25) for _ in range(1000)]
    for value in values:
        bits=struct.pack('<d',value);text=original.format('float',bits);raw=text.encode('utf-16-le')+bytes(48-2*len(text));formats.append(dict(bits=bits.hex(),text=text,offset=len(fmtwire),**pin(raw)));fmtwire.extend(raw)
    for prefix,data,cases in [('dimension',wire,rows),('format',fmtwire,formats)]:
        (HERE/(prefix+'-cases.json')).write_text(json.dumps(cases,indent=2)+'\n');(HERE/('original-'+prefix+'-vectors.bin')).write_bytes(data)
    result=dict(result='ACQUIRED-original-dimension-slice-and-default-C-CRT-format',original_sha256=original.sha,dimension_cases=len(rows),format_cases=len(formats),vectors=pin(wire),format_vectors=pin(fmtwire),original_CRT_float_table_initializer_executed=True,original_CRT_formatting_executed=True,C_locale=True,x87_control_word='0x027f',fixtures=['selection and scale getters','CString destination assignment','OS last-error and TLS/FLS storage','CRT locks and unencoded pointer runtime','default C locale thread pointers copied from original globals'],original_full_UI_executed=False,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
